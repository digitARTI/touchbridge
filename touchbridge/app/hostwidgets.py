"""What the Dashboard widgets may ask of the computer.

Like the keys page, the client only sends names from a fixed list. Its arguments are
checked here: text and numbers, never a command or a path.
"""
from __future__ import annotations
import json
import socket
import sys
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from .discovery import get_local_ip
from .netwidgets import NetWidgets

NEEDS_PERMISSION = "Serve il permesso Accessibilità sul Mac"
SHORTCUTS = ("copy", "cut", "paste", "undo", "save", "select_all")
SLIDES = ("previous", "next", "black", "end")
POWER = {"sleep": "Sospendo", "restart": "Riavvio", "shutdown": "Spengo"}
NAMES = frozenset((
    "battery", "cpu", "memory", "disks", "net_speed", "network", "uptime", "processes", "internet",
    "reminder_list", "reminder_add", "reminder_cancel", "volume_get", "volume_set", "brightness",
    "brightness_get", "brightness_set",
    "power", "power_cancel", "power_state", "awake", "awake_state", "clipboard_get", "clipboard_set", "type_text",
    "open_url", "favorites", "open_favorite", "shortcut", "slides", "now_playing", "outputs",
    "output_set", "weather", "forecast", "sun", "air", "news", "rates",
))
FROM_THE_NETWORK = ("weather", "forecast", "sun", "air", "news", "rates")


class NoPermission(Exception):
    pass


