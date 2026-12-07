"""The Mac side of the widgets. Importing is safe anywhere: macOS is only touched when called."""
from __future__ import annotations
import ctypes
import os
import re
import shutil
import subprocess
import time

from .actions import _allowed, _media, _shortcut
from .hostwidgets import NoPermission

# Mac key codes
KEYS = {"copy": (8, "command"), "cut": (7, "command"), "paste": (9, "command"), "undo": (6, "command"),
        "save": (1, "command"), "select_all": (0, "command")}
SLIDE_KEYS = {"previous": 123, "next": 124, "black": 11, "end": 53}
RETURN, TAB = 36, 48
BRIGHTNESS = {"up": 2, "down": 3}  # NX_KEYTYPE_BRIGHTNESS_*


def _run(command: list, text: str = None) -> str:
    # The server may be started without a locale: pbcopy would then mangle accents.
    return subprocess.run(command, input=text, capture_output=True, encoding="utf-8", errors="replace",
                          timeout=8, check=True, env={**os.environ, "LC_CTYPE": "UTF-8"}).stdout


def parse_battery(output: str):
    percent = re.search(r"(\d+)%;\s*([^;]+);", output)
    if not percent:
        return None, False, None
    left = re.search(r"(\d+):(\d\d) remaining", output)
    minutes = int(left.group(1)) * 60 + int(left.group(2)) if left else 0
    charging = percent.group(2).strip() != "discharging"
    return int(percent.group(1)), charging, None if charging or not minutes else minutes


def parse_memory(vm_stat: str) -> int:
    """Bytes in use: what Activity Monitor calls app, wired and compressed memory."""
    page = int(re.search(r"page size of (\d+)", vm_stat).group(1))
    pages = {name: int(value) for name, value in re.findall(r"^(.+?):\s+(\d+)\.", vm_stat, re.MULTILINE)}
    return page * (pages["Pages active"] + pages["Pages wired down"] + pages["Pages occupied by compressor"])


def parse_netstat(output: str):
    received = sent = 0
    for line in output.splitlines():
        parts = line.split()
        if len(parts) > 8 and parts[0].startswith("en") and parts[2].startswith("<Link"):
            received += int(parts[-5])
            sent += int(parts[-2])
    return received, sent


# ---- sound outputs (Core Audio) ----

def _code(text: str) -> int:
    return int.from_bytes(text.encode(), "big")


class _Address(ctypes.Structure):
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("element", ctypes.c_uint32)]


def _core_audio():
    return ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")


def _property(audio, obj: int, selector: str, scope: str = "glob") -> bytes:
    address = _Address(_code(selector), _code(scope), 0)
    size = ctypes.c_uint32(0)
    if audio.AudioObjectGetPropertyDataSize(obj, ctypes.byref(address), 0, None, ctypes.byref(size)):
        raise OSError("Core Audio refused")
    data = (ctypes.c_ubyte * size.value)()
    if audio.AudioObjectGetPropertyData(obj, ctypes.byref(address), 0, None, ctypes.byref(size), data):
        raise OSError("Core Audio refused")
    return bytes(data[:size.value])


def _device_name(audio, device: int) -> str:
    foundation = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    foundation.CFStringGetCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
    foundation.CFRelease.argtypes = [ctypes.c_void_p]
    string = ctypes.c_void_p(int.from_bytes(_property(audio, device, "lnam"), "little"))
    text = ctypes.create_string_buffer(256)
    foundation.CFStringGetCString(string, text, 256, 0x08000100)  # UTF-8
    foundation.CFRelease(string)
    return text.value.decode("utf-8", "replace")


def _output_volume() -> int:
    """0-100, straight from Core Audio: the Dashboard asks too often for AppleScript."""
    ctypes.CDLL("/System/Library/Frameworks/AudioToolbox.framework/AudioToolbox")  # knows "vmvc"
    audio = _core_audio()
    device = int.from_bytes(_property(audio, 1, "dOut"), "little")
    return round(ctypes.c_float.from_buffer_copy(_property(audio, device, "vmvc", "outp")).value * 100)


# ---- screen brightness (a private framework: there is no public way) ----

def _screen():
    """(framework, id of the built-in display) or None."""
    import Quartz

    try:
        services = ctypes.CDLL("/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices")
        services.DisplayServicesGetBrightness.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_float)]
        services.DisplayServicesSetBrightness.argtypes = [ctypes.c_uint32, ctypes.c_float]
    except (OSError, AttributeError):
        return None
    for display in Quartz.CGGetOnlineDisplayList(8, None, None)[1]:
        if Quartz.CGDisplayIsBuiltin(display):
            return services, display
    return None


