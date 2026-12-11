import ctypes
import unittest
from unittest import mock

from touchbridge.app import win32


class Win32TouchTest(unittest.TestCase):
    @unittest.skipUnless(ctypes.sizeof(ctypes.c_void_p) == 8, "the sizes are the 64-bit ones")
    def test_touch_structures_have_the_windows_sizes(self):
        self.assertEqual(ctypes.sizeof(win32.POINTER_INFO), 96)
        self.assertEqual(ctypes.sizeof(win32.POINTER_TOUCH_INFO), 144)
        self.assertEqual(win32.POINTER_INFO.ptPixelLocation.offset, 32)
        self.assertEqual(win32.POINTER_TOUCH_INFO.rcContact.offset, 104)

    def test_inject_touch_accepts_floats_and_never_raises(self):
        user32 = mock.Mock()
        user32.InjectTouchInput.return_value = 1
        with mock.patch.object(win32, "_user32", return_value=user32):
            self.assertTrue(win32.inject_touch(win32.TOUCH_DOWN, 10.6, 20.4))
        self.assertFalse(win32.inject_touch(win32.TOUCH_DOWN, "x", None))

    def test_touch_flags(self):
        self.assertEqual(win32.PT_TOUCH, 2)
        self.assertEqual(win32.TOUCH_DOWN, 0x00010000 | 0x2 | 0x4)
        self.assertEqual(win32.TOUCH_UPDATE, 0x00020000 | 0x2 | 0x4)
        self.assertEqual(win32.TOUCH_UP, 0x00040000)
        self.assertEqual(win32.TOUCH_MASK_NONE, 0)

    def test_import_is_safe_off_windows(self):
        for name in ("grab_screen", "init_touch", "inject_touch", "tablet_mode",
                     "set_tablet_mode", "is_windows_10"):
            self.assertTrue(callable(getattr(win32, name)), name)


class _FakeGdi:
    def __init__(self, fail_blt=False):
        self.calls, self.fail_blt = [], fail_blt

    def __getattr__(self, name):
        def call(*args):
            self.calls.append((name, args))
            if name == "CreateCompatibleDC":
                return 11
            if name == "CreateCompatibleBitmap":
                return 22
            if name == "SelectObject":
                return 33 if args[1] == 22 else 22
            if name == "BitBlt":
                return 0 if self.fail_blt else 1
            if name == "GetDIBits":
                return args[3]
            return 1
        return call

    def names(self):
        return [name for name, _ in self.calls]


class GrabScreenTest(unittest.TestCase):
    def grab(self, gdi):
        user32 = mock.Mock()
        user32.GetDC.return_value = 99
        with mock.patch.object(win32, "_user32", return_value=user32), \
                mock.patch.object(win32, "_gdi32", return_value=gdi), \
                mock.patch.object(win32, "screen_size", return_value=(2, 1)), \
                mock.patch.object(ctypes, "get_last_error", create=True, return_value=0):
            try:
                return win32.grab_screen()
            finally:
                self.released = user32.ReleaseDC.called

    def test_bitmap_is_deselected_before_reading_and_deleting(self):
        gdi = _FakeGdi()
        self.assertEqual(self.grab(gdi)[:2], (2, 1))
        self.assertEqual(gdi.names(), ["CreateCompatibleDC", "CreateCompatibleBitmap", "SelectObject",
                                       "BitBlt", "SelectObject", "GetDIBits", "DeleteDC", "DeleteObject"])
        self.assertEqual(gdi.calls[4][1], (11, 33))  # the old object goes back
        self.assertTrue(self.released)

    def test_everything_is_released_when_blit_fails(self):
        gdi = _FakeGdi(fail_blt=True)
        with self.assertRaises(OSError):
            self.grab(gdi)
        self.assertEqual(gdi.names()[-3:], ["SelectObject", "DeleteDC", "DeleteObject"])
        self.assertEqual(gdi.calls[-3][1], (11, 33))
        self.assertTrue(self.released)


if __name__ == "__main__":
    unittest.main()
