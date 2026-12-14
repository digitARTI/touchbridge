import io
import os
import unittest

from PIL import Image

from touchbridge.app.windowview.base import SCREEN_ID, View
from touchbridge.app.windowview.winscreen import WindowsWindowHost


class FakeApi:
    """A 4x2 picture: red on the left half, blue on the right (BGRA, top-down)."""

    def __init__(self):
        self.size = (1920, 1080)
        self.pixels = (b"\x00\x00\xff\xff" * 2 + b"\xff\x00\x00\xff" * 2) * 2
        self.pressed = []

    def grab_screen(self):
        return 4, 2, self.pixels

    def screen_size(self):
        return self.size

    def press(self, *keys):
        self.pressed.append(keys)

    def type_text(self, text):
        pass

    # windows: 4x2 pictures again, with a frame of the whole picture
    windows = []          # (handle, pid, title, (left, top, right, bottom)), front to back
    front = None
    raised = []
    printed = []
    grabbed = []
    raises_to_front = True

    def app_windows(self):
        return list(self.windows)

    def window(self, handle):
        for h, pid, title, frame in self.windows:
            if h == handle:
                return pid, title, frame
        return None

    def front_root(self):
        return self.front

    def raise_window(self, handle):
        self.raised.append(handle)
        if self.raises_to_front:
            self.front = handle
        return self.raises_to_front

    def print_window(self, handle):
        self.printed.append(handle)
        return 4, 2, self.pixels, (0, 0, 4, 2)

    def grab_rect(self, left, top, width, height):
        self.grabbed.append((left, top, width, height))
        return 4, 2, self.pixels

    inside = None  # client_rect answer; None: Windows could not tell

    def client_rect(self, handle):
        return self.inside

    def program_path(self, pid):
        return {7: r"C:\Program Files\Google\chrome.exe",
                8: r"C:\Windows\System32\ApplicationFrameHost.exe",
                9: r"C:\Tools\tool.exe"}.get(pid)

    def program_description(self, path):
        return "Google Chrome" if path.endswith("chrome.exe") else None


class WindowsWindowHostTest(unittest.TestCase):
    def setUp(self):
        self.api = FakeApi()
        self.host = WindowsWindowHost(self.api)

    def test_capture_scales_to_maxw_and_compresses(self):
        frame = self.host.capture(SCREEN_ID, View(), 2)
        self.assertEqual((frame.width, frame.height), (2, 1))
        self.assertTrue(frame.jpeg.startswith(b"\xff\xd8"))

    def test_same_pixels_same_digest(self):
        a = self.host.capture(SCREEN_ID, View(), 4)
        b = self.host.capture(SCREEN_ID, View(), 4)
        self.assertEqual(a.digest, b.digest)
        self.api.pixels = b"\x00" * 32
        self.assertNotEqual(a.digest, self.host.capture(SCREEN_ID, View(), 4).digest)

    def test_zoomed_view_crops(self):
        frame = self.host.capture(SCREEN_ID, View(0.5, 0, 0.5, 0.5), 4)
        self.assertEqual((frame.width, frame.height), (2, 1))
        r, g, b = Image.open(io.BytesIO(frame.jpeg)).convert("RGB").getpixel((0, 0))
        self.assertGreater(b, 200)
        self.assertLess(r, 60)

    def test_unknown_windows_are_not_captured(self):
        self.assertIsNone(self.host.capture(7, View(), 4))
        self.assertIsNone(self.host.info(7))
        self.assertIsNone(self.host.snapshot(7))
        self.assertIsNone(self.host.thumbnail(7, 120))

    def test_capture_is_none_when_the_grab_fails(self):
        def fail():
            raise OSError("no desktop")
        self.api.grab_screen = fail
        self.assertIsNone(self.host.capture(SCREEN_ID, View(), 4))

    def test_info_follows_the_screen_size(self):
        self.assertEqual((self.host.info(0).w, self.host.info(0).h), (1920, 1080))
        self.api.size = (1280, 720)
        self.assertEqual((self.host.info(0).w, self.host.info(0).h), (1280, 720))

    def test_keys_use_ctrl_for_cmd(self):
        self.host.press_key("c", True)
        self.host.press_key("enter", False)
        self.assertEqual(self.api.pressed, [(0x11, 0x43), (0x0D,)])



CHROME = (101, 7, "Posta - Chrome", (100, 50, 900, 650))
CALC = (102, 8, "Calcolatrice", (0, 0, 400, 600))
TOOL = (103, 9, "Strumento", (10, 10, 1010, 710))


