"""The widget requests, against a fake computer and a fake internet."""
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from tests.test_token_exposure import TOKEN
from touchbridge.app import hostwidgets, netwidgets
from touchbridge.app.config import Settings
from touchbridge.app.input import base
from touchbridge.app.host_mac import MacSystem, parse_battery, parse_memory, parse_netstat
from touchbridge.app.host_windows import WindowsSystem, parse_netstat as windows_netstat, parse_tasklist
from touchbridge.app.hostwidgets import HostWidgets, NoPermission, web_address
from touchbridge.app.main import create_app

STATIC = Path(__file__).resolve().parent.parent / "touchbridge" / "app" / "static"


class Recorder:
    """Stands for the computer: remembers what it was told to do."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def call(*args):
            self.calls.append((name, args))
            return {"outputs": [(7, "Casse", True), (9, "Cuffie", False)], "volume": 40,
                    "clipboard": "ciao", "battery": (80, False, 95)}.get(name)
        return call


class Wall:
    """The clock on the wall: unlike a timer it goes on while the computer sleeps."""
    now = 5000.0

    def __call__(self):
        return Wall.now


class FakeTimer:
    made = []

    def __init__(self, seconds, run):
        self.seconds, self.run, self.cancelled, self.daemon = seconds, run, False, False
        FakeTimer.made.append(self)

    def start(self):
        pass

    def cancel(self):
        self.cancelled = True


def widgets(**extra):
    FakeTimer.made = []
    Wall.now = 5000.0
    home = Path(tempfile.mkdtemp())
    return HostWidgets(system=Recorder(), net=Recorder(), home=home, timer=FakeTimer, clock=lambda: 1000.0, wall=Wall(), **extra)


class ArgumentsTest(unittest.TestCase):
    def test_every_request_of_the_page_is_in_the_fixed_list(self):
        asked = set()
        for path in STATIC.glob("widgets*.js"):
            code = path.read_text(encoding="utf-8")
            asked.update(re.findall(r"w\.(?:ask|act)\('(\w+)'", code))
            asked.update(re.findall(r"reading\('\w+', '[^']+', '(\w+)'", code))
            asked.update(re.findall(r"keys\('\w+', '[^']+', '(\w+)'", code))
            asked.update(re.findall(r"place\('\w+', '[^']+', '(\w+)'", code))
        self.assertEqual(asked - {"clients"}, set(hostwidgets.NAMES))

    def test_every_name_has_code_behind_it(self):
        for name in hostwidgets.NAMES:
            if name in hostwidgets.FROM_THE_NETWORK:
                self.assertTrue(hasattr(netwidgets.NetWidgets, name), name)
            else:
                self.assertTrue(hasattr(HostWidgets, "do_" + name), name)

    def test_an_unknown_name_does_nothing(self):
        host = widgets()
        for name in ("run", "__init__", "do_cpu", "perform"):
            self.assertIn("error", host.perform(name, {}))
        self.assertEqual(host.system.calls, [])

    def test_only_web_addresses_are_opened(self):
        self.assertEqual(web_address("wikipedia.org"), "https://wikipedia.org")
        self.assertEqual(web_address(" http://a.example/x?y=1 "), "http://a.example/x?y=1")
        for bad in ("file:///etc/passwd", "calc", "ms-settings://x.y", "javascript://a.b/%0a", "a b.com",
                    "C:\\Windows\\x.exe", "-a Terminal.app"):
            with self.assertRaises(ValueError, msg=bad):
                web_address(bad)

    def test_power_needs_a_confirmation_and_leaves_time_to_cancel(self):
        host = widgets()
        self.assertIn("error", host.perform("power", {"what": "shutdown", "minutes": 0}))
        self.assertIn("error", host.perform("power", {"what": "format", "minutes": 0, "confirm": True}))
        self.assertEqual(FakeTimer.made, [])
        host.perform("power", {"what": "shutdown", "minutes": 0, "confirm": True})
        self.assertEqual(host.perform("power_state", {})["data"]["seconds"], 10)
        self.assertEqual(host.system.calls, [])
        host.perform("power_cancel", {})
        self.assertTrue(FakeTimer.made[0].cancelled)

    def test_a_second_power_order_replaces_the_first(self):
        host = widgets()
        host.perform("power", {"what": "sleep", "minutes": 30, "confirm": True})
        host.perform("power", {"what": "restart", "minutes": 0, "confirm": True})
        self.assertTrue(FakeTimer.made[0].cancelled)
        pass_time(10)
        self.assertEqual(host.system.calls, [("power", ("restart",))])

    def test_reminders_ring_once_and_can_be_cancelled(self):
        host = widgets()
        added = host.perform("reminder_add", {"text": " pasta ", "minutes": 8})["data"]
        self.assertEqual([(r["text"], r["seconds"]) for r in added["reminders"]], [("pasta", 480)])
        pass_time(480)
        self.assertEqual(host.system.calls, [("notify", ("pasta",))])
        self.assertEqual(host.perform("reminder_list", {})["data"]["reminders"], [])
        second = host.perform("reminder_add", {"text": "x", "minutes": 1})["data"]["reminders"][0]
        host.perform("reminder_cancel", {"id": second["id"]})
        self.assertTrue(FakeTimer.made[-1].cancelled)

    def test_reminders_are_limited(self):
        host = widgets()
        for _ in range(20):
            host.perform("reminder_add", {"text": "x", "minutes": 1})
        self.assertIn("error", host.perform("reminder_add", {"text": "x", "minutes": 1}))

    def test_wrong_arguments_never_reach_the_computer(self):
        host = widgets()
        for name, args in (("volume_set", {"level": 200}), ("volume_set", {"level": "5; rm"}),
                           ("type_text", {"text": "x" * 3000}), ("clipboard_set", {}),
                           ("shortcut", {"name": "format"}), ("slides", {"name": "x"}),
                           ("brightness", {"direction": "sideways"}), ("awake", {"minutes": 100000}),
                           ("open_favorite", {"name": "../.ssh"}), ("output_set", {"id": 1234}),
                           ("reminder_add", {"text": "x", "minutes": True})):
            self.assertIn("error", host.perform(name, args), name)
        self.assertEqual([c for c in host.system.calls if c[0] != "outputs"], [])

    def test_typed_text_loses_control_characters(self):
        host = widgets()
        host.perform("type_text", {"text": "a\x1b[2J\r\nb"})
        self.assertEqual(host.system.calls, [("type_text", ("a[2J\nb",))])

    def test_favourites_come_from_the_computer(self):
        host = widgets()
        (host.home / "Downloads").mkdir()
        self.assertEqual(host.perform("favorites", {})["data"], {"names": ["Download"]})
        folder = host.home / ".touchbridge"
        folder.mkdir()
        (folder / "favorites.json").write_text(json.dumps({"Posta": "https://mail.example"}), encoding="utf-8")
        host.perform("open_favorite", {"name": "Posta"})
        self.assertEqual(host.system.calls, [("open", ("https://mail.example",))])

    def test_a_missing_permission_and_a_crash_are_said(self):
        class Broken(Recorder):
            def shortcut(self, name):
                raise NoPermission()

            def cpu(self):
                raise RuntimeError("boom")

        host = HostWidgets(system=Broken(), net=Recorder())
        self.assertEqual(host.perform("shortcut", {"name": "copy"})["error"], hostwidgets.NEEDS_PERMISSION)
        self.assertEqual(host.perform("cpu", {})["error"], "Non riuscito")


def pass_time(seconds):
    """Let the wall clock move, then let the last timer look at it."""
    Wall.now += seconds
    FakeTimer.made[-1].run()


class DeadlineTest(unittest.TestCase):
    def test_time_asleep_counts(self):
        host = widgets()
        host.perform("reminder_add", {"text": "pasta", "minutes": 30})
        pass_time(5)
        self.assertEqual(host.system.calls, [])
        pass_time(8 * 3600)  # the lid was closed overnight: ring at once
        self.assertEqual(host.system.calls, [("notify", ("pasta",))])

    def test_a_shutdown_missed_during_sleep_is_dropped(self):
        host = widgets()
        host.perform("power", {"what": "shutdown", "minutes": 30, "confirm": True})
        pass_time(8 * 3600)
        self.assertEqual(host.system.calls, [])
        self.assertIsNone(host.perform("power_state", {})["data"]["seconds"])

    def test_the_pending_order_can_be_seen_and_is_forgotten_once_done(self):
        host = widgets()
        host.perform("power", {"what": "sleep", "minutes": 10, "confirm": True})
        self.assertEqual(host.perform("power_state", {})["data"], {"what": "sleep", "seconds": 600, "failed": None})
        pass_time(600)
        self.assertEqual(host.system.calls, [("power", ("sleep",))])
        self.assertIn("niente", host.perform("power_cancel", {})["data"]["message"])

    def test_a_failed_shutdown_is_reported(self):
        class Refuses(Recorder):
            def power(self, what):
                raise OSError("denied")

        host = widgets()
        host.system = Refuses()
        host.perform("power", {"what": "shutdown", "minutes": 0, "confirm": True})
        pass_time(10)
        self.assertEqual(host.perform("power_state", {})["data"]["failed"], "shutdown")


def ask(ws, name, args=None, req=1):
    ws.send_json({"type": "widget", "req": req, "name": name, "args": args or {}})
    return ws.receive_json()


class AccessTest(unittest.TestCase):
    def client(self, host):
        base.BACKEND_CACHE = base.NoOpBackend()  # never move the real cursor from a test
        return TestClient(create_app(Settings(token=TOKEN), widgets=host))

    def test_the_device_in_control_gets_an_answer(self):
        host = widgets()
        with self.client(host) as c, c.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.assertEqual(ask(ws, "battery", req=5),
                             {"type": "widget", "req": 5, "data": {"percent": 80, "charging": False, "minutes": 95}})
            self.assertEqual(ask(ws, "clients")["data"]["clients"],
                             [{"name": "Dispositivo", "active": True, "you": True}])

    def test_an_unpaired_device_gets_nothing(self):
        host = widgets()
        with self.client(host) as c, c.websocket_connect("/ws") as ws:
            ws.receive_json()
            ws.send_json({"type": "widget", "req": 1, "name": "clipboard_get"})
            ws.send_json({"type": "auth", "key": "no"})
            self.assertEqual(ws.receive_json()["type"], "auth")
        self.assertEqual(host.system.calls, [])

    def test_a_device_without_control_is_told(self):
        host = widgets()
        with self.client(host) as c, c.websocket_connect(f"/ws?token={TOKEN}") as first:
            first.receive_json()
            with c.websocket_connect(f"/ws?token={TOKEN}") as second:
                second.receive_json()
                self.assertIn("controllo", ask(second, "clipboard_get")["error"])
        self.assertEqual(host.system.calls, [])


class BrightnessTest(unittest.TestCase):
    def test_level_is_read_and_set_only_within_range(self):
        class Screen(Recorder):
            level = 30

            def brightness_level(self):
                return self.level

            def set_brightness(self, level):
                self.level = level

        host = widgets()
        host.system = Screen()
        self.assertEqual(host.perform("brightness_get", {})["data"], {"level": 30})
        self.assertEqual(host.perform("brightness_set", {"level": 70})["data"]["level"], 70)
        self.assertIn("error", host.perform("brightness_set", {"level": 101}))
        self.assertEqual(host.system.level, 70)

    def test_the_page_is_told_that_widgets_are_understood(self):
        base.BACKEND_CACHE = base.NoOpBackend()
        with TestClient(create_app(Settings(token=TOKEN), widgets=widgets())) as c, c.websocket_connect("/ws") as ws:
            self.assertTrue(ws.receive_json()["widgets"])


class CostTest(unittest.TestCase):
    """The Dashboard asks every few seconds: reading must not start programs needlessly."""

    def test_mac_volume_is_read_without_applescript(self):
        system = MacSystem(run=self.fail, level=lambda: 40)
        self.assertEqual(system.volume(), 40)

    def test_mac_volume_falls_back_to_applescript(self):
        def broken():
            raise OSError("this output has no main volume")

        system = MacSystem(run=lambda command, text=None: "55\n", level=broken)
        self.assertEqual(system.volume(), 55)

    def test_mac_looks_for_both_players_at_once(self):
        commands = []

        def run(command, text=None):
            commands.append(command[0])
            return "77 Music\n" if command[0] == "pgrep" else "Volare\nModugno\n"

        self.assertEqual(MacSystem(run=run).now_playing(), ("Volare", "Modugno"))
        self.assertEqual(commands, ["pgrep", "osascript"])

    def windows_system(self, answer):
        self.now, self.scripts = 0.0, []

        def run(command):
            self.scripts.append(command[-1])
            return answer()

        return WindowsSystem(api=Recorder(), run=run, clock=lambda: self.now)

    def test_windows_does_not_keep_asking_a_screen_that_cannot_be_read(self):
        def refuse():
            raise subprocess.CalledProcessError(1, "powershell")

        system = self.windows_system(refuse)
        for self.now in (0, 5, 300):
            self.assertIsNone(system.brightness_level())
        self.assertEqual(len(self.scripts), 1)
        self.now = 700  # a screen may have been plugged in meanwhile
        system.brightness_level()
        self.assertEqual(len(self.scripts), 2)

    def test_windows_keeps_a_brightness_reading_for_a_while_but_not_after_a_change(self):
        system = self.windows_system(lambda: "60\n")
        for self.now in (0, 5, 25):
            self.assertEqual(system.brightness_level(), 60)
        self.assertEqual(len(self.scripts), 1)
        system.set_brightness(30)
        system.brightness_level()
        self.assertEqual(len(self.scripts), 3)

    def test_windows_processor_use_waits_only_the_first_time(self):
        class Times:
            samples = [(0, 0), (50, 100), (125, 200)]

            def processor_times(self):
                return self.samples.pop(0)

        waits = []
        now = [0.0]
        system = WindowsSystem(api=Times(), clock=lambda: now[0], sleep=waits.append)
        self.assertEqual(system.cpu(), 50)
        now[0] = 3
        self.assertEqual(system.cpu(), 25)
        self.assertEqual(len(waits), 1)


class NetTest(unittest.TestCase):
    def net(self, answers):
        self.urls = []

        def fetch(url):
            self.urls.append(url)
            return next(v for k, v in answers.items() if url.startswith(k))
        return netwidgets.NetWidgets(fetch=fetch, clock=lambda: 0)

    PLACE = json.dumps({"results": [{"name": "Roma", "country": "Italia", "latitude": 41.9, "longitude": 12.5}]})

    def test_weather_is_read_in_words_and_the_city_cannot_change_the_address(self):
        net = self.net({netwidgets.GEOCODING: self.PLACE, netwidgets.FORECAST: json.dumps({"current": {
            "temperature_2m": 11, "apparent_temperature": 9, "relative_humidity_2m": 70,
            "wind_speed_10m": 6, "weather_code": 61}})})
        answer = net.weather({"city": "Roma&count=99#"})
        self.assertEqual((answer["place"], answer["sky"]), ("Roma, Italia", "pioggia leggera"))
        self.assertIn("name=Roma%26count%3D99%23&count=1", self.urls[0])

    def test_answers_are_kept_for_a_while(self):
        net = self.net({netwidgets.RATES: json.dumps({"date": "2026-12-07", "rates": {"USD": 1.1, "XXX": 3}})})
        self.assertEqual(net.rates({"base": "EUR"})["rates"], {"USD": 1.1, "EUR": 1})
        net.rates({"base": "EUR"})
        self.assertEqual(len(self.urls), 1)

    def test_only_listed_sources_and_currencies(self):
        net = self.net({})
        for call, args in ((net.news, {"source": "http://192.168.1.1/"}), (net.rates, {"base": "../x"}),
                           (net.weather, {"city": ""})):
            with self.assertRaises(ValueError):
                call(args)
        self.assertEqual(self.urls, [])

    def test_headlines_from_rss_and_atom(self):
        rss = b"<rss><channel><title>Feed</title><item><title> Uno\n due </title></item></channel></rss>"
        atom = b'<feed xmlns="http://www.w3.org/2005/Atom"><title>F</title><entry><title>Tre</title></entry></feed>'
        self.assertEqual((netwidgets.titles(rss), netwidgets.titles(atom)), (["Uno due"], ["Tre"]))


class ParsingTest(unittest.TestCase):
    def test_battery(self):
        self.assertEqual(parse_battery(" -InternalBattery-0 (id=1)\t85%; discharging; 4:12 remaining present: true"),
                         (85, False, 252))
        self.assertEqual(parse_battery("\t100%; charged; 0:00 remaining"), (100, True, None))
        self.assertEqual(parse_battery("Now drawing from 'AC Power'"), (None, False, None))

    def test_mac_memory_and_network(self):
        stat = ("Mach Virtual Memory Statistics: (page size of 100 bytes)\nPages active: 3.\n"
                "Pages wired down: 2.\nPages occupied by compressor: 1.\n")
        self.assertEqual(parse_memory(stat), 600)
        netstat = ("en0 1500 <Link#4> aa:bb 10 0 5000 20 0 700 0\n"
                   "en0 1500 192.168.1 192.168.1.2 10 - 5000 20 - 700 -\n"
                   "lo0 16384 <Link#1> 1 0 9 1 0 9 0")
        self.assertEqual(parse_netstat(netstat), (5000, 700))

    def test_windows_network_and_processes(self):
        self.assertEqual(windows_netstat("Statistiche\n\n   Ricevuti  Inviati\n\nByte   123456   789\n"), (123456, 789))
        listing = ('"chrome.exe","1","Console","1","100.000 K"\n"chrome.exe","2","Console","1","50.000 K"\n'
                   '"System","4","Services","0","10 K"\n')
        self.assertEqual(parse_tasklist(listing), [("chrome", None, 150000 * 1024), ("System", None, 10240)])

    def test_mac_reminder_text_is_never_part_of_the_script(self):
        commands = []
        MacSystem(run=lambda command, text=None: commands.append(command) or "").notify('" & do shell script "x')
        # "--" ends the options: a text starting with a dash must not become one.
        self.assertEqual(commands[0][-2:], ["--", '" & do shell script "x'])
        self.assertNotIn("do shell script", " ".join(commands[0][:-1]))

    def test_mac_keys_need_the_permission(self):
        system = MacSystem(allowed=lambda: False, shortcut=self.fail, media=self.fail)
        for call, arg in ((system.shortcut, "copy"), (system.slides, "next"),
                          (system.brightness, "up"), (system.type_text, "a")):
            with self.assertRaises(NoPermission):
                call(arg)


if __name__ == "__main__":
    unittest.main()
