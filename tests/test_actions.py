"""The iPad may only trigger a fixed list of Mac actions. Nothing here touches the real Mac."""
import unittest

from tests.test_token_exposure import TOKEN
from fastapi.testclient import TestClient
from touchbridge.app.actions import APPS, MacActions
from touchbridge.app.config import Settings
from touchbridge.app.input import base
from touchbridge.app.main import create_app


class FakeMac:
    def __init__(self, allowed=True):
        self.commands, self.media, self.keys = [], [], []
        self.allowed = allowed
        self.settings = "false,60,50"  # output muted, input volume, output volume
        self.open_windows, self.focused = ["a", "b", "c"], 0
        self.desktop, self.desktops = 0, 3
        self.raised = []

    def run(self, command):
        self.commands.append(command)
        script = command[-1]
        if "set volume input volume" in script:
            muted, _, volume = self.settings.split(",")
            self.settings = ",".join([muted, script.rsplit(" ", 1)[1], volume])
        if "set volume output muted" in script:
            muted, mic, volume = self.settings.split(",")
            self.settings = ",".join(["false" if muted == "true" else "true", mic, volume])
        return self.settings if "get volume settings" in script and "return" in script else ""

    def press(self, key):
        self.media.append(key)
        if key == 7:  # the real mute key toggles the Mac's output
            muted, rest = self.settings.split(",", 1)
            self.settings = ("false" if muted == "true" else "true") + "," + rest

    def actions(self):
        return MacActions(run=self.run, media=self.press,
                          shortcut=lambda *a: self.keys.append(a), allowed=lambda: self.allowed,
                          windows=lambda: (self.open_windows, self.focused), raise_window=self.raised.append,
                          desktops=lambda: (self.desktop, self.desktops), sleep=lambda _: None)


class MacActionsTest(unittest.TestCase):
    def test_media_keys(self):
        mac = FakeMac()
        for name in ("previous", "play_pause", "next"):
            mac.actions().perform(name)
        self.assertEqual(len(mac.media), 3)

    def test_microphone_toggles_and_restores_the_level(self):
        mac = FakeMac()
        actions = mac.actions()
        self.assertTrue(actions.perform("mic")["mic_muted"])
        self.assertFalse(actions.perform("mic")["mic_muted"])
        self.assertEqual(mac.settings, "false,60,50")

    def test_volume_keys_are_the_real_ones_so_the_mac_shows_its_indicator(self):
        mac = FakeMac()
        for name in ("volume_up", "volume_down", "mute"):
            state = mac.actions().perform(name)
        self.assertEqual(mac.media, [0, 1, 7])
        self.assertEqual(state["volume"], 50)

    def test_volume_still_works_without_the_permission(self):
        mac = FakeMac(allowed=False)
        self.assertTrue(mac.actions().perform("mute")["muted"])
        self.assertEqual(mac.media, [])

    def test_windows_cycle_both_ways_and_wrap(self):
        mac = FakeMac()
        actions = mac.actions()
        actions.perform("window_next")
        actions.perform("window_previous")
        mac.focused = 2
        actions.perform("window_next")
        self.assertEqual(mac.raised, ["b", "c", "a"])

    def test_a_single_window_says_so(self):
        mac = FakeMac()
        mac.open_windows = ["a"]
        self.assertIn("una sola finestra", mac.actions().perform("window_next")["error"])
        self.assertEqual(mac.raised, [])

    def test_desktops_step_with_control_arrows(self):
        mac = FakeMac()
        mac.actions().perform("desktop_next")
        self.assertEqual([k[0] for k in mac.keys], [124])

    def test_desktops_wrap_around_in_both_directions(self):
        mac = FakeMac()
        mac.desktop = 2
        mac.actions().perform("desktop_next")
        self.assertEqual([k[0] for k in mac.keys], [123, 123])
        mac.keys.clear()
        mac.desktop = 0
        mac.actions().perform("desktop_previous")
        self.assertEqual([k[0] for k in mac.keys], [124, 124])

    def test_a_single_desktop_says_so(self):
        mac = FakeMac()
        mac.desktops = 1
        self.assertIn("una sola scrivania", mac.actions().perform("desktop_next")["error"])
        self.assertEqual(mac.keys, [])

    def test_apps_open_by_name_without_a_shell(self):
        mac = FakeMac()
        mac.actions().perform("app_browser")
        self.assertIn(["open", "-a", APPS["app_browser"]], mac.commands)

    def test_lock_and_screenshot_press_shortcuts(self):
        mac = FakeMac()
        mac.actions().perform("lock")
        mac.actions().perform("screenshot")
        self.assertEqual(len(mac.keys), 2)

    def test_missing_permission_is_reported_instead_of_failing_silently(self):
        mac = FakeMac(allowed=False)
        state = mac.actions().perform("play_pause")
        self.assertIn("Accessibilità", state["error"])
        self.assertEqual(mac.media, [])

    def test_unknown_action_runs_nothing(self):
        mac = FakeMac()
        with self.assertRaises(KeyError):
            mac.actions().perform("rm -rf /")
        self.assertEqual(mac.commands, [])


class ActionMessageTest(unittest.TestCase):
    def exchange(self, url, name):
        base.BACKEND_CACHE = base.NoOpBackend()
        mac = FakeMac()
        app = create_app(Settings(token=TOKEN), actions=mac.actions())
        with TestClient(app) as c, c.websocket_connect(url) as ws:
            ws.receive_json()
            ws.send_json({"type": "action", "name": name})
            ws.send_json({"type": "action", "name": "refresh"})
            reply = ws.receive_json() if "token" in url else None
        return mac, reply

    def test_paired_client_gets_the_state_back(self):
        mac, reply = self.exchange(f"/ws?token={TOKEN}", "mute")
        self.assertEqual((reply["type"], reply["muted"]), ("state", True))

    def test_the_page_learns_the_names_of_the_app_keys(self):
        base.BACKEND_CACHE = base.NoOpBackend()
        app = create_app(Settings(token=TOKEN), actions=FakeMac().actions())
        with TestClient(app) as c, c.websocket_connect("/ws") as ws:
            self.assertEqual(ws.receive_json()["apps"]["app_files"], "Finder")

    def test_unpaired_client_can_run_nothing(self):
        mac, _ = self.exchange("/ws", "app_browser")
        self.assertEqual(mac.commands, [])


if __name__ == "__main__":
    unittest.main()
