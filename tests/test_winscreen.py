import io
import unittest

from PIL import Image

from touchbridge.app.windowview.base import SCREEN_ID, View
from touchbridge.app.windowview.winscreen import WindowsScreenHost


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


class WindowsScreenHostTest(unittest.TestCase):
    def setUp(self):
        self.api = FakeApi()
        self.host = WindowsScreenHost(self.api)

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

    def test_other_ids_are_not_captured(self):
        self.assertIsNone(self.host.capture(7, View(), 4))
        self.assertIsNone(self.host.info(7))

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


if __name__ == "__main__":
    unittest.main()
