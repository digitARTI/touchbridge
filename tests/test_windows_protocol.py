"""The window messages: bad values are rejected, out-of-range ones corrected."""
import unittest

from pydantic import ValidationError

from touchbridge.app.protocol import ScreenMode, WinAck, WinInput, WinList, WinOpen, WinSize, WinTabs, WinView
from touchbridge.app.windowview.base import SCREEN_ID, UnsupportedHost


class WindowProtocolTests(unittest.TestCase):
    def test_view_rejects_zoom_beyond_six(self):
        with self.assertRaises(ValidationError):
            WinView(x=0, y=0, w=0.1, h=0.1, s=1)

    def test_view_rejects_non_square(self):
        with self.assertRaises(ValidationError):
            WinView(x=0, y=0, w=0.5, h=0.4, s=1)

    def test_view_clamps_position(self):
        v = WinView(x=0.9, y=-1, w=0.5, h=0.5, s=1)
        self.assertEqual(v.x, 0.5)
        self.assertEqual(v.y, 0)

    def test_view_sequence_range(self):
        with self.assertRaises(ValidationError):
            WinView(x=0, y=0, w=1, h=1, s=65536)
        self.assertEqual(WinView(x=0, y=0, w=1, h=1, s=65535).s, 65535)

    def test_maxw_is_clamped(self):
        self.assertEqual(WinOpen(id=1, maxw=5000).maxw, 2048)
        self.assertEqual(WinSize(maxw=10).maxw, 320)
        self.assertEqual(WinSize(maxw=800).maxw, 800)

    def test_ack(self):
        self.assertEqual(WinAck(n=3).n, 3)

    def test_text_limit(self):
        with self.assertRaises(ValidationError):
            WinInput(kind="text", text="a" * 1001)
        self.assertEqual(len(WinInput(kind="text", text="a" * 1000).text), 1000)

    def test_text_required(self):
        with self.assertRaises(ValidationError):
            WinInput(kind="text")

    def test_cmd_only_with_edit_keys(self):
        with self.assertRaises(ValidationError):
            WinInput(kind="key", k="tab", cmd=True)
        self.assertTrue(WinInput(kind="key", k="c", cmd=True).cmd)

    def test_unknown_key_rejected(self):
        with self.assertRaises(ValidationError):
            WinInput(kind="key", k="f4")
        with self.assertRaises(ValidationError):
            WinInput(kind="key")

    def test_pointer_needs_coordinates(self):
        with self.assertRaises(ValidationError):
            WinInput(kind="tap")
        with self.assertRaises(ValidationError):
            WinInput(kind="tap", x=0.5)
        with self.assertRaises(ValidationError):
            WinInput(kind="tap", x=1.5, y=0.5)
        self.assertEqual(WinInput(kind="scroll", x=0.1, y=0.2, ny=-1).ny, -1)

    def test_clicks_and_scroll_ranges(self):
        with self.assertRaises(ValidationError):
            WinInput(kind="tap", x=0, y=0, clicks=3)
        with self.assertRaises(ValidationError):
            WinInput(kind="scroll", x=0, y=0, ny=1.5)
        with self.assertRaises(ValidationError):
            WinInput(kind="scroll", x=0, y=0, nx=-1.5)

    def test_unknown_kind_rejected(self):
        with self.assertRaises(ValidationError):
            WinInput(kind="explode")


class WinTabsTest(unittest.TestCase):
    def test_valid(self):
        m = WinTabs(ids=[5, 9], active=9)
        self.assertEqual((m.ids, m.active), ([5, 9], 9))
        self.assertIsNone(WinTabs(ids=[]).active)

    def test_rejects(self):
        for bad in ({"ids": list(range(7))}, {"ids": [5, 5]}, {"ids": [5], "active": 9}, {"ids": ["x"]}):
            with self.assertRaises(ValidationError):
                WinTabs(**bad)


class WinListTest(unittest.TestCase):
    def test_thumbs(self):
        self.assertEqual(WinList().thumbs, 0)
        self.assertEqual(WinList(thumbs=120).thumbs, 120)
        self.assertEqual(WinList(thumbs=480).thumbs, 480)
        for bad in (119, 481, -1):
            with self.assertRaises(ValidationError):
                WinList(thumbs=bad)

    def test_screen_mode_needs_on(self):
        with self.assertRaises(ValidationError):
            ScreenMode()
        self.assertIs(ScreenMode(on=True).on, True)

    def test_screen_id_is_zero(self):
        self.assertEqual(SCREEN_ID, 0)
        self.assertEqual(WinOpen(id=SCREEN_ID, maxw=768).id, 0)

    def test_hosts_have_no_screen_by_default(self):
        self.assertIs(UnsupportedHost().has_screen(), False)


if __name__ == "__main__":
    unittest.main()
