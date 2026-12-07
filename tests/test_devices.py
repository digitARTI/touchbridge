"""A device that paired once stays paired, until the Mac forgets it."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from tests.test_token_exposure import TOKEN
from touchbridge.app.config import Settings, parse_args
from touchbridge.app.input import base
from touchbridge.app.main import create_app


def server(path, host="192.168.1.50", token=TOKEN):
    base.BACKEND_CACHE = base.NoOpBackend()
    app = create_app(Settings(token=token, devices_file=path))

    async def from_host(scope, receive, send):
        await app(dict(scope, client=(host, 50000)), receive, send)

    return TestClient(from_host, base_url="http://127.0.0.1" if host == "127.0.0.1" else "http://testserver")


def remember(client):
    with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
        ws.receive_json()
        ws.send_json({"type": "remember"})
        return ws.receive_json()["key"]


class RememberedDeviceTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "sub" / "devices.json"

    def tearDown(self):
        self.folder.cleanup()

    def auth(self, ws, key):
        ws.receive_json()
        ws.send_json({"type": "auth", "key": key})
        reply = ws.receive_json()
        return reply["ok"], (ws.receive_json() if reply["ok"] else None)

    def test_key_pairs_again_after_a_restart_with_a_new_code(self):
        key = remember(server(self.path))
        with server(self.path, token="OTHER1").websocket_connect("/ws") as ws:
            ok, config = self.auth(ws, key)
        self.assertTrue(ok and config["paired"] and config["active"])

    def test_wrong_key_is_refused(self):
        remember(server(self.path))
        with server(self.path).websocket_connect("/ws") as ws:
            self.assertFalse(self.auth(ws, "made-up")[0])

    def test_unpaired_client_gets_no_key(self):
        with server(self.path).websocket_connect("/ws") as ws:
            ws.receive_json()
            ws.send_json({"type": "remember"})
            ws.send_json({"type": "auth", "key": "x"})
            self.assertEqual(ws.receive_json(), {"type": "auth", "ok": False})

    def test_only_a_fingerprint_is_stored(self):
        key = remember(server(self.path))
        self.assertNotIn(key, self.path.read_text(encoding="utf-8"))

    @unittest.skipIf(sys.platform == "win32", "Windows has no owner-only file mode")
    def test_the_file_is_only_for_the_owner(self):
        remember(server(self.path))
        self.assertEqual(self.path.stat().st_mode & 0o077, 0)

    def test_mac_can_list_and_forget_and_the_device_is_kicked_out(self):
        client = server(self.path, host="127.0.0.1")
        with client as c:
            key = remember(c)
            device = c.get("/api/devices").json()["devices"][0]
            with c.websocket_connect("/ws") as ws:
                self.assertTrue(self.auth(ws, key)[0])
                self.assertEqual(c.post("/api/devices/forget", json={"id": device["id"]}).json(), {"ok": True})
                self.assertEqual(ws.receive_json(), {"type": "auth", "ok": False})
                self.assertFalse(ws.receive_json()["paired"])
            self.assertEqual(c.get("/api/devices").json()["devices"], [])
        with server(self.path).websocket_connect("/ws") as ws:
            self.assertFalse(self.auth(ws, key)[0])

    def test_lan_cannot_list_or_forget(self):
        client = server(self.path)
        self.assertEqual(client.get("/api/devices").status_code, 403)
        self.assertEqual(client.post("/api/devices/forget", json={"id": "x"}).status_code, 403)

    def test_damaged_file_does_not_stop_the_server(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{not json")
        self.assertTrue(remember(server(self.path)))

    def test_real_server_saves_in_the_home_folder_tests_do_not(self):
        self.assertEqual(parse_args([]).devices_file, Path.home() / ".touchbridge" / "devices.json")
        self.assertIsNone(Settings().devices_file)


if __name__ == "__main__":
    unittest.main()
