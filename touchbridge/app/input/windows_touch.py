"""Real touch contacts on Windows: the left button of a mouse backend becomes a finger.

Everything else (right button, clicks, scrolling, relative moves) stays with the mouse.
If Windows refuses a contact, that touch is carried on by the mouse instead."""
from __future__ import annotations

import sys
import threading
from typing import Optional

from .. import win32

IDLE, TOUCH, MOUSE, DEAD = "idle", "touch", "mouse", "dead"  # DEAD: Windows dropped the contact


class TouchPointer:
    def __init__(self, mouse, api=win32, refresh: float = 0.1):
        self.mouse = mouse
        self.api = api
        self.refresh = refresh
        self._lock = threading.Lock()
        self._state = IDLE
        self._point = (0, 0)
        self._stop: Optional[threading.Event] = None

    # -- the mouse backend's interface --

    def move_absolute(self, x: float, y: float):
        with self._lock:
            self._point = (int(round(x)), int(round(y)))
            if self._state == TOUCH:
                if not self._inject(win32.TOUCH_UPDATE):
                    self._drop_contact()
            elif self._state == MOUSE:
                self.mouse.move_absolute(x, y)

    def mouse_down(self, button: str = "left"):
        if button != "left":
            self.mouse.mouse_down(button)
            return
        with self._lock:
            self._lift()
            if self._inject(win32.TOUCH_DOWN):
                self._state = TOUCH
                self._stop = threading.Event()
                threading.Thread(target=self._keep_alive, args=(self._stop,), daemon=True).start()
            else:
                self._to_mouse_down()

    def mouse_up(self, button: str = "left"):
        if button != "left":
            self.mouse.mouse_up(button)
            return
        with self._lock:
            self._lift()

    def release(self):
        with self._lock:
            self._lift()

    def click(self, button: str = "left", clicks: Optional[int] = None):
        self.mouse.click(button, clicks)

    def scroll(self, dx: float, dy: float):
        self.mouse.scroll(dx, dy)

    def move_relative(self, dx: float, dy: float):
        self.mouse.move_relative(dx, dy)

    # -- internals, all called with the lock held --

    def _inject(self, flags: int) -> bool:
        return self.api.inject_touch(flags, self._point[0], self._point[1])

    def _to_mouse_down(self):
        """Carry on with the mouse button held at the last point."""
        self._end_contact()
        self.mouse.move_absolute(*self._point)
        self.mouse.mouse_down("left")
        self._state = MOUSE

    def _drop_contact(self):
        """A refused update: try to lift the contact once, then ignore the rest of this touch.
        The mouse never takes over mid-gesture, it could click or select where nobody meant to."""
        self._end_contact()
        self._inject(win32.TOUCH_UP)
        self._state = DEAD

    def _end_contact(self):
        if self._stop is not None:
            self._stop.set()
            self._stop = None
        self._state = IDLE

    def _lift(self):
        state = self._state
        if state == TOUCH:
            self._end_contact()
            self._inject(win32.TOUCH_UP)  # if refused there is nothing left to do
        elif state == DEAD:
            self._state = IDLE
        elif state == MOUSE:
            self._state = IDLE
            self.mouse.mouse_up("left")

    def _keep_alive(self, stop: threading.Event):
        while not stop.wait(self.refresh):
            with self._lock:
                if stop.is_set() or self._state != TOUCH:
                    return
                if not self._inject(win32.TOUCH_UPDATE):
                    self._drop_contact()
                    return


def make_touch_pointer(mouse, api=win32) -> Optional[TouchPointer]:
    if sys.platform != "win32" or not api.init_touch():
        return None
    return TouchPointer(mouse, api)
