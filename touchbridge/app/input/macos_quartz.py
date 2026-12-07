from __future__ import annotations
import time

import Quartz

from .base import InputBackend


BUTTON_MAP = {
    "left": (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp, Quartz.kCGEventLeftMouseDragged, Quartz.kCGMouseButtonLeft),
    "right": (Quartz.kCGEventRightMouseDown, Quartz.kCGEventRightMouseUp, Quartz.kCGEventRightMouseDragged, Quartz.kCGMouseButtonRight),
    "middle": (Quartz.kCGEventOtherMouseDown, Quartz.kCGEventOtherMouseUp, Quartz.kCGEventOtherMouseDragged, Quartz.kCGMouseButtonCenter),
}


class MacOSBackend(InputBackend):
    def __init__(self):
        # Attempt a dummy event to trigger permission prompt if needed
        ev = Quartz.CGEventCreate(None)
        if ev is None:
            raise RuntimeError("Could not create CGEvent — check Accessibility permissions")
        self._held = None
        self._last_press = None  # (button, time, position)
        self._clicks = 1

    def _current_pos(self):
        loc = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
        return loc.x, loc.y

    def move_relative(self, dx: float, dy: float):
        x, y = self._current_pos()
        self.move_absolute(x + dx, y + dy)

    def move_absolute(self, x: float, y: float):
        if self._held:
            # Warping alone does not drag anything: apps need "dragged" events.
            _, _, dragged, btn = self._button_events(self._held)
            event = Quartz.CGEventCreateMouseEvent(None, dragged, (x, y), btn)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
            return
        Quartz.CGWarpMouseCursorPosition((x, y))
        Quartz.CGAssociateMouseAndMouseCursorPosition(True)

    def _button_events(self, button: str):
        return BUTTON_MAP.get(button, BUTTON_MAP["left"])

    def _count_click(self, button: str, pos) -> int:
        # macOS only sees a double click if the event says it is the second one.
        now = time.monotonic()
        previous, self._last_press = self._last_press, (button, now, (pos.x, pos.y))
        if previous is None:
            return 1
        last_button, last_time, (x, y) = previous
        quick = button == last_button and now - last_time <= 0.5
        near = abs(pos.x - x) <= 10 and abs(pos.y - y) <= 10
        return self._clicks + 1 if quick and near else 1

    def mouse_down(self, button: str = "left"):
        down, _, _, btn = self._button_events(button)
        self._held = button
        pos = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
        self._clicks = self._count_click(button, pos)
        event = Quartz.CGEventCreateMouseEvent(None, down, pos, btn)
        Quartz.CGEventSetIntegerValueField(event, Quartz.kCGMouseEventClickState, self._clicks)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)

    def mouse_up(self, button: str = "left"):
        _, up, _, btn = self._button_events(button)
        self._held = None
        event = Quartz.CGEventCreateMouseEvent(None, up, Quartz.CGEventGetLocation(Quartz.CGEventCreate(None)), btn)
        Quartz.CGEventSetIntegerValueField(event, Quartz.kCGMouseEventClickState, self._clicks)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)

    def click(self, button: str = "left"):
        self.mouse_down(button)
        self.mouse_up(button)

    def scroll(self, dx: float, dy: float):
        # dy positive = up, dx positive = right
        event = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitPixel, 2, int(-dy), int(dx))
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
