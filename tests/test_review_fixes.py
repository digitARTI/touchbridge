"""Defects found by the branch review."""
import unittest
from unittest import mock

from tests.test_control_access import wait_for
from tests.test_drag import ButtonRecorder, Quartz
from tests.test_token_exposure import TOKEN, client_from, lan, local

if Quartz:
    from touchbridge.app.input.macos_quartz import MacOSBackend


@unittest.skipUnless(Quartz, "needs macOS")
class DoubleClickTest(unittest.TestCase):
    def click_states(self, times):
        states = []
        read = lambda tap, ev: states.append(
            Quartz.CGEventGetIntegerValueField(ev, Quartz.kCGMouseEventClickState))
        with mock.patch.object(Quartz, "CGEventPost", read), \
             mock.patch("touchbridge.app.input.macos_quartz.time.monotonic", side_effect=times):
            mac = MacOSBackend()
            for _ in times:
                mac.click("left")
        return states

    def test_two_quick_clicks_make_a_double_click(self):
        self.assertEqual(self.click_states([10.0, 10.2]), [1, 1, 2, 2])

    def test_two_slow_clicks_stay_single(self):
        self.assertEqual(self.click_states([10.0, 12.0]), [1, 1, 1, 1])


class GuessingTest(unittest.TestCase):
    def test_repeated_wrong_codes_lock_the_address_out(self):
        with lan() as c, c.websocket_connect("/ws") as ws:
            client_id = ws.receive_json()["client_id"]
            for _ in range(10):
                c.post("/api/pair", json={"client_id": client_id, "token": "WRONG"})
            res = c.post("/api/pair", json={"client_id": client_id, "token": TOKEN})
            self.assertEqual(res.json(), {"ok": False})
            with c.websocket_connect(f"/ws?token={TOKEN}") as again:
                self.assertFalse(again.receive_json()["paired"])


class RebindingTest(unittest.TestCase):
    def test_foreign_host_name_cannot_read_the_code_from_the_mac(self):
        for path in ("/api/status", "/qr.png", "/admin"):
            res = local().get(path, headers={"host": "evil.example:8000"})
            self.assertEqual(res.status_code, 403, path)


class ReturningDeviceTest(unittest.TestCase):
    def test_same_ipad_takes_control_back_from_its_stale_connection(self):
        backend = ButtonRecorder()
        with client_from("192.168.1.50", backend=backend) as c:
            with c.websocket_connect(f"/ws?token={TOKEN}") as stale:
                stale.receive_json()
                stale.send_json({"type": "hello", "device_id": "ipad"})
                stale.send_json({"type": "buttons", "button": "left", "action": "down"})
                self.assertTrue(wait_for(lambda: backend.events))
                with c.websocket_connect(f"/ws?token={TOKEN}") as woken:
                    woken.receive_json()
                    woken.send_json({"type": "hello", "device_id": "ipad"})
                    self.assertTrue(woken.receive_json()["active"])
                    self.assertIn(("up", "left"), backend.events)


class CachingTest(unittest.TestCase):
    def test_the_ipad_must_revalidate_the_page_and_its_files(self):
        for path in ("/", "/static/client.js", "/static/style.css"):
            self.assertEqual(lan().get(path).headers.get("cache-control"), "no-cache", path)


if __name__ == "__main__":
    unittest.main()
