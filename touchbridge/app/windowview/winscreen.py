"""The Windows host: only the main screen, grabbed with GDI and compressed with Pillow."""
import hashlib
import io
from typing import List, Optional

from PIL import Image

from .. import win32
from .base import SCREEN_ID, Frame, View, WindowHost, WindowInfo, crop_rect

CTRL = 0x11
KEYS = {"esc": 0x1B, "tab": 0x09, "enter": 0x0D, "backspace": 0x08,
        "left": 0x25, "right": 0x27, "up": 0x26, "down": 0x28}


class WindowsScreenHost(WindowHost):
    def __init__(self, api=win32):
        self.api = api

    def supported(self) -> bool:
        return False  # the window list stays Mac only

    def has_screen(self) -> bool:
        return True

    def permitted(self) -> bool:
        return True

    def list(self) -> List[WindowInfo]:
        return []

    def info(self, id: int) -> Optional[WindowInfo]:
        if id != SCREEN_ID:
            return None
        w, h = self.api.screen_size()
        return WindowInfo(SCREEN_ID, 0, "Schermo", "", 0, 0, w, h)

    def capture(self, id: int, view: View, maxw: int) -> Optional[Frame]:
        if id != SCREEN_ID:
            return None
        try:
            w, h, data = self.api.grab_screen()
        except OSError:
            return None
        if w <= 0 or h <= 0:
            return None
        img = Image.frombuffer("RGB", (w, h), data, "raw", "BGRX", 0, 1)
        if view.w < 1 or view.h < 1 or view.x or view.y:
            x, y, cw, ch = crop_rect(view, w, h)
            img = img.crop((x, y, x + cw, y + ch))
        width = max(1, min(img.width, maxw))
        height = max(1, round(img.height * width / img.width))
        if (width, height) != img.size:
            img = img.resize((width, height), Image.BILINEAR)
        digest = hashlib.blake2b(img.tobytes(), digest_size=16).digest()
        out = io.BytesIO()
        img.save(out, "JPEG", quality=60)
        return Frame(jpeg=out.getvalue(), width=width, height=height, digest=digest)

    def bring_to_front(self, id: int, timeout: float = 0.4) -> bool:
        return id == SCREEN_ID

    def type_text(self, text: str) -> None:
        self.api.type_text(text)

    def press_key(self, k: str, cmd: bool) -> None:
        if cmd and k in ("a", "c", "v", "z"):
            self.api.press(CTRL, ord(k.upper()))  # Ctrl takes the place of the Mac's command key
        elif k in KEYS:
            self.api.press(KEYS[k])
