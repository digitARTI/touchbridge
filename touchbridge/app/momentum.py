"""The scroll that keeps going after two fingers lift from the iPad, slowing down like the Mac's."""
import asyncio
import math
import time

START_SPEED = 50.0  # px/s: a slower lift starts nothing
STOP_SPEED = 20.0  # px/s: below this it ends
MAX_SPEED = 6000.0  # px/s on each axis
MAX_TIME = 3.0  # seconds
TICK = 0.016  # seconds
DECAY = 0.998  # the speed is multiplied by this every millisecond
SCROLL_GAP = 0.5  # seconds without a scroll that end the fingers' scroll


def _cap(v: float) -> float:
    v = float(v)
    return max(-MAX_SPEED, min(MAX_SPEED, v)) if math.isfinite(v) else 0.0


class Momentum:
    """One per session. scroll(dx, dy, phase) is called on the event loop, with phase
    momentum_begin, momentum, then momentum_end (0, 0) when it ends or is stopped."""

    def __init__(self, scroll, clock=time.monotonic, sleep=asyncio.sleep, on_error=None):
        """on_error(exc) hears of a scroll the computer refused that no caller would see."""
        self._scroll, self._clock, self._sleep = scroll, clock, sleep
        self._on_error = on_error or (lambda exc: None)
        self._task = None
        self._moved = False  # a momentum_begin went out and its end not yet

    @property
    def running(self) -> bool:
        return self._task is not None

    def start(self, vx: float, vy: float) -> bool:
        """Starts from vx, vy (px/s); False if they are too slow to start."""
        try:
            self.stop()
        except Exception as exc:  # the old one's end was refused: the new one starts all the same
            self._on_error(exc)
        vx, vy = _cap(vx), _cap(vy)
        if math.hypot(vx, vy) <= START_SPEED:
            return False
        self._task = asyncio.get_running_loop().create_task(self._run(vx, vy))
        return True

    def stop(self) -> None:
        """Ends it now: no scroll follows the momentum_end."""
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            self._end()

    def _end(self) -> None:
        if self._moved:
            self._moved = False
            self._scroll(0, 0, "momentum_end")

    async def _run(self, vx: float, vy: float) -> None:
        began = last = self._clock()
        try:
            while True:
                await self._sleep(min(TICK, MAX_TIME - (last - began)))
                now = self._clock()
                dt = min(now - last, MAX_TIME - (last - began))  # a late wake-up does not overshoot
                last = now
                self._scroll(vx * dt, vy * dt, "momentum" if self._moved else "momentum_begin")
                self._moved = True
                vx, vy = (v * DECAY ** (dt * 1000) for v in (vx, vy))
                if math.hypot(vx, vy) < STOP_SPEED or now - began >= MAX_TIME - 1e-6:
                    break
            self._task = None
            self._end()
        except Exception as exc:  # the computer refused the event: it stops, closed if it can be
            self._task = None
            self._on_error(exc)
            try:
                self._end()
            except Exception as again:
                self._on_error(again)
