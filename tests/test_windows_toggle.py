"""The Finestre switch: off by default, turned on only from this computer, saved on disk."""
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from touchbridge.app.config import Settings
from touchbridge.app.input import base
from touchbridge.app.main import create_app
from tests.test_token_exposure import TOKEN, lan, local


class FakeHost:
    def __init__(self, permitted=True, supported=True, screen=False):
        self._permitted, self._supported, self._screen = permitted, supported, screen
        self.permission_requests = 0

    def supported(self):
        return self._supported

    def permitted(self):
        return self._permitted

    def request_permission(self):
        self.permission_requests += 1

    def has_screen(self):
        return self._screen


class WindowsToggleTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "settings.json"

    def test_off_by_default(self):
        res = local(settings_file=self.file).get("/api/windows")
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.json()["enabled"])

    def test_local_can_turn_on_and_it_is_saved(self):
        res = local(settings_file=self.file).post("/api/windows", json={"enabled": True})
        self.assertEqual(res.json(), {"ok": True, "enabled": True})
        self.assertTrue(local(settings_file=self.file).get("/api/windows").json()["enabled"])

    def test_local_can_turn_off_and_it_is_saved(self):
        local(settings_file=self.file).post("/api/windows", json={"enabled": True})
        res = local(settings_file=self.file).post("/api/windows", json={"enabled": False})
        self.assertEqual(res.json(), {"ok": True, "enabled": False})
        self.assertFalse(local(settings_file=self.file).get("/api/windows").json()["enabled"])

    def test_lan_cannot_turn_on_even_with_admin_open(self):
        client = lan(admin_local_only=False, settings_file=self.file)
        self.assertEqual(client.post("/api/windows", json={"enabled": True}).status_code, 403)
        res = client.get("/api/windows")
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.json()["enabled"])

    def test_insecure_open_is_locked(self):
        client = local(insecure_open=True, require_token=False, settings_file=self.file)
        self.assertEqual(client.post("/api/windows", json={"enabled": True}).status_code, 409)
        body = client.get("/api/windows").json()
        self.assertTrue(body["locked"])
        self.assertFalse(body["enabled"])

    def test_other_origin_cannot_toggle(self):
        res = local(settings_file=self.file).post(
            "/api/windows", json={"enabled": True}, headers={"Origin": "http://evil.example"})
        self.assertEqual(res.status_code, 403)

    def test_turning_on_without_permission_asks_once(self):
        host = FakeHost(permitted=False)
        base.BACKEND_CACHE = base.NoOpBackend()
        app = create_app(Settings(token=TOKEN, settings_file=self.file), window_host=host)

        async def from_here(scope, receive, send):
            await app(dict(scope, client=("127.0.0.1", 50000)), receive, send)

        client = TestClient(from_here, base_url="http://127.0.0.1")
        client.post("/api/windows", json={"enabled": True})
        self.assertEqual(host.permission_requests, 1)

    def test_status_reports_screen(self):
        base.BACKEND_CACHE = base.NoOpBackend()
        for screen in (True, False):
            host = FakeHost(supported=False, screen=screen)
            app = create_app(Settings(token=TOKEN, settings_file=self.file), window_host=host)

            async def from_here(scope, receive, send, app=app):
                await app(dict(scope, client=("127.0.0.1", 50000)), receive, send)

            body = TestClient(from_here, base_url="http://127.0.0.1").get("/api/windows").json()
            self.assertIs(body["screen"], screen)
            self.assertFalse(body["supported"])

    def test_admin_page_has_switch(self):
        res = local(settings_file=self.file).get("/admin")
        self.assertEqual(res.status_code, 200)
        self.assertIn('id="windows-toggle"', res.text)


if __name__ == "__main__":
    unittest.main()