def _text(args: dict, key: str, longest: int, what: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Scrivi {what}")
    if len(value) > longest:
        raise ValueError("Testo troppo lungo")
    return value


def _number(args: dict, key: str, low: int, high: int) -> int:
    value = args.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ValueError(f"Scrivi un numero da {low} a {high}")
    return int(round(value))


def web_address(text: str) -> str:
    """Only web pages: no files, no other programs."""
    address = text.strip()
    if "://" not in address:
        address = "https://" + address
    parts = urlsplit(address)
    if (parts.scheme not in ("http", "https") or "." not in (parts.hostname or "")
            or any(c.isspace() or ord(c) < 32 for c in address)):
        raise ValueError("Questo non è l'indirizzo di un sito")
    return address


class Later:
    """Run something at a time of day.

    A timer stands still while the computer sleeps, so it only wakes us to look at the clock.
    With `latest`, an order found that many seconds overdue is dropped instead of run.
    """

    def __init__(self, seconds, run, wall, timer, latest=None):
        self.run, self.wall, self.make, self.latest = run, wall, timer, latest
        self.due = wall() + seconds
        self.cancelled = False
        self._wait()

    def left(self) -> float:
        return self.due - self.wall()

    def _wait(self):
        self.timer = self.make(max(0.1, min(5.0, self.left())), self._look)
        self.timer.daemon = True
        self.timer.start()

    def _look(self):
        if self.cancelled:
            return
        left = self.left()
        if left > 0.5:
            self._wait()
        else:
            self.run(self.latest is not None and -left > self.latest)

    def cancel(self):
        self.cancelled = True
        self.timer.cancel()


def get_system():
    if sys.platform == "win32":
        from .host_windows import WindowsSystem

        return WindowsSystem()
    from .host_mac import MacSystem

    return MacSystem()


class HostWidgets:
    def __init__(self, system=None, net=None, home: Path = None, clock=time.monotonic, timer=threading.Timer,
                 wall=time.time):
        self.system = system or get_system()
        self.net = net or NetWidgets()
        self.home = home or Path.home()
        self.clock, self.timer, self.wall = clock, timer, wall
        self.lock = threading.Lock()
        self.reminders: dict = {}  # id -> (text, Later)
        self.planned = None  # (what, Later) for a sleep or shutdown
        self.power_failed = None  # the last order the computer refused
        self.awake_until = 0.0

    def perform(self, name: str, args) -> dict:
        """Return {"data": ...} or {"error": text}; never raises."""
        if name not in NAMES:
            return {"error": "Richiesta sconosciuta"}
        args = args if isinstance(args, dict) else {}
        try:
            if name in FROM_THE_NETWORK:
                return {"data": getattr(self.net, name)(args)}
            return {"data": getattr(self, "do_" + name)(args)}
        except NoPermission:
            return {"error": NEEDS_PERMISSION}
        except ValueError as problem:
            return {"error": str(problem)}
        except Exception as problem:  # a broken widget must not drop the connection
            print(f"[widget] {name}: {type(problem).__name__}: {problem}")
            return {"error": "Internet non risponde" if name in FROM_THE_NETWORK else "Non riuscito"}

    # ---- state of the computer ----

    def do_battery(self, args):
        percent, charging, minutes = self.system.battery()
        return {"percent": percent, "charging": charging, "minutes": minutes}

    def do_cpu(self, args):
        return {"percent": self.system.cpu()}

    def do_memory(self, args):
        used, total = self.system.memory()
        return {"used": used, "total": total}

    def do_disks(self, args):
        return {"disks": [{"name": n, "free": f, "total": t} for n, f, t in self.system.disks()]}

    def do_net_speed(self, args):
        received, sent = self.system.net_counters()
        return {"received": received, "sent": sent, "at": self.clock()}

    def do_network(self, args):
        return {"wifi": self.system.wifi(), "ip": get_local_ip()}

    def do_uptime(self, args):
        return {"seconds": int(self.system.uptime())}

    def do_processes(self, args):
        return {"processes": [{"name": n, "cpu": c, "memory": m} for n, c, m in self.system.processes()]}

    def do_internet(self, args):
        start = self.clock()
        try:
            socket.create_connection(("1.1.1.1", 443), timeout=3).close()
        except OSError:
            return {"ms": None}
        return {"ms": round((self.clock() - start) * 1000)}

    # ---- reminders ----

    def do_reminder_list(self, args):
        with self.lock:
            waiting = sorted(self.reminders.items(), key=lambda item: item[1][1].due)
        return {"reminders": [{"id": i, "text": text, "seconds": max(0, int(later.left()))}
                              for i, (text, later) in waiting]}

    def do_reminder_add(self, args):
        text = _text(args, "text", 200, "cosa ricordare").strip()
        minutes = _number(args, "minutes", 1, 1440)
        key = uuid.uuid4().hex[:8]

        def ring(overdue):  # a late reminder is still worth hearing
            with self.lock:
                self.reminders.pop(key, None)
            self.system.notify(text)

        with self.lock:
            if len(self.reminders) >= 20:
                raise ValueError("Ci sono già 20 promemoria")
            self.reminders[key] = (text, Later(minutes * 60, ring, self.wall, self.timer))
        return {**self.do_reminder_list({}), "message": f"Promemoria tra {minutes} minuti"}

    def do_reminder_cancel(self, args):
        with self.lock:
            found = self.reminders.pop(str(args.get("id")), None)
        if found:
            found[1].cancel()
        return {**self.do_reminder_list({}), "message": "Promemoria annullato"}

    # ---- commands ----

    def do_volume_get(self, args):
        return {"volume": self.system.volume()}

    def do_volume_set(self, args):
        level = _number(args, "level", 0, 100)
        self.system.set_volume(level)
        return {"volume": self.system.volume(), "message": f"Volume {level}%"}

    def do_brightness(self, args):
        if args.get("direction") not in ("up", "down"):
            raise ValueError("Richiesta sconosciuta")
        self.system.brightness(args["direction"])
        return {}

    def do_brightness_get(self, args):
        return {"level": self.system.brightness_level()}  # None where it cannot be read

    def do_brightness_set(self, args):
        level = _number(args, "level", 0, 100)
        self.system.set_brightness(level)
        return {"level": self.system.brightness_level(), "message": f"Luminosità {level}%"}

    def do_power(self, args):
        what = args.get("what")
        if what not in POWER or args.get("confirm") is not True:
            raise ValueError("Serve la conferma")
        delay = max(10, _number(args, "minutes", 0, 1440) * 60)  # always time to change one's mind

        def carry_out(overdue):
            with self.lock:
                self.planned = None
            if overdue:
                return  # it slept through the order: switching off now would be a surprise
            try:
                self.system.power(what)
            except Exception as problem:
                self.power_failed = what
                print(f"[widget] power {what}: {type(problem).__name__}: {problem}")

        with self.lock:
            if self.planned:
                self.planned[1].cancel()
            self.power_failed = None
            self.planned = (what, Later(delay, carry_out, self.wall, self.timer, latest=60))
        when = f"{delay} secondi" if delay < 60 else f"{delay // 60} minuti"
        return {"message": f"{POWER[what]} tra {when}"}

    def do_power_cancel(self, args):
        with self.lock:
            planned, self.planned = self.planned, None
        if planned:
            planned[1].cancel()
        return {"message": "Annullato" if planned else "Non c'era niente da annullare"}

    def do_power_state(self, args):
        with self.lock:
            what, later = self.planned or (None, None)
        return {"what": what, "seconds": max(0, round(later.left())) if later else None,
                "failed": self.power_failed}

    def do_awake(self, args):
        minutes = _number(args, "minutes", 0, 720)
        self.system.awake(minutes * 60)
        self.awake_until = self.wall() + minutes * 60 if minutes else 0.0
        return self.do_awake_state({})

    def do_awake_state(self, args):
        return {"seconds": max(0, int(self.awake_until - self.wall()))}

    def do_clipboard_get(self, args):
        text = self.system.clipboard()[:20000]
        return {"text": text, "message": "Letto" if text else "Gli appunti sono vuoti"}

    def do_clipboard_set(self, args):
        self.system.set_clipboard(_text(args, "text", 20000, "il testo"))
        return {"message": "Copiato sul computer"}

    def do_type_text(self, args):
        value = args.get("text")
        if value != "\n":
            value = _text(args, "text", 2000, "il testo")
        value = value.replace("\r", "")
        self.system.type_text("".join(c for c in value if c in "\n\t" or ord(c) >= 32))
        return {"message": "Scritto"}

    def do_open_url(self, args):
        self.system.open(web_address(_text(args, "url", 2000, "l'indirizzo")))
        return {"message": "Aperto"}

    def _favorites(self) -> dict:
        """Chosen on the computer only, in ~/.touchbridge/favorites.json: {"name": "path or address"}."""
        try:
            saved = json.loads((self.home / ".touchbridge" / "favorites.json").read_text(encoding="utf-8"))
            return {str(name): str(target) for name, target in saved.items()}
        except (OSError, ValueError, AttributeError):
            folders = {"Download": "Downloads", "Documenti": "Documents", "Immagini": "Pictures",
                       "Scrivania": "Desktop"}
            return {name: str(self.home / folder) for name, folder in folders.items()
                    if (self.home / folder).is_dir()}

    def do_favorites(self, args):
        return {"names": list(self._favorites())}

    def do_open_favorite(self, args):
        target = self._favorites().get(str(args.get("name")))
        if target is None:
            raise ValueError("Preferito sconosciuto")
        self.system.open(target)
        return {"message": "Aperto"}

    def do_shortcut(self, args):
        if args.get("name") not in SHORTCUTS:
            raise ValueError("Richiesta sconosciuta")
        self.system.shortcut(args["name"])
        return {}

    def do_slides(self, args):
        if args.get("name") not in SLIDES:
            raise ValueError("Richiesta sconosciuta")
        self.system.slides(args["name"])
        return {}

    def do_now_playing(self, args):
        title, artist = self.system.now_playing()
        return {"title": title, "artist": artist}

    def do_outputs(self, args):
        found = self.system.outputs()  # None where the computer has its own chooser
        if found is None:
            return {"outputs": None}
        return {"outputs": [{"id": i, "name": n, "current": c} for i, n, c in found]}

    def do_output_set(self, args):
        found = self.system.outputs()
        if found is None:
            self.system.set_output(None)
            return {"outputs": None, "message": "Scegli sul computer"}
        wanted = args.get("id")
        if wanted not in [i for i, _, _ in found]:
            raise ValueError("Uscita sconosciuta")
        self.system.set_output(wanted)
        return {**self.do_outputs({}), "message": "Uscita cambiata"}
