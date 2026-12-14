"""The Windows host: the windows of other programs and the main screen, grabbed with GDI and
compressed with Pillow.

A window in front is copied from the screen, so its menus and dialogs are seen too; a covered
one is drawn by PrintWindow. Coordinates are pixels of the whole desktop, as the mouse uses them
(the server is DPI aware).
"""
import hashlib
import io
import os
import time
from typing import Dict, List, Optional

from PIL import Image

from .. import win32
from .base import SCREEN_ID, Frame, Snap, View, WindowHost, WindowInfo, crop_rect
from .watch import SNAP_W

CTRL = 0x11
KEYS = {"esc": 0x1B, "tab": 0x09, "enter": 0x0D, "backspace": 0x08,
        "left": 0x25, "right": 0x27, "up": 0x26, "down": 0x28}
MIN_W, MIN_H = 200, 150
JPEG_QUALITY, THUMB_QUALITY = 60, 50
POLL = 0.02
# Store apps all run in this program: their window title is the app's name.
FRAME_HOSTS = {"applicationframehost.exe"}


def to_window(handle: int, pid: int, title: str, frame, app: str) -> WindowInfo:
    left, top, right, bottom = frame
    return WindowInfo(id=int(handle), pid=int(pid), app=app, title=title or "",
                      x=float(left), y=float(top), w=float(right - left), h=float(bottom - top))


def app_name(path: Optional[str], describe) -> str:
    """What a person calls the program: its own description, else the file name without .exe."""
    if not path:
        return ""
    name = os.path.basename(path.replace("\\", "/"))
    try:
        described = describe(path)
    except (OSError, ValueError):
        described = None
    if described:
        return described
    return name[:-4] if name.lower().endswith(".exe") else name


def inside_box(info: WindowInfo, inside, width: int, height: int):
    """The inside of the window in its picture (left, top, right, bottom), or None when it is
    not a smaller part of it (a window that draws its own title bar)."""
    left = max(0, int(inside[0] - info.x))
    top = max(0, int(inside[1] - info.y))
    right = min(width, int(inside[2] - info.x))
    bottom = min(height, int(inside[3] - info.y))
    if right - left < 16 or bottom - top < 16 or (left, top, right, bottom) == (0, 0, width, height):
        return None
    return left, top, right, bottom


def shrink(img: "Image.Image", maxw: int) -> "Image.Image":
    width = max(1, min(img.width, int(maxw)))
    height = max(1, round(img.height * width / img.width))
    return img if (width, height) == img.size else img.resize((width, height), Image.BILINEAR)


def encode(img: "Image.Image", quality: int) -> bytes:
    out = io.BytesIO()
    img.save(out, "JPEG", quality=quality)
    return out.getvalue()


