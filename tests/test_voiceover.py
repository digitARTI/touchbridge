"""What VoiceOver reads is decided by the page's markup."""
import unittest
from html.parser import HTMLParser
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "touchbridge" / "app" / "static"


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class VoiceOverMarkupTest(unittest.TestCase):
    def setUp(self):
        parser = Tags()
        parser.feed((STATIC / "index.html").read_text(encoding="utf-8"))
        self.tags = [attrs for _, attrs in parser.tags]
        self.by_id = {a["id"]: a for a in self.tags if "id" in a}

    def having(self, name):
        return [a for a in self.tags if name in a]

    def test_page_buttons_are_called_like_their_pages(self):
        self.assertEqual([a.get("aria-label") for a in self.having("data-page")],
                         ["Mouse", "Tasti", "Widget", "Dashboard", "Finestre"])

    def test_page_buttons_show_an_icon_and_their_name(self):
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        bar = html[html.index('class="page-bar"'):html.index("</nav>")]
        for name in ["Mouse", "Tasti", "Widget", "Dashboard", "Finestre"]:
            self.assertIn('<span class="page-label" aria-hidden="true">%s</span>' % name, bar)
        self.assertEqual(bar.count('class="icon page-icon" aria-hidden="true"'), 5)

    def test_mode_buttons_are_icons_called_by_name(self):
        for tab, name in (("tab-touchpad", "Touchpad"), ("tab-touchscreen", "Touchscreen")):
            self.assertEqual(self.by_id[tab].get("aria-label"), name)
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        tabs = html[html.index('id="mode-tabs"'):]
        tabs = tabs[:tabs.index("</div>")]
        self.assertEqual(tabs.count('<svg class="icon mode-icon" aria-hidden="true"'), 2)

    def test_icons_are_not_read(self):
        icons = [a for a in self.tags if "icon" in a.get("class", "").split()]
        self.assertTrue(icons)
        self.assertEqual([a for a in icons if a.get("aria-hidden") != "true"], [])

    def test_short_labels_are_read_in_full(self):
        spoken = {a["data-action"]: a.get("aria-label") for a in self.having("data-action")}
        self.assertEqual(spoken["volume_down"], "Abbassa il volume")
        self.assertEqual(spoken["volume_up"], "Alza il volume")
        self.assertEqual(spoken["window_previous"], "Finestra precedente")
        self.assertEqual(spoken["window_next"], "Finestra successiva")
        self.assertEqual(spoken["desktop_previous"], "Scrivania precedente")
        self.assertEqual(spoken["desktop_next"], "Scrivania successiva")

    def test_changing_messages_are_announced(self):
        for name in ("conn-text", "page-name", "keys-msg", "msg", "pair-status"):
            self.assertEqual(self.by_id[name].get("aria-live"), "polite", name)
        self.assertEqual(self.by_id["pair-error"].get("role"), "alert")

    def test_every_page_can_be_hidden_from_the_reader(self):
        self.assertEqual([i for i in range(5) if f"slide-{i}" not in self.by_id], [])

    def test_the_page_does_not_assume_a_mac_or_an_ipad(self):
        for name in ["index.html"] + [p.name for p in STATIC.glob("*s.js") if p.name != "admin.js"] + ["client.js"]:
            # The one sentence about the Mac is shown only when the computer is neither a Mac nor a PC.
            text = (STATIC / name).read_text(encoding="utf-8").replace("Funziona solo sul Mac e su Windows", "")
            for word in ("sul Mac", "al Mac", "Blocca Mac", "Mac non", "questo iPad"):
                self.assertNotIn(word, text, name)


if __name__ == "__main__":
    unittest.main()
