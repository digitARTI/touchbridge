"""The Touchscreen's screen mode over the socket: the main screen, real touches, tablet mode."""
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from tests.fake_window_host import FakeHost, FakePointer, FakeTablet
from tests.test_token_exposure import TOKEN
from tests.test_window_input import Recorder
from tests.test_windows_access import SENTINEL, is_frame, json_of, of_type, receive, receive_until, wait_for
from touchbridge.app.config import Settings
from touchbridge.app.input import base
from touchbridge.app.main import create_app
from touchbridge.app.windowview.base import WindowInfo

DOWN = {"type": "touch", "mode": "touchscreen", "x": 0.5, "y": 0.5, "action": "down"}
UP = {"type": "touch", "mode": "touchscreen", "x": 0.5, "y": 0.5, "action": "up"}


class ScreenModeTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "settings.json"
        self.host = FakeHost([WindowInfo(1, 10, "Safari", "Pagina", 0, 0, 800, 600)], screen=True)
        self.backend = Recorder()
        self.pointer = FakePointer()
        self.tablet = FakeTablet()

    def client(self, on=True):
        base.BACKEND_CACHE = self.backend
        app = create_app(Settings(token=TOKEN, settings_file=self.file), window_host=self.host,
                         touch_pointer=self.pointer, tablet=self.tablet)

        async def from_here(scope, receive, send):
            await app(dict(scope, client=("127.0.0.1", 50000)), receive, send)

        client = TestClient(from_here, base_url="http://127.0.0.1").__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        if on:
            self.assertEqual(client.post("/api/windows", json={"enabled": True}).status_code, 200)
        return client

    def screen_on(self, ws):
        ws.send_json({"type": "screen", "on": True})
        return json_of(receive_until(ws, of_type("screen")))

    def settle(self, ws):
        """Wait until everything sent before has been handled."""
        ws.send_json(SENTINEL)
        receive_until(ws, of_type("auth"))

    def test_screen_on_replies_and_enters_tablet(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            reply = self.screen_on(ws)
            self.assertEqual(reply, {"type": "screen", "on": True, "enabled": True, "permitted": True,
                                     "available": True, "touch": True})
            self.assertEqual(self.tablet.enters, 1)

    def test_screen_reply_with_finestre_off(self):
        client = self.client(on=False)
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            reply = self.screen_on(ws)
            self.assertFalse(reply["enabled"])
            self.assertTrue(reply["available"])
            self.assertEqual(self.tablet.enters, 1)

    def test_not_in_control_is_ignored(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as a, \
                client.websocket_connect(f"/ws?token={TOKEN}") as b:
            a.receive_json()
            self.assertFalse(b.receive_json()["active"])
            b.send_json({"type": "screen", "on": True})
            b.send_json(SENTINEL)
            self.assertTrue(of_type("auth")(receive(b)))  # no screen reply before it
            self.assertEqual(self.tablet.enters, 0)

    def test_open_screen_needs_screen_mode(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            ws.send_json({"type": "win_open", "id": 0, "maxw": 1024})
            error = json_of(receive_until(ws, of_type("win_error")))
            self.assertEqual(error["text"], "La finestra non è più disponibile")
            self.assertEqual(self.host.captures, [])

    def test_open_screen_needs_a_screen(self):
        self.host.screen = False
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.assertFalse(self.screen_on(ws)["available"])
            ws.send_json({"type": "win_open", "id": 0, "maxw": 1024})
            receive_until(ws, of_type("win_error"))
            self.assertEqual(self.host.captures, [])

    def test_screen_frames_flow(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.screen_on(ws)
            ws.send_json({"type": "win_open", "id": 0, "maxw": 1024})
            receive_until(ws, is_frame)
            self.assertEqual(self.host.captures[0][0], 0)
            self.assertNotIn(("list",), self.host.calls)

    def test_screen_input_goes_to_the_pointer(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.screen_on(ws)
            ws.send_json({"type": "win_open", "id": 0, "maxw": 1024})
            receive_until(ws, is_frame)
            ws.send_json({"type": "win_input", "kind": "down", "x": 0.5, "y": 0.5})
            self.assertTrue(wait_for(lambda: ("down", "left") in self.pointer.calls))
            self.assertNotIn(("down", "left"), self.backend.calls)

    def test_entering_releases_the_mouse_button(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            ws.send_json(DOWN)  # pressed on the mouse, screen mode comes before the up
            self.screen_on(ws)
            self.assertEqual(self.backend.calls[-1], ("up", "left"))
            ws.send_json(UP)
            self.settle(ws)
            self.assertEqual(self.backend.calls.count(("up", "left")), 1)
            self.assertNotIn(("down", "left"), self.pointer.calls)

    def test_control_lost_while_entering_says_off(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as a, \
                client.websocket_connect(f"/ws?token={TOKEN}") as b:
            a.receive_json()
            b_id = b.receive_json()["client_id"]
            self.tablet.on_enter = lambda: client.post("/api/active", json={"client_id": b_id})
            reply = self.screen_on(a)
            self.assertFalse(reply["on"])
            self.assertEqual(self.pointer.releases, 1)
            # the crash restore, the lost control, and once more after enter in case it came last
            self.assertEqual(self.tablet.leaves, 3)

    def test_touchscreen_touch_goes_to_the_pointer(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.screen_on(ws)
            ws.send_json(DOWN)
            ws.send_json(UP)
            self.settle(ws)
            self.assertEqual([c[0] for c in self.pointer.calls], ["move", "down", "move", "up"])
            self.assertEqual(self.backend.calls, [])

    def test_touch_without_screen_mode_goes_to_the_mouse(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            ws.send_json(DOWN)
            ws.send_json(UP)
            self.settle(ws)
            self.assertEqual(self.pointer.calls, [])
            self.assertIn(("down", "left"), self.backend.calls)

    def test_screen_off_releases_and_leaves_tablet(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.screen_on(ws)
            ws.send_json({"type": "win_open", "id": 0, "maxw": 1024})
            receive_until(ws, is_frame)
            ws.send_json(DOWN)  # still down when the screen mode ends
            leaves = self.tablet.leaves
            ws.send_json({"type": "screen", "on": False})
            self.settle(ws)
            self.assertEqual(self.pointer.releases, 1)
            self.assertEqual(self.tablet.leaves, leaves + 1)
            self.assertEqual(self.backend.calls, [])
            self.assertEqual(self.pointer.calls[-1], ("up", "left"))  # lifted, not by the mouse
            calls = len(self.host.captures)
            ws.send_json({"type": "win_ack", "n": 1})
            self.settle(ws)  # the ack found no stream to wake
            self.assertEqual(len(self.host.captures), calls)
            ws.send_json(DOWN)
            self.settle(ws)
            self.assertIn(("down", "left"), self.backend.calls)  # back on the mouse

    def test_disconnect_lifts_the_touch(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.screen_on(ws)
            ws.send_json(DOWN)
            self.settle(ws)
            leaves = self.tablet.leaves
        self.assertTrue(wait_for(lambda: self.pointer.releases >= 1 and self.tablet.leaves == leaves + 1))
        self.assertIn(("up", "left"), self.pointer.calls)
        self.assertNotIn(("up", "left"), self.backend.calls)

    def test_drag_button_goes_to_the_pointer(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.screen_on(ws)
            self.pointer.calls.clear()
            ws.send_json({"type": "buttons", "button": "left", "action": "down"})  # Trascina
            ws.send_json(DOWN)
            ws.send_json(UP)
            ws.send_json({"type": "buttons", "button": "right", "action": "down"})
            ws.send_json({"type": "buttons", "button": "right", "action": "up"})
            ws.send_json({"type": "buttons", "button": "left", "action": "click"})
            self.settle(ws)
            self.assertEqual(self.pointer.calls[0], ("down", "left"))
            self.assertEqual(self.backend.calls, [("down", "right"), ("up", "right"), ("click", "left")])
            ws.send_json({"type": "buttons", "button": "left", "action": "up"})
            self.settle(ws)
            self.assertEqual(self.pointer.calls[-1], ("up", "left"))
            self.assertNotIn(("up", "left"), self.backend.calls)

    def test_disconnect_lifts_the_drag_button(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.screen_on(ws)
            self.pointer.calls.clear()
            ws.send_json({"type": "buttons", "button": "left", "action": "down"})
            self.settle(ws)
        self.assertTrue(wait_for(lambda: ("up", "left") in self.pointer.calls))
        self.assertEqual(self.pointer.calls, [("down", "left"), ("up", "left")])
        self.assertEqual(self.backend.calls, [])  # no stray down nor up on the mouse

    def test_disconnect_ends_everything_even_if_the_lift_fails(self):
        def broken(button="left"):
            raise OSError("injection refused")

        self.pointer.mouse_up = broken
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.screen_on(ws)
            ws.send_json({"type": "win_open", "id": 0, "maxw": 1024})
            receive_until(ws, is_frame)
            ws.send_json(DOWN)
            self.settle(ws)
            leaves = self.tablet.leaves
        self.assertTrue(wait_for(lambda: self.pointer.releases == 1 and self.tablet.leaves == leaves + 1))

    def test_lost_control_leaves_screen_mode(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as a, \
                client.websocket_connect(f"/ws?token={TOKEN}") as b:
            a.receive_json()
            b_id = b.receive_json()["client_id"]
            self.screen_on(a)
            a.send_json({"type": "win_open", "id": 0, "maxw": 1024})
            receive_until(a, is_frame)
            leaves = self.tablet.leaves
            self.assertEqual(client.post("/api/active", json={"client_id": b_id}).status_code, 200)
            closed = json_of(receive_until(a, of_type("win_closed")))
            self.assertEqual(closed["text"], "Un altro dispositivo ha il controllo")
            self.assertEqual(self.pointer.releases, 1)
            self.assertEqual(self.tablet.leaves, leaves + 1)
            b.send_json(DOWN)
            self.settle(b)
            self.assertIn(("down", "left"), self.backend.calls)  # B is not in screen mode

    def test_switch_off_keeps_screen_mode(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.screen_on(ws)
            ws.send_json({"type": "win_open", "id": 0, "maxw": 1024})
            receive_until(ws, is_frame)
            leaves = self.tablet.leaves
            client.post("/api/windows", json={"enabled": False})
            closed = json_of(receive_until(ws, of_type("win_closed")))
            self.assertEqual(closed["text"], "Finestre spente dal computer")
            self.assertEqual(self.tablet.leaves, leaves)
            self.assertEqual(self.pointer.releases, 0)
            ws.send_json(DOWN)
            self.settle(ws)
            self.assertIn(("down", "left"), self.pointer.calls)
            self.assertEqual(self.backend.calls, [])

    def test_status_says_screen(self):
        client = self.client(on=False)
        self.assertTrue(client.get("/api/windows").json()["screen"])

    def test_crash_restore_at_start(self):
        self.client(on=False)
        self.assertEqual(self.tablet.leaves, 1)
        self.assertEqual(self.tablet.enters, 0)

    def test_shutdown_lifts_and_leaves(self):
        base.BACKEND_CACHE = self.backend
        app = create_app(Settings(token=TOKEN, settings_file=self.file), window_host=self.host,
                         touch_pointer=self.pointer, tablet=self.tablet)
        with TestClient(app):
            pass
        self.assertEqual(self.pointer.releases, 1)
        self.assertEqual(self.tablet.leaves, 2)  # the crash restore, then the shutdown


if __name__ == "__main__":
    unittest.main()
