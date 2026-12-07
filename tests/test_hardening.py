"""Attacks found by the security review before publication."""
import unittest

from starlette.websockets import WebSocketDisconnect

from tests.test_token_exposure import TOKEN, lan, local
from touchbridge.app.config import parse_args
from touchbridge.app.session import SessionManager


class WebsiteTest(unittest.TestCase):
    """A page on some site, open in a browser that can reach the computer."""

    def refused(self, client, **headers):
        with self.assertRaises(WebSocketDisconnect):
            with client.websocket_connect("/ws", headers=headers) as ws:
                ws.receive_json()

    def test_it_cannot_open_the_connection_that_gives_control(self):
        with local(require_token=False) as c:
            self.refused(c, origin="http://evil.example")
            self.refused(c, origin="null")
            # DNS rebinding: its own name, pointed at this computer
            self.refused(c, host="evil.example:8000", origin="http://evil.example:8000")

    def test_the_page_itself_connects_by_address_or_local_name(self):
        with lan() as c:
            for host in ("192.168.1.10:8000", "mac-di-casa.local:8000", "[fd00::1]:8000", "pc:8000"):
                with c.websocket_connect("/ws", headers={"host": host, "origin": "http://" + host}) as ws:
                    self.assertEqual(ws.receive_json()["type"], "config")

    def test_it_cannot_read_pages_through_a_borrowed_name(self):
        self.assertEqual(lan().get("/", headers={"host": "evil.example"}).status_code, 403)

    def test_it_cannot_frame_the_pages(self):
        for path in ("/", "/admin"):
            headers = local().get(path).headers
            self.assertEqual(headers["x-frame-options"], "DENY")
            self.assertIn("frame-ancestors 'none'", headers["content-security-policy"])

    def test_it_cannot_post_to_the_admin_routes(self):
        foreign = {"origin": "http://evil.example"}
        with local() as c:
            for path in ("/api/calibration/reset", "/api/active", "/api/pair", "/api/calibration"):
                self.assertEqual(c.post(path, content="{}", headers=foreign).status_code, 403, path)
            self.assertEqual(c.post("/api/calibration/reset", headers={"origin": "http://127.0.0.1"}).status_code, 200)


class ForgetTest(unittest.TestCase):
    def forget_after_pairing(self, **settings):
        with local(**settings) as c:
            with c.websocket_connect(f"/ws?token={TOKEN}") as ws:
                ws.receive_json()
                ws.send_json({"type": "remember"})
                ws.receive_json()
                device = c.get("/api/devices").json()["devices"][0]["id"]
                c.post("/api/devices/forget", json={"id": device})
            status = c.get("/api/status").json()
            with c.websocket_connect(f"/ws?token={TOKEN}") as again:
                return again.receive_json()["paired"], status["pairing_token"]

    def test_forgetting_a_device_changes_the_code_it_knows(self):
        paired, code = self.forget_after_pairing()
        self.assertFalse(paired)
        self.assertNotEqual(code, TOKEN)
        self.assertEqual(len(code), 6)

    def test_a_code_chosen_on_the_command_line_stays(self):
        paired, code = self.forget_after_pairing(fixed_token=True)
        self.assertTrue(paired)
        self.assertEqual(code, TOKEN)


class LimitsTest(unittest.TestCase):
    def test_unpaired_connections_from_one_address_are_limited(self):
        with lan() as c:
            open_sockets = []
            try:
                with self.assertRaises(WebSocketDisconnect):
                    for _ in range(12):
                        socket = c.websocket_connect("/ws").__enter__()
                        open_sockets.append(socket)
                        socket.receive_json()
                self.assertGreaterEqual(len(open_sockets), 6)
                # whoever knows the code still gets in
                with c.websocket_connect(f"/ws?token={TOKEN}") as ws:
                    self.assertTrue(ws.receive_json()["paired"])
            finally:
                for socket in open_sockets:
                    socket.close()

    def test_huge_requests_are_refused(self):
        res = lan().post("/api/pair", content=b"x" * 2_000_000)
        self.assertEqual(res.status_code, 413)

    def test_guessing_is_limited_across_addresses_too(self):
        manager = SessionManager("SECRET")
        for n in range(200):
            manager.check_code(f"10.0.{n // 10}.{n % 10}", "WRONG")
        self.assertFalse(manager.check_code("10.9.9.9", "SECRET"))

    def test_short_codes_are_not_allowed(self):
        with self.assertRaises(SystemExit):
            parse_args(["--pair-length", "3"])
        with self.assertRaises(SystemExit):
            parse_args(["--token", "ab"])
        self.assertTrue(parse_args(["--token", "abc123"]).fixed_token)


if __name__ == "__main__":
    unittest.main()
