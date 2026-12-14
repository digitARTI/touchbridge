"""The client page must not depend on emoji that old Android fonts lack.

Android 4.4 (Chrome 63, checked on a Lenovo B8000) shows nothing for these
characters, so the buttons that used them were left without an icon.
"""
import re
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "touchbridge" / "app" / "static"

# Seen blank on Android 4.4: mouse, keyboard, card index dividers, previous, play/pause, next.
MISSING_ON_ANDROID_44 = [0x1F5B1, 0x2328, 0x1F5C2, 0x23EE, 0x23EF, 0x23ED]


class AndroidGlyphsTest(unittest.TestCase):
    def setUp(self):
        self.html = (STATIC / "index.html").read_text(encoding="utf-8")

    def test_page_avoids_glyphs_missing_on_android_44(self):
        for cp in MISSING_ON_ANDROID_44:
            self.assertNotIn(chr(cp), self.html, "U+%04X" % cp)
            self.assertNotIn("&#%d;" % cp, self.html, "U+%04X" % cp)
            self.assertNotIn("&#x%x;" % cp, self.html.lower(), "U+%04X" % cp)

    def test_page_bar_icons_are_drawn(self):
        bar = self.html[self.html.index('class="page-bar"'):self.html.index("</nav>")]
        self.assertEqual(bar.count('<svg class="icon page-icon" aria-hidden="true" focusable="false"'), 5)

    def test_media_keys_are_drawn(self):
        for action in ("previous", "play_pause", "next"):
            button = re.search(r'<button data-action="%s"[^>]*>(.*?)</button>' % action, self.html).group(1)
            self.assertIn('<svg class="icon" aria-hidden="true" focusable="false"', button)


if __name__ == "__main__":
    unittest.main()
