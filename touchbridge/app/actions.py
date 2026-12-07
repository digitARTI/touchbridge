"""The fixed list of things the keys page can do on the Mac.

The client only ever sends one of these names: it can never pass a command or a path.
"""
from __future__ import annotations
import subprocess
import sys
import time

from . import desktop

# Key names -> application names. Edit here to change the app keys.
APPS = {"app_browser": "Safari", "app_files": "Finder", "app_notes": "Notes"}
LABELS = {"app_browser": "Safari", "app_files": "Finder", "app_notes": "Note"}  # shown on the keys

MEDIA = {"play_pause": 16, "next": 17, "previous": 18}  # NX_KEYTYPE_*
# name -> (media key, AppleScript fallback). The real keys make macOS show its on-screen indicator.
AUDIO = {
    "volume_up": (0, "set volume output volume ((output volume of (get volume settings)) + 6)"),
    "volume_down": (1, "set volume output volume ((output volume of (get volume settings)) - 6)"),
    "mute": (7, "set volume output muted not (output muted of (get volume settings))"),
}
STEPS = {"window_previous": -1, "window_next": 1, "desktop_previous": -1, "desktop_next": 1}
NEEDS_PERMISSION = "Serve il permesso Accessibilità sul Mac"


def _run(command: list) -> str:
    return subprocess.run(command, capture_output=True, text=True, timeout=5, check=True).stdout.strip()


def _media(key: int):
    import Quartz
    from AppKit import NSEvent

    for state in (0xA, 0xB):  # down, up
        event = NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
            14, (0, 0), state << 8, 0, 0, None, 8, (key << 16) | (state << 8), -1)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event.CGEvent())


def _shortcut(keycode: int, *modifiers: str):
    import Quartz

    masks = {"command": Quartz.kCGEventFlagMaskCommand, "control": Quartz.kCGEventFlagMaskControl,
             "shift": Quartz.kCGEventFlagMaskShift,
             # Mission Control only reacts to arrows carrying the flags a real keyboard sends.
             "fn": Quartz.kCGEventFlagMaskSecondaryFn, "numpad": Quartz.kCGEventFlagMaskNumericPad}
    flags = 0
    for name in modifiers:
        flags |= masks[name]
    for down in (True, False):
        event = Quartz.CGEventCreateKeyboardEvent(None, keycode, down)
        Quartz.CGEventSetFlags(event, flags)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


def _allowed() -> bool:
    import Quartz

    return bool(Quartz.CGPreflightPostEventAccess())


class MacActions:
    apps = LABELS

    def __init__(self, run=_run, media=_media, shortcut=_shortcut, allowed=_allowed,
                 windows=desktop.windows, raise_window=desktop.raise_window,
                 desktops=desktop.desktops, sleep=time.sleep):
        self.run, self.media, self.shortcut, self.allowed = run, media, shortcut, allowed
        self.windows, self.raise_window, self.desktops, self.sleep = windows, raise_window, desktops, sleep
        self.mic_level = 75  # restored when the microphone is switched back on

    def _script(self, script: str) -> str:
        return self.run(["osascript", "-e", script])

    def _levels(self):
        reply = self._script('set s to get volume settings\n'
                             'return (output muted of s as text) & "," & (input volume of s as text)'
                             ' & "," & (output volume of s as text)')
        muted, mic, volume = reply.split(",")
        number = lambda text: int(text) if text.isdigit() else None  # "missing value" on some devices
        return muted == "true", number(mic), number(volume)

    def _step_window(self, step: int):
        found, focused = self.windows()
        if len(found) < 2:
            return {"error": "C'è una sola finestra su questa scrivania"}
        start = focused if focused is not None else (-1 if step > 0 else 0)
        self.raise_window(found[(start + step) % len(found)])

    def _step_desktop(self, step: int):
        current, count = self.desktops()
        if count < 2:
            return {"error": "C'è una sola scrivania"}
        moves = (current + step) % count - current  # past the end this walks all the way back
        for number in range(abs(moves)):
            if number:
                self.sleep(0.35)  # let the previous slide animation finish
            self.shortcut(124 if moves > 0 else 123, "control", "fn", "numpad")

    def perform(self, name: str) -> dict:
        """Run one action and return the audio state; KeyError for unknown names."""
        if name in MEDIA or name in STEPS or name in ("lock", "screenshot"):
            # Without the permission macOS drops these events without saying so.
            if not self.allowed():
                return {"error": NEEDS_PERMISSION}
        try:
            if name in MEDIA:
                self.media(MEDIA[name])
            elif name == "lock":
                self.shortcut(12, "control", "command")  # Ctrl-Cmd-Q
            elif name == "screenshot":
                self.shortcut(20, "command", "shift")  # Cmd-Shift-3
            elif name in APPS:
                self.run(["open", "-a", APPS[name]])
            elif name in AUDIO:
                key, script = AUDIO[name]
                if self.allowed():
                    self.media(key)
                    self.sleep(0.15)  # the key is handled asynchronously
                else:
                    self._script(script)
            elif name in STEPS:
                problem = (self._step_window if name.startswith("window") else self._step_desktop)(STEPS[name])
                if problem:
                    return problem
            elif name == "mic":
                level = self._levels()[1]
                if level is None:
                    return {"error": "Questo microfono non si può silenziare"}
                if level > 0:
                    self.mic_level = level
                self._script(f"set volume input volume {0 if level > 0 else self.mic_level}")
            elif name != "refresh":
                raise KeyError(name)
            muted, mic, volume = self._levels()
        except (subprocess.SubprocessError, OSError, ValueError, ImportError, IndexError):
            return {"error": "Azione non riuscita"}
        return {"muted": muted, "mic_muted": mic == 0, "volume": volume}


def get_actions():
    """The keys for the computer we are running on."""
    if sys.platform == "win32":
        from .windows_actions import WindowsActions

        return WindowsActions()
    return MacActions()
