"""The keys page on a Windows PC. Same fixed list of names as MacActions."""
from __future__ import annotations
import time

from . import win32

APPS = {"app_browser": "msedge", "app_files": "explorer", "app_notes": "notepad"}
LABELS = {"app_browser": "Edge", "app_files": "Esplora file", "app_notes": "Blocco note"}
KEYS = {"previous": 0xB1, "play_pause": 0xB3, "next": 0xB0,
        "volume_up": 0xAF, "volume_down": 0xAE, "mute": 0xAD}
STEPS = {"window_previous": -1, "window_next": 1, "desktop_previous": -1, "desktop_next": 1}
WIN, CONTROL, PRINT_SCREEN, LEFT, RIGHT = 0x5B, 0x11, 0x2C, 0x25, 0x27


class WindowsActions:
    apps = LABELS

    def __init__(self, api=win32, sleep=time.sleep):
        self.api, self.sleep = api, sleep

    def _step_window(self, step: int):
        found, focused = self.api.windows()
        if len(found) < 2:
            return {"error": "C'è una sola finestra su questa scrivania"}
        start = focused if focused is not None else (-1 if step > 0 else 0)
        if not self.api.raise_window(found[(start + step) % len(found)]):
            return {"error": "Windows non ha permesso di cambiare finestra"}

    def _step_desktop(self, step: int):
        position = self.api.desktops()
        if position is None:
            moves = step
        else:
            current, count = position
            if count < 2:
                return {"error": "C'è una sola scrivania"}
            moves = (current + step) % count - current  # past the end this walks all the way back
        for number in range(abs(moves)):
            if number:
                self.sleep(0.35)  # let the previous slide animation finish
            self.api.press(WIN, CONTROL, RIGHT if moves > 0 else LEFT)

    def perform(self, name: str) -> dict:
        """Run one action and return the audio state; KeyError for unknown names."""
        try:
            if name in KEYS:
                self.api.press(KEYS[name])
                self.sleep(0.15)  # the key is handled asynchronously
            elif name == "lock":
                self.api.lock()
            elif name == "screenshot":
                self.api.press(WIN, PRINT_SCREEN)  # saved in Pictures\Screenshots
            elif name in APPS:
                self.api.start(APPS[name])
            elif name in STEPS:
                problem = (self._step_window if name.startswith("window") else self._step_desktop)(STEPS[name])
                if problem:
                    return problem
            elif name == "mic":
                try:
                    self.api.toggle_mic()
                except OSError:
                    return {"error": "Questo microfono non si può silenziare"}
            elif name != "refresh":
                raise KeyError(name)
            muted, mic_muted, volume = self.api.audio_state()
        except OSError:
            return {"error": "Azione non riuscita"}
        return {"muted": muted, "mic_muted": bool(mic_muted), "volume": volume}
