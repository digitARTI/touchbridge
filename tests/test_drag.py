"""A held button must produce real drag events and never stay stuck."""
import unittest
from unittest import mock

try:
    import Quartz
except ImportError:  # only on the Mac
    Quartz = None
else:
    from touchbridge.app.input.macos_quartz import MacOSBackend

from tests.test_control_access import wait_for
from tests.test_token_exposure import TOKEN, client_from
from touchbridge.app.input import base


class ButtonRecorder(base.NoOpBackend):
    def __init__(self):
        self.events = []

    def mouse_down(self, button="left"):
        self.events.append(("down", button))

    def mouse_up(self, button="left"):
        self.events.append(("up", button))


class StuckButtonTest(unittest.TestCase):
    def test_disconnect_releases_a_held_button(self):
        backend = ButtonRecorder()
        with client_from("192.168.1.50", backend=backend) as c:
            with c.websocket_connect(f"/ws?token={TOKEN}") as ws:
                ws.receive_json()
                ws.send_json({"type": "buttons", "button": "left", "action": "down"})
                self.assertTrue(wait_for(lambda: backend.events))
            self.assertTrue(wait_for(lambda: ("up", "left") in backend.events))


    def test_taking_control_away_releases_a_held_button(self):
        backend = ButtonRecorder()
        with client_from("127.0.0.1", backend=backend) as c:
            with c.websocket_connect(f"/ws?token={TOKEN}") as holder:
                with c.websocket_connect(f"/ws?token={TOKEN}") as other:
                    holder.receive_json()
                    other_id = other.receive_json()["client_id"]
                    holder.send_json({"type": "buttons", "button": "left", "action": "down"})
                    self.assertTrue(wait_for(lambda: backend.events))
                    c.post("/api/active", json={"client_id": other_id})
                    self.assertIn(("up", "left"), backend.events)


@unittest.skipUnless(Quartz, "needs macOS")
class MacDragTest(unittest.TestCase):
    def posted_types(self, actions):
        # Nothing reaches the real cursor: posting and warping are intercepted.
        posted = []
        with mock.patch.object(Quartz, "CGEventPost", lambda tap, ev: posted.append(Quartz.CGEventGetType(ev))), \
             mock.patch.object(Quartz, "CGWarpMouseCursorPosition") as warp, \
             mock.patch.object(Quartz, "CGAssociateMouseAndMouseCursorPosition"):
            actions(MacOSBackend())
        return posted, warp.call_count

    def test_moving_with_a_button_held_posts_drag_events(self):
        def drag(mac):
            mac.mouse_down("left")
            mac.move_absolute(10, 10)
            mac.mouse_up("left")

        posted, _ = self.posted_types(drag)
        self.assertEqual(posted, [Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseDragged,
                                  Quartz.kCGEventLeftMouseUp])

    def test_moving_after_release_only_moves_the_cursor(self):
        def move(mac):
            mac.mouse_down("left")
            mac.mouse_up("left")
            mac.move_absolute(10, 10)

        posted, warps = self.posted_types(move)
        self.assertEqual(len(posted), 2)
        self.assertEqual(warps, 1)


if __name__ == "__main__":
    unittest.main()