class WindowsWindowsTest(unittest.TestCase):
    def setUp(self):
        self.api = FakeApi()
        self.api.windows = [CHROME, CALC, TOOL]
        self.api.raised, self.api.printed, self.api.grabbed = [], [], []
        self.now = [0.0]
        self.host = WindowsWindowHost(self.api, clock=lambda: self.now[0],
                                      sleep=lambda s: self.now.__setitem__(0, self.now[0] + s))

    def test_supported_and_permitted(self):
        self.assertTrue(self.host.supported())
        self.assertTrue(self.host.permitted())
        self.assertTrue(self.host.has_screen())

    def test_list_names_programs_and_keeps_the_order(self):
        names = [(w.id, w.app, w.title) for w in self.host.list()]
        self.assertEqual(names, [(101, "Google Chrome", "Posta - Chrome"),
                                 (102, "Calcolatrice", "Calcolatrice"),  # store app: its title
                                 (103, "tool", "Strumento")])            # no description: file name

    def test_list_drops_small_windows_and_our_own(self):
        self.api.windows = [(201, 9, "Piccola", (0, 0, 199, 400)), (202, 9, "Bassa", (0, 0, 400, 149)),
                            (203, os.getpid(), "Touchbridge", (0, 0, 800, 600)), TOOL]
        self.assertEqual([w.id for w in self.host.list()], [103])

    def test_info_uses_the_visible_frame(self):
        w = self.host.info(101)
        self.assertEqual((w.x, w.y, w.w, w.h), (100, 50, 800, 600))
        self.api.windows = [CALC]  # closed or minimized
        self.assertIsNone(self.host.info(101))

    def test_a_window_in_front_is_copied_from_the_screen(self):
        self.api.front = 101
        frame = self.host.capture(101, View(), 4)
        self.assertEqual((frame.width, frame.height), (4, 2))
        self.assertEqual(self.api.grabbed, [(100, 50, 800, 600)])
        self.assertEqual(self.api.printed, [])

    def test_a_covered_window_is_printed(self):
        self.api.front = 102
        frame = self.host.capture(101, View(0.5, 0, 0.5, 1), 4)
        self.assertEqual((frame.width, frame.height), (2, 2))
        self.assertEqual(self.api.printed, [101])
        self.assertEqual(self.api.grabbed, [])

    def test_printed_picture_is_cut_to_the_frame(self):
        self.api.print_window = lambda h: (4, 2, self.api.pixels, (2, 0, 2, 2))  # right half: blue
        frame = self.host.thumbnail(101, 120)
        self.assertEqual((frame.width, frame.height), (2, 2))
        r, g, b = Image.open(io.BytesIO(frame.jpeg)).convert("RGB").getpixel((0, 0))
        self.assertGreater(b, 200)

    def test_a_failed_print_is_no_picture(self):
        def fail(h):
            raise OSError("gone")
        self.api.print_window = fail
        self.assertIsNone(self.host.capture(101, View(), 4))
        self.assertIsNone(self.host.snapshot(101))

    def test_snapshot_is_grey_and_never_from_the_screen(self):
        self.api.front = 101
        pixels, w, h = self.host.snapshot(101)
        self.assertEqual((w, len(pixels)), (160, 160 * h))
        self.assertEqual(self.api.grabbed, [])

    def test_snapshot_leaves_out_title_bar_and_menus(self):
        self.api.print_window = lambda h: (800, 600, b"\x80" * 800 * 600 * 4, (0, 0, 800, 600))
        self.api.inside = (108, 110, 892, 642)  # 60 pixels of title and menu, 8 of border
        _, w, h = self.host.snapshot(101)
        self.assertEqual((w, h), (160, round(532 * 160 / 784)))

    def test_snapshot_keeps_the_whole_window_when_the_inside_is_unknown(self):
        self.api.print_window = lambda h: (800, 600, b"\x80" * 800 * 600 * 4, (0, 0, 800, 600))
        _, w, h = self.host.snapshot(101)
        self.assertEqual((w, h), (160, 120))

    def test_bring_to_front_raises_and_waits(self):
        self.assertTrue(self.host.bring_to_front(101))
        self.assertEqual(self.api.raised, [101])
        self.assertTrue(self.host.bring_to_front(101))
        self.assertEqual(self.api.raised, [101])  # already in front: nothing to do

    def test_bring_to_front_gives_up(self):
        self.api.raises_to_front = False
        self.assertFalse(self.host.bring_to_front(101, 0.1))
        self.assertGreaterEqual(self.now[0], 0.1)

    def test_bring_to_front_of_a_closed_window(self):
        self.assertFalse(self.host.bring_to_front(999))
        self.assertEqual(self.api.raised, [])


class FrameInPictureTest(unittest.TestCase):
    def test_invisible_borders_are_cut(self):
        from touchbridge.app.win32 import frame_in_picture
        self.assertEqual(frame_in_picture((0, 0, 816, 639), (7, 0, 809, 632)), (7, 0, 802, 632))

    def test_a_frame_outside_keeps_the_whole_picture(self):
        from touchbridge.app.win32 import frame_in_picture
        self.assertEqual(frame_in_picture((0, 0, 100, 50), (200, 0, 300, 50)), (0, 0, 100, 50))


if __name__ == "__main__":
    unittest.main()
