"""client.js recognises some of the server's texts: they must not drift apart."""
import unittest
from pathlib import Path

from touchbridge.app.main import SWITCHED_OFF
from touchbridge.app.windowview.stream import GONE

CLIENT = Path(__file__).resolve().parent.parent / "touchbridge" / "app" / "static" / "client.js"


class ClientTextsTest(unittest.TestCase):
    def test_client_knows_the_switch_off_reason(self):
        self.assertIn(f"var SWITCHED_OFF = '{SWITCHED_OFF}';", CLIENT.read_text(encoding="utf-8"))

    def test_client_knows_the_gone_reason(self):
        self.assertIn(f"var GONE = '{GONE}';", CLIENT.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
