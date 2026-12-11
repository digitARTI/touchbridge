"""Mouse control on Windows. Double clicks need no help: Windows recognises them itself."""
from __future__ import annotations

from typing import Optional

from .. import win32
from .base import InputBackend

BUTTONS = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040)}
WHEEL_PER_PIXEL = 1.2  # a wheel notch is 120 units and scrolls about 100 pixels


class WindowsBackend(InputBackend):
    def __init__(self, api=win32):
        self.api = api
        self._moved = [0.0, 0.0]  # fractions of a pixel not yet applied
        self._scrolled = [0.0, 0.0]
        api.dpi_aware()

    def _send(self, flags: int, x: int = 0, y: int = 0, data: int = 0):
        try:
            self.api.mouse(flags, x, y, data)
        except OSError:
            pass  # locked PC or an administrator prompt in front: this input is lost

    @staticmethod
    def _whole(rest: list, axis: int, amount: float) -> int:
        rest[axis] += amount
        whole = int(round(rest[axis], 6))
        rest[axis] -= whole
        return whole

    def move_relative(self, dx: float, dy: float):
        x, y = self.api.cursor()
        dx, dy = self._whole(self._moved, 0, dx), self._whole(self._moved, 1, dy)
        if dx or dy:
            self.move_absolute(x + dx, y + dy)

    def move_absolute(self, x: float, y: float):
        left, top, width, height = self.api.virtual_screen()
        column = min(max(int(round(x)) - left, 0), width - 1)
        row = min(max(int(round(y)) - top, 0), height - 1)
        # SendInput wants 0..65535 across all screens; rounding up lands on the exact pixel.
        # Unlike SetCursorPos it also produces the events a drag needs.
        self._send(win32.MOVE | win32.ABSOLUTE | win32.VIRTUALDESK,
                       -(-column * 65536 // width), -(-row * 65536 // height))

    def mouse_down(self, button: str = "left"):
        self._send(BUTTONS.get(button, BUTTONS["left"])[0])

    def mouse_up(self, button: str = "left"):
        self._send(BUTTONS.get(button, BUTTONS["left"])[1])

    def click(self, button: str = "left", clicks: Optional[int] = None):
        # Windows counts double clicks itself (same place, in time): clicks needs no help here.
        self.mouse_down(button)
        self.mouse_up(button)

    def scroll(self, dx: float, dy: float):
        vertical = self._whole(self._scrolled, 0, -dy * WHEEL_PER_PIXEL)
        horizontal = self._whole(self._scrolled, 1, -dx * WHEEL_PER_PIXEL)
        if vertical:
            self._send(win32.WHEEL, data=vertical)
        if horizontal:
            self._send(win32.HWHEEL, data=horizontal)
