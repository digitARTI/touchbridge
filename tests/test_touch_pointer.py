import threading
import time
import unittest
from pathlib import Path

from touchbridge.app import win32
from touchbridge.app.input import windows_touch
from touchbridge.app.input.windows_touch import TouchPointer, make_touch_pointer

DOWN, UPDATE, UP = win32.TOUCH_DOWN, win32.TOUCH_UPDATE, win32.TOUCH_UP


class FakeApi:
    def __init__(self, refuse=()):
        self.calls = []
        self.refuse = set(refuse)
        self.lock = threading.Lock()

    def init_touch(self):
        return True

    def inject_touch(self, flags, x, y):
        with self.lock:
            self.calls.append((flags, x, y))
        return flags not in self.refuse


class FakeMouse:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def record(*args, **kwargs):
            self.calls.append((name,) + args)
        return record


class TouchPointerTest(unittest.TestCase):
    def make(self, refuse=(), refresh=60):
        api, mouse = FakeApi(refuse), FakeMouse()
        return TouchPointer(mouse, api, refresh=refresh), api, mouse

    def test_down_move_up_are_one_contact(self):
        pointer, api, mouse = self.make()
        pointer.move_absolute(10, 20)
        pointer.mouse_down("left")
        pointer.move_absolute(30, 40)
        pointer.mouse_up("left")
        self.assertEqual(api.calls, [(DOWN, 10, 20), (UPDATE, 30, 40), (UP, 30, 40)])
        self.assertEqual(mouse.calls, [])

    def test_move_without_contact_injects_nothing(self):
        pointer, api, mouse = self.make()
        pointer.move_absolute(5, 6)
        self.assertEqual(api.calls, [])

    def test_refused_down_falls_back_to_mouse(self):
        pointer, api, mouse = self.make(refuse=(DOWN,))
        pointer.move_absolute(10, 20)
        pointer.mouse_down("left")
        pointer.move_absolute(30, 40)
        pointer.mouse_up("left")
        self.assertEqual(api.calls, [(DOWN, 10, 20)])
        self.assertEqual(mouse.calls, [("move_absolute", 10, 20), ("mouse_down", "left"),
                                       ("move_absolute", 30, 40), ("mouse_up", "left")])

    def test_refused_update_lifts_once_and_ignores_the_rest(self):
        pointer, api, mouse = self.make(refuse=(UPDATE,))
        pointer.move_absolute(10, 20)
        pointer.mouse_down("left")
        pointer.move_absolute(30, 40)
        pointer.move_absolute(50, 60)
        pointer.mouse_up("left")
        self.assertEqual(api.calls, [(DOWN, 10, 20), (UPDATE, 30, 40), (UP, 30, 40)])
        self.assertEqual(mouse.calls, [])
        pointer.mouse_down("left")
        self.assertEqual(api.calls[-1], (DOWN, 50, 60))
        pointer.release()

    def test_refused_keep_alive_update_drops_the_contact(self):
        pointer, api, mouse = self.make(refuse=(UPDATE,), refresh=0.01)
        pointer.move_absolute(7, 8)
        pointer.mouse_down("left")
        deadline = time.time() + 5
        while time.time() < deadline and (UP, 7, 8) not in api.calls:
            time.sleep(0.01)
        time.sleep(0.05)
        self.assertEqual(api.calls, [(DOWN, 7, 8), (UPDATE, 7, 8), (UP, 7, 8)])
        pointer.mouse_up("left")
        self.assertEqual(len(api.calls), 3)
        self.assertEqual(mouse.calls, [])

    def test_refused_up_gives_up_quietly(self):
        pointer, api, mouse = self.make(refuse=(UP,))
        pointer.move_absolute(10, 20)
        pointer.mouse_down("left")
        pointer.mouse_up("left")
        self.assertEqual(mouse.calls, [])
        pointer.mouse_down("left")
        self.assertEqual(api.calls, [(DOWN, 10, 20), (UP, 10, 20), (DOWN, 10, 20)])
        self.assertEqual(mouse.calls, [])
        pointer.release()

    def test_second_down_lifts_the_old_contact(self):
        pointer, api, mouse = self.make()
        pointer.move_absolute(1, 2)
        pointer.mouse_down("left")
        pointer.move_absolute(3, 4)
        pointer.mouse_down("left")
        self.assertEqual(api.calls, [(DOWN, 1, 2), (UPDATE, 3, 4), (UP, 3, 4), (DOWN, 3, 4)])
        pointer.release()

    def test_held_finger_is_refreshed(self):
        pointer, api, mouse = self.make(refresh=0.01)
        pointer.move_absolute(7, 8)
        pointer.mouse_down("left")
        deadline = time.time() + 5
        while time.time() < deadline and len(api.calls) < 3:
            time.sleep(0.01)
        pointer.mouse_up("left")
        self.assertGreaterEqual(len(api.calls), 4)
        self.assertEqual(api.calls[0], (DOWN, 7, 8))
        self.assertTrue(all(c == (UPDATE, 7, 8) for c in api.calls[1:-1]))
        self.assertEqual(api.calls[-1], (UP, 7, 8))
        count = len(api.calls)
        time.sleep(0.1)
        self.assertEqual(len(api.calls), count)

    def test_release_lifts_a_contact(self):
        pointer, api, mouse = self.make()
        pointer.move_absolute(7, 8)
        pointer.mouse_down("left")
        pointer.release()
        self.assertEqual(api.calls, [(DOWN, 7, 8), (UP, 7, 8)])
        pointer.release()
        self.assertEqual(len(api.calls), 2)

    def test_release_lets_go_of_the_mouse_button(self):
        pointer, api, mouse = self.make(refuse=(DOWN,))
        pointer.mouse_down("left")
        pointer.release()
        self.assertEqual(mouse.calls[-1], ("mouse_up", "left"))

    def test_release_without_contact_does_nothing(self):
        pointer, api, mouse = self.make()
        pointer.release()
        self.assertEqual(api.calls, [])
        self.assertEqual(mouse.calls, [])

    def test_right_click_and_scroll_go_to_the_mouse(self):
        pointer, api, mouse = self.make()
        pointer.mouse_down("right")
        pointer.mouse_up("right")
        pointer.click("left", 2)
        pointer.scroll(1, 2)
        pointer.move_relative(3, 4)
        self.assertEqual(api.calls, [])
        self.assertEqual(mouse.calls, [("mouse_down", "right"), ("mouse_up", "right"),
                                       ("click", "left", 2), ("scroll", 1, 2),
                                       ("move_relative", 3, 4)])

    def test_make_needs_windows_and_touch_support(self):
        api = FakeApi()
        saved = windows_touch.sys.platform
        try:
            windows_touch.sys.platform = "darwin"
            self.assertIsNone(make_touch_pointer(FakeMouse(), api))
            windows_touch.sys.platform = "win32"
            self.assertIsInstance(make_touch_pointer(FakeMouse(), api), TouchPointer)
            api.init_touch = lambda: False
            self.assertIsNone(make_touch_pointer(FakeMouse(), api))
        finally:
            windows_touch.sys.platform = saved

    @unittest.skipUnless(__import__("sys").platform == "darwin", "macOS only")
    def test_no_pointer_off_windows(self):
        self.assertIsNone(make_touch_pointer(FakeMouse()))


class ReadmeTest(unittest.TestCase):
    """Windows keeps programs run as administrator from any injected input, mouse
    included: the README must not promise them a mouse click in place of the touch."""

    def test_admin_programs_are_not_promised_the_mouse(self):
        readme = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
        admin = [line for line in readme.split("\n") if "come amministratore" in line and "Touchscreen" in line]
        self.assertTrue(admin)
        for line in admin:
            self.assertRegex(line, "né (al|col) mouse")
            self.assertNotIn("clic del mouse al posto", line)
            self.assertNotIn("solo come al mouse", line)
            self.assertNotIn("lì arriva un clic", line)


if __name__ == "__main__":
    unittest.main()
