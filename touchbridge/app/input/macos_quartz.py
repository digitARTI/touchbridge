from __future__ import annotations
import time
from typing import Optional

import Quartz

from .base import InputBackend


BUTTON_MAP = {
    "left": (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp, Quartz.kCGEventLeftMouseDragged, Quartz.kCGMouseButtonLeft),
    "right": (Quartz.kCGEventRightMouseDown, Quartz.kCGEventRightMouseUp, Quartz.kCGEventRightMouseDragged, Quartz.kCGMouseButtonRight),
    "middle": (Quartz.kCGEventOtherMouseDown, Quartz.kCGEventOtherMouseUp, Quartz.kCGEventOtherMouseDragged, Quartz.kCGMouseButtonCenter),
}

# The trackpad's phases (CGScrollPhase and CGMomentumScrollPhase).
SCROLL_PHASES = {"began": 1, "changed": 2, "ended": 4}
MOMENTUM_PHASES = {"momentum_begin": 1, "momentum": 2, "momentum_end": 3}


class MacOSBackend(InputBackend):
    def __init__(self):
        # Attempt a dummy event to trigger permission prompt if needed
        ev = Quartz.CGEventCreate(None)
        if ev is None:
            raise RuntimeError("Could not create CGEvent — check Accessibility permissions")
        self._held = None
        self._last_press = None  # (button, time, position)
        self._clicks = 1
        self._scrolled = [0.0, 0.0]  # parts of a pixel not sent yet, vertical then horizontal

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

    def mouse_down(self, button: str = "left", clicks: Optional[int] = None):
        down, _, _, btn = self._button_events(button)
        self._held = button
        pos = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
        counted = self._count_click(button, pos)  # always, so the guess keeps its history
        self._clicks = counted if clicks is None else clicks
        event = Quartz.CGEventCreateMouseEvent(None, down, pos, btn)
        Quartz.CGEventSetIntegerValueField(event, Quartz.kCGMouseEventClickState, self._clicks)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)

    def mouse_up(self, button: str = "left"):
        _, up, _, btn = self._button_events(button)
        self._held = None
        event = Quartz.CGEventCreateMouseEvent(None, up, Quartz.CGEventGetLocation(Quartz.CGEventCreate(None)), btn)
        Quartz.CGEventSetIntegerValueField(event, Quartz.kCGMouseEventClickState, self._clicks)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)

    def click(self, button: str = "left", clicks: Optional[int] = None):
        """clicks forces the click state (1 or 2); None guesses it from time and place."""
        self.mouse_down(button, clicks)
        self.mouse_up(button)

    def scroll(self, dx: float, dy: float):
        # dy positive = up, dx positive = right
        event = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitPixel, 2, int(-dy), int(dx))
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)

    def scroll_phase(self, dx: float, dy: float, phase: str):
        """A trackpad scroll: continuous, with the fingers' phase or the momentum's after they lift.
        Momentum steps are often under a pixel: the parts add up instead of being lost."""
        vertical = self._whole(0, -dy)
        horizontal = self._whole(1, dx)
        event = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitPixel, 2, vertical, horizontal)
        Quartz.CGEventSetIntegerValueField(event, Quartz.kCGScrollWheelEventIsContinuous, 1)
        if phase in SCROLL_PHASES:
            Quartz.CGEventSetIntegerValueField(event, Quartz.kCGScrollWheelEventScrollPhase, SCROLL_PHASES[phase])
        else:
            Quartz.CGEventSetIntegerValueField(event, Quartz.kCGScrollWheelEventMomentumPhase,
                                               MOMENTUM_PHASES[phase])
        if phase in ("ended", "momentum_end"):
            self._scrolled = [0.0, 0.0]  # the next gesture starts from nothing
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)

    def _whole(self, axis: int, amount: float) -> int:
        self._scrolled[axis] += amount
        whole = int(self._scrolled[axis])  # toward zero: the rest waits for the next step
        self._scrolled[axis] -= whole
        return whole
