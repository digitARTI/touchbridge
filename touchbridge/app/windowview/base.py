"""What the window stream needs from the platform, and nothing more."""
from dataclasses import dataclass
from typing import List, Optional, Tuple

SCREEN_ID = 0  # the main screen, shown as a window with this id


@dataclass
class WindowInfo:
    id: int
    pid: int
    app: str
    title: str
    x: float
    y: float
    w: float
    h: float

    def label(self) -> str:
        return (self.title or self.app)[:120]


@dataclass
class Frame:
    jpeg: bytes
    width: int
    height: int
    digest: bytes  # hash of the pixels before compression, to skip identical frames


Snap = Tuple[bytes, int, int]  # grey pixels row by row (one byte each), width, height


@dataclass
class View:
    x: float = 0
    y: float = 0
    w: float = 1
    h: float = 1


def crop_rect(view: View, pw: int, ph: int) -> Tuple[int, int, int, int]:
    return (int(view.x * pw), int(view.y * ph), max(1, int(view.w * pw)), max(1, int(view.h * ph)))


class WindowHost:
    def supported(self) -> bool:
        return False

    def permitted(self) -> bool:
        return False

    def request_permission(self) -> None:
        pass

    def has_screen(self) -> bool:
        """True when `info(SCREEN_ID)` and `capture(SCREEN_ID, ...)` show the main screen."""
        return False

    def list(self) -> List[WindowInfo]:
        return []

    def info(self, id: int) -> Optional[WindowInfo]:
        return None

    def capture(self, id: int, view: View, maxw: int) -> Optional[Frame]:
        """None when the window is gone."""
        return None

    def snapshot(self, id: int) -> Optional[Snap]:
        """A small grey picture of the window, to tell whether it changed. None when gone."""
        return None

    def thumbnail(self, id: int, maxw: int) -> Optional[Frame]:
        """A small JPEG of the window (digest may be empty). None when gone."""
        return None

    def bring_to_front(self, id: int, timeout: float = 0.4) -> bool:
        return False

    def type_text(self, text: str) -> None:
        pass

    def press_key(self, k: str, cmd: bool) -> None:
        pass


class UnsupportedHost(WindowHost):
    """Every platform but the Mac and Windows: says it is not supported, does nothing."""

    def supported(self) -> bool:
        return False
