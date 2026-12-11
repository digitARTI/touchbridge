"""Safari 9 silently drops newer CSS and cannot parse newer JavaScript."""
import re
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "touchbridge" / "app" / "static"
SCRIPTS = ["client.js", "wintabs.js", "windows.js"] + sorted(p.name for p in STATIC.glob("widgets*.js"))


class Ios9CompatTest(unittest.TestCase):
    def test_stylesheet_avoids_properties_safari_9_ignores(self):
        css = (STATIC / "style.css").read_text(encoding="utf-8")
        for pattern in (r"\binset\s*:", r"(?<![-\w])gap\s*:"):
            self.assertEqual(re.findall(pattern, css), [], pattern)

    def test_every_class_used_by_the_control_page_is_styled(self):
        css = (STATIC / "style.css").read_text(encoding="utf-8")
        used = set()
        patterns = (
            r'class(?:Name)?\s*=\s*["\']([^"\'+]+)["\']',            # class="a b", el.className = 'a'
            r'\bmake\(\s*["\'][\w-]+["\']\s*,\s*["\']([^"\'+]+)["\']',  # make('div', 'a b')
            r'classList\.(?:add|toggle)\(\s*["\']([^"\'+]+)["\']',     # el.classList.add('a')
        )
        for name in ["index.html"] + SCRIPTS:
            text = (STATIC / name).read_text(encoding="utf-8")
            for pattern in patterns:
                for value in re.findall(pattern, text):
                    used.update(value.split())
        used = {c for c in used if not c.endswith("-")}  # 'dot-' + state: a prefix, not a class
        self.assertEqual(sorted(c for c in used if not re.search(r"\." + re.escape(c) + r"(?![\w-])", css)), [])

    def test_legacy_scripts_stay_es5(self):
        for name in SCRIPTS:
            code = re.sub(r"//[^\n]*", "", (STATIC / name).read_text(encoding="utf-8"))
            for pattern in (r"=>", r"\bconst\s", r"\blet\s", r"`"):
                self.assertEqual(re.findall(pattern, code), [], f"{name}: {pattern}")

    def test_added_to_the_home_screen_it_opens_without_safari_around(self):
        page = (STATIC / "index.html").read_text(encoding="utf-8")
        for line in ('name="apple-mobile-web-app-capable" content="yes"',
                     'name="apple-mobile-web-app-status-bar-style" content="black"',
                     'name="apple-mobile-web-app-title" content="Touchbridge"',
                     'rel="apple-touch-icon" href="/static/icon.png"'):
            self.assertIn(line, page)
        icon = (STATIC / "icon.png").read_bytes()
        self.assertEqual(icon[:8], b"\x89PNG\r\n\x1a\n")
        width, height = int.from_bytes(icon[16:20], "big"), int.from_bytes(icon[20:24], "big")
        self.assertEqual((width, height), (180, 180))


if __name__ == "__main__":
    unittest.main()
