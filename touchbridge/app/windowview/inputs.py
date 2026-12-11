"""Sends touches, scrolls, text and keys to the chosen window, one event at a time."""
import asyncio
import time
from typing import Optional, Tuple

from .base import WindowInfo

NOT_FRONT = "La finestra non viene in primo piano"
SCROLL_GAP = 0.3  # a scroll this long after the previous one starts a new sequence
FRONT_KINDS = {"tap", "down", "rclick", "text", "key"}


def to_screen(info: WindowInfo, x: float, y: float) -> Tuple[float, float]:
    return info.x + x * info.w, info.y + y * info.h


class WindowInput:
    def __init__(self, host, backend, send_json, *, clock=time.monotonic):
        self._host, self._backend, self._send_json, self._clock = host, backend, send_json, clock
        self._queue: asyncio.Queue = asyncio.Queue()
        self._closed = False
        self._running = False
        self._held = False  # left button pressed by a down with no up yet
        self._drop_drag = False  # the last down was discarded: ignore its drag and up
        self._last_scroll = float("-inf")
        self._last_tap: Optional[Tuple[int, float, float]] = None  # (window, screen x, y)

    def submit(self, win_id: int, msg) -> None:
        """Never blocks: the receive loop calls this."""
        if not self._closed:
            self._queue.put_nowait((win_id, msg))

    async def run(self) -> None:
        self._running = True
        try:
            while True:
                item = await self._queue.get()
                try:
                    if item is None:
                        return
                    await self._handle(*item)
                except asyncio.CancelledError:
                    raise
                except Exception:
                    pass  # one bad event must not stop the queue
                finally:
                    self._queue.task_done()
        finally:
            self._running = False

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        await asyncio.sleep(0)  # let a worker that was just started begin
        while True:  # pending events are discarded, never run after a disconnect
            try:
                self._queue.get_nowait()
            except asyncio.QueueEmpty:
                break
            self._queue.task_done()
        if self._running:
            self._queue.put_nowait(None)  # the event in flight finishes, then the worker stops
            await self._queue.join()
        if self._held:
            self._held = False
            await asyncio.to_thread(self._backend.mouse_up, "left")

    async def _handle(self, win_id: int, msg) -> None:
        kind = msg.kind
        if kind in ("drag", "up") and self._drop_drag:
            if kind == "up":
                self._drop_drag = False
            return
        if kind == "up" and not self._held:
            return
        info = await asyncio.to_thread(self._host.info, win_id)
        if info is None:
            if kind == "down":
                self._drop_drag = True
            if kind == "up":
                self._held = False  # the button must still be released
                await asyncio.to_thread(self._backend.mouse_up, "left")
            return
        front = kind in FRONT_KINDS
        if kind == "scroll":
            now = self._clock()
            front = now - self._last_scroll > SCROLL_GAP
            if not front:
                self._last_scroll = now
        if front and not await asyncio.to_thread(self._host.bring_to_front, win_id, 0.4):
            if kind == "down":
                self._drop_drag = True
            await self._send_json({"type": "win_error", "text": NOT_FRONT})
            return
        if kind == "down":
            self._drop_drag = False
        if kind == "scroll":
            self._last_scroll = self._clock()
        await asyncio.to_thread(self._apply, kind, info, msg)

    def _apply(self, kind: str, info: WindowInfo, msg) -> None:
        b = self._backend
        last_tap, self._last_tap = self._last_tap, None
        if kind == "tap":
            # The device decides what a double tap is. The second click goes where the
            # first went and says it is the second, or macOS would not see a double click.
            clicks = 2 if msg.clicks == 2 and last_tap and last_tap[0] == info.id else 1
            x, y = last_tap[1:] if clicks == 2 else to_screen(info, msg.x, msg.y)
            b.move_absolute(x, y)
            b.click("left", clicks)
            self._last_tap = (info.id, x, y)
            return
        if kind in ("down", "drag", "up", "rclick", "scroll"):
            b.move_absolute(*to_screen(info, msg.x, msg.y))
        if kind == "rclick":
            b.click("right", 1)
        elif kind == "down":
            self._held = True
            b.mouse_down("left")
        elif kind == "up":
            self._held = False
            b.mouse_up("left")
        elif kind == "scroll":
            b.scroll(msg.nx * info.w, -msg.ny * info.h)
        elif kind == "text":
            self._host.type_text(msg.text)
        elif kind == "key":
            self._host.press_key(msg.k, msg.cmd)
