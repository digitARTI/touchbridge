"""The pairing token must only be visible on the Mac that runs the server."""
import json
import unittest

from fastapi.testclient import TestClient

from touchbridge.app.config import Settings
from touchbridge.app.input import base
from touchbridge.app.main import create_app
from touchbridge.app.windowview.base import UnsupportedHost

TOKEN = "SECRET"


def client_from(host, backend=None, window_host=None, **settings):
    # Never move the real cursor nor look at the real screen from a test.
    base.BACKEND_CACHE = backend or base.NoOpBackend()
    app = create_app(Settings(token=TOKEN, **settings), window_host=window_host or UnsupportedHost())

    async def with_source_address(scope, receive, send):
        await app(dict(scope, client=(host, 50000)), receive, send)

    # A browser on the Mac asks for 127.0.0.1; TestClient would otherwise say "testserver".
    base_url = "http://127.0.0.1" if host == "127.0.0.1" else "http://testserver"
    return TestClient(with_source_address, base_url=base_url)


def lan(**settings):
    return client_from("192.168.1.50", **settings)


def local(**settings):
    return client_from("127.0.0.1", **settings)


class TokenExposureTest(unittest.TestCase):
    def test_unpaired_websocket_never_receives_the_token(self):
        with lan().websocket_connect("/ws") as ws:
            config = ws.receive_json()
        self.assertFalse(config["paired"])
        self.assertNotIn(TOKEN, json.dumps(config))

    def test_token_in_url_still_pairs(self):
        with lan().websocket_connect(f"/ws?token={TOKEN}") as ws:
            self.assertTrue(ws.receive_json()["paired"])

    def test_typed_token_still_pairs(self):
        client = lan()
        with client.websocket_connect("/ws") as ws:
            client_id = ws.receive_json()["client_id"]
            res = client.post("/api/pair", json={"client_id": client_id, "token": TOKEN})
            self.assertEqual(res.json(), {"ok": True})
            self.assertTrue(ws.receive_json()["paired"])

    def test_status_is_refused_to_the_lan(self):
        res = lan().get("/api/status")
        self.assertEqual(res.status_code, 403)
        self.assertNotIn(TOKEN, res.text)

    def test_status_with_admin_open_hides_the_token_from_the_lan(self):
        res = lan(admin_local_only=False).get("/api/status")
        self.assertEqual(res.status_code, 200)
        self.assertNotIn(TOKEN, res.text)

    def test_status_on_the_mac_shows_the_token(self):
        self.assertEqual(local().get("/api/status").json()["pairing_token"], TOKEN)

    def test_qr_is_refused_to_the_lan_even_with_admin_open(self):
        self.assertEqual(lan().get("/qr.png").status_code, 403)
        self.assertEqual(lan(admin_local_only=False).get("/qr.png").status_code, 403)

    def test_qr_made_on_the_mac_is_not_published_under_static(self):
        res = local().get("/qr.png")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers["content-type"], "image/png")
        self.assertEqual(lan().get("/static/_qr_tmp.png").status_code, 404)


if __name__ == "__main__":
    unittest.main()