class MacSystem:
    def __init__(self, run=_run, allowed=_allowed, shortcut=_shortcut, media=_media, level=_output_volume):
        self.run, self.allowed, self.press, self.media = run, allowed, shortcut, media
        self.level = level
        self.caffeinate = None

    def _permitted(self):
        if not self.allowed():
            raise NoPermission()

    def _script(self, *lines: str, args: tuple = ()) -> str:
        command = ["osascript"]
        for line in lines:
            command += ["-e", line]
        return self.run(command + list(args)).strip()

    def battery(self):
        return parse_battery(self.run(["pmset", "-g", "batt"]))

    def cpu(self) -> int:
        used = sum(float(x.replace(",", ".")) for x in self.run(["ps", "-A", "-o", "%cpu="]).split())
        return min(100, round(used / (os.cpu_count() or 1)))

    def memory(self):
        return parse_memory(self.run(["vm_stat"])), int(self.run(["sysctl", "-n", "hw.memsize"]))

    def disks(self):
        usage = shutil.disk_usage("/")
        return [("Disco del Mac", usage.free, usage.total)]

    def net_counters(self):
        return parse_netstat(self.run(["netstat", "-ib"]))

    def wifi(self):
        # Recent macOS hides the name from programs without the location permission.
        found = re.search(r"^\s*SSID : (.+)$", self.run(["ipconfig", "getsummary", "en0"]), re.MULTILINE)
        return None if not found or "redacted" in found.group(1) else found.group(1).strip()

    def uptime(self) -> float:
        booted = re.search(r"sec = (\d+)", self.run(["sysctl", "-n", "kern.boottime"]))
        return time.time() - int(booted.group(1))

    def processes(self):
        found = []
        for line in self.run(["ps", "-Aceo", "pcpu=,rss=,comm=", "-r"]).splitlines()[:5]:
            cpu, memory, name = line.split(None, 2)
            found.append((name.strip(), float(cpu.replace(",", ".")), int(memory) * 1024))
        return found

    def volume(self):
        try:
            return self.level()
        except (OSError, ValueError):  # some outputs have no main volume: ask the long way
            pass
        level = self._script("output volume of (get volume settings)")
        return int(level) if level.isdigit() else None  # "missing value" on some devices

    def set_volume(self, level: int):
        self._script(f"set volume output volume {int(level)}")

    def brightness(self, direction: str):
        self._permitted()
        self.media(BRIGHTNESS[direction])

    def brightness_level(self):
        screen = _screen()
        value = ctypes.c_float()
        if not screen or screen[0].DisplayServicesGetBrightness(screen[1], ctypes.byref(value)):
            return None
        return round(value.value * 100)

    def set_brightness(self, level: int):
        screen = _screen()
        if not screen or screen[0].DisplayServicesSetBrightness(screen[1], level / 100):
            raise ValueError("Questo schermo non si può regolare")

    def power(self, what: str):
        if what == "sleep":
            self.run(["pmset", "sleepnow"])
        else:
            self._script(f'tell application "System Events" to {"restart" if what == "restart" else "shut down"}')

    def awake(self, seconds: int):
        if self.caffeinate:
            self.caffeinate.terminate()
            self.caffeinate = None
        if seconds:
            # -w: never outlive the server
            self.caffeinate = subprocess.Popen(["caffeinate", "-di", "-t", str(seconds), "-w", str(os.getpid())])

    def clipboard(self) -> str:
        return self.run(["pbpaste"])

    def set_clipboard(self, text: str):
        self.run(["pbcopy"], text)

    def type_text(self, text: str):
        self._permitted()
        import Quartz

        for piece in re.split("([\n\t])", text):
            if piece in ("\n", "\t"):
                self.press(RETURN if piece == "\n" else TAB)
                continue
            for start in range(0, len(piece), 10):  # long strings are cut off by macOS
                chunk = piece[start:start + 10]
                for down in (True, False):
                    event = Quartz.CGEventCreateKeyboardEvent(None, 0, down)
                    Quartz.CGEventSetFlags(event, 0)
                    Quartz.CGEventKeyboardSetUnicodeString(event, len(chunk.encode("utf-16-le")) // 2, chunk)
                    Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
                time.sleep(0.01)

    def open(self, target: str):
        self.run(["open", target])

    def shortcut(self, name: str):
        self._permitted()
        self.press(*KEYS[name])

    def slides(self, name: str):
        self._permitted()
        self.press(SLIDE_KEYS[name])

    def now_playing(self):
        try:
            running = self.run(["pgrep", "-lx", "Spotify|Music"])  # asking a closed app would open it
        except subprocess.CalledProcessError:
            return None, None
        for app in ("Spotify", "Music"):
            if app not in running.split():
                continue
            reply = self._script(
                f'tell application "{app}"',
                'if player state is playing then return (name of current track) & linefeed & (artist of current track)',
                "end tell")
            if reply:
                title, _, artist = reply.partition("\n")
                return title, artist
        return None, None

    def outputs(self):
        audio = _core_audio()
        current = int.from_bytes(_property(audio, 1, "dOut"), "little")
        data = _property(audio, 1, "dev#")
        found = []
        for start in range(0, len(data), 4):
            device = int.from_bytes(data[start:start + 4], "little")
            if _property(audio, device, "stm#", "outp"):  # it has something to play on
                found.append((device, _device_name(audio, device), device == current))
        return found

    def set_output(self, device: int):
        audio = _core_audio()
        address = _Address(_code("dOut"), _code("glob"), 0)
        value = ctypes.c_uint32(device)
        if audio.AudioObjectSetPropertyData(1, ctypes.byref(address), 0, None, 4, ctypes.byref(value)):
            raise OSError("Core Audio refused")

    def notify(self, text: str):
        # The text travels as an argument, after "--": it can never be read as a script or an option.
        self._script("on run argv", 'display notification (item 1 of argv) with title "Touchbridge"', "end run",
                     args=("--", text))
        self.run(["afplay", "/System/Library/Sounds/Glass.aiff"])