class WindowsWindowHost(WindowHost):
    def __init__(self, api=win32, *, clock=time.monotonic, sleep=time.sleep):
        self.api = api
        self._clock, self._sleep = clock, sleep
        self._names: Dict[int, tuple] = {}  # pid -> (program path, app name), never asked twice

    # -- listing --------------------------------------------------------------------------

    def supported(self) -> bool:
        return True

    def has_screen(self) -> bool:
        return True

    def permitted(self) -> bool:
        return True  # Windows asks no permission to see the screen

    def _app(self, pid: int, title: str) -> str:
        known = self._names.get(pid)
        if known is None:
            try:
                path = self.api.program_path(pid)
            except OSError:
                path = None
            known = (path, app_name(path, self.api.program_description))
            if len(self._names) > 512:
                self._names.clear()
            self._names[pid] = known
        path, name = known
        if path and os.path.basename(path.replace("\\", "/")).lower() in FRAME_HOSTS:
            return title
        return name

    def list(self) -> List[WindowInfo]:
        out = []
        ours = {os.getpid(), os.getppid()}  # Touchbridge and the console or launcher it runs in
        for handle, pid, title, frame in self.api.app_windows():
            if pid in ours:
                continue  # it would show itself
            w = to_window(handle, pid, title, frame, "")
            if w.w < MIN_W or w.h < MIN_H:
                continue
            w.app = self._app(pid, title) or title
            out.append(w)
        return out

    def info(self, id: int) -> Optional[WindowInfo]:
        if id == SCREEN_ID:
            w, h = self.api.screen_size()
            return WindowInfo(SCREEN_ID, 0, "Schermo", "", 0, 0, w, h)
        try:
            found = self.api.window(id)
        except OSError:
            return None
        if found is None:
            return None
        pid, title, frame = found
        w = to_window(id, pid, title, frame, "")
        if w.w <= 0 or w.h <= 0:
            return None
        w.app = self._app(pid, title) or title
        return w

    # -- capture --------------------------------------------------------------------------

    def _in_front(self, id: int) -> bool:
        try:
            return self.api.front_root() == id
        except OSError:
            return False

    def _printed(self, id: int) -> Optional["Image.Image"]:
        """The window alone, even when covered, cut to its visible frame."""
        try:
            w, h, data, (x, y, cw, ch) = self.api.print_window(id)
        except OSError:
            return None
        if w <= 0 or h <= 0:
            return None
        img = Image.frombuffer("RGB", (w, h), data, "raw", "BGRX", 0, 1)
        if (x, y, cw, ch) != (0, 0, w, h):
            img = img.crop((x, y, x + cw, y + ch))
        return img

    def _grabbed(self, info: WindowInfo) -> Optional["Image.Image"]:
        try:
            if info.id == SCREEN_ID:
                w, h, data = self.api.grab_screen()
            else:
                w, h, data = self.api.grab_rect(int(info.x), int(info.y), int(info.w), int(info.h))
        except OSError:
            return None
        if w <= 0 or h <= 0:
            return None
        return Image.frombuffer("RGB", (w, h), data, "raw", "BGRX", 0, 1)

    def _picture(self, id: int) -> Optional["Image.Image"]:
        if id == SCREEN_ID:
            return self._grabbed(self.info(SCREEN_ID))
        info = self.info(id)
        if info is None:
            return None
        if self._in_front(id):
            return self._grabbed(info)
        return self._printed(id)

    def capture(self, id: int, view: View, maxw: int) -> Optional[Frame]:
        img = self._picture(id)
        if img is None:
            return None
        if view.w < 1 or view.h < 1 or view.x or view.y:
            x, y, cw, ch = crop_rect(view, img.width, img.height)
            img = img.crop((x, y, x + cw, y + ch))
        img = shrink(img, maxw)
        digest = hashlib.blake2b(img.tobytes(), digest_size=16).digest()
        return Frame(jpeg=encode(img, JPEG_QUALITY), width=img.width, height=img.height, digest=digest)

    def _alone(self, id: int) -> Optional["Image.Image"]:
        """The window without what may lie above it: the same picture whether in front or not."""
        if id == SCREEN_ID or self.info(id) is None:
            return None
        return self._printed(id)

    def _inside(self, id: int, img: "Image.Image") -> "Image.Image":
        """Only the inside of the window: its title bar and menus change colour when it loses
        the front, which must not count as a change."""
        info = self.info(id)
        try:
            inside = self.api.client_rect(id)
        except OSError:
            inside = None
        if info is None or inside is None:
            return img
        box = inside_box(info, inside, img.width, img.height)
        return img.crop(box) if box else img

    def snapshot(self, id: int) -> Optional[Snap]:
        img = self._alone(id)
        if img is None:
            return None
        img = self._inside(id, img)
        h = max(1, round(img.height * SNAP_W / img.width))
        grey = img.convert("L").resize((SNAP_W, h), Image.BILINEAR)
        return grey.tobytes(), SNAP_W, h

    def thumbnail(self, id: int, maxw: int) -> Optional[Frame]:
        img = self._alone(id)
        if img is None:
            return None
        img = shrink(img, maxw)
        return Frame(jpeg=encode(img, THUMB_QUALITY), width=img.width, height=img.height, digest=b"")

    # -- bringing to front ----------------------------------------------------------------

    def bring_to_front(self, id: int, timeout: float = 0.4) -> bool:
        if id == SCREEN_ID:
            return True  # the screen has no "front" rule
        if self.info(id) is None:
            return False
        if self._in_front(id):
            return True
        try:
            self.api.raise_window(id)
        except OSError:
            return False
        deadline = self._clock() + timeout
        while True:
            if self._in_front(id):
                return True
            if self._clock() >= deadline:
                return False
            self._sleep(POLL)

    # -- text and keys --------------------------------------------------------------------

    def type_text(self, text: str) -> None:
        self.api.type_text(text)

    def press_key(self, k: str, cmd: bool) -> None:
        if cmd and k in ("a", "c", "v", "z"):
            self.api.press(CTRL, ord(k.upper()))  # Ctrl takes the place of the Mac's command key
        elif k in KEYS:
            self.api.press(KEYS[k])
