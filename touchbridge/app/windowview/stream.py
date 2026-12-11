"""Streams one window as JPEG frames: one in flight, the next only after the ack."""
import asyncio
import struct
import time
from typing import Callable, Optional

from .base import View

GONE = "La finestra non è più disponibile"


def pack_frame(n: int, width: int, height: int, s: int, jpeg: bytes) -> bytes:
    return struct.pack(">IHHH", n, width, height, s & 0xFFFF) + jpeg


def pack_thumb(win_id: int, width: int, height: int, jpeg: bytes) -> bytes:
    return struct.pack(">IHHHI", 0, width, height, 0, win_id) + jpeg


class WindowStream:
    def __init__(self, host, send_bytes, send_json, *, max_fps=15.0, ack_timeout=3.0,
                 idle_poll=0.05, max_idle=0.25, clock=time.monotonic,
                 on_gone: Optional[Callable[[], None]] = None,
                 log: Optional[Callable[[str], None]] = None):
        """on_gone is called when the stream stops by itself (window gone, capture
        failed, socket gone), never on close(): the caller releases the input then."""
        self._host, self._send_bytes, self._send_json = host, send_bytes, send_json
        self._interval = 1.0 / max_fps
        self._ack_timeout, self._idle_poll, self._clock = ack_timeout, idle_poll, clock
        self._max_idle = max(max_idle, idle_poll)
        self._idle = idle_poll  # grows while the window stays still
        self._on_gone, self._log = on_gone, log
        self._wake = asyncio.Event()
        self._task: Optional[asyncio.Task] = None
        self._gen = 0
        self._n = 0  # frame counter: never reset, so a stale ack can't match a new frame
        self.win_id: Optional[int] = None
        self._maxw = 1024
        self._view, self._s = View(), 0
        self._reset_flow()

    def _reset_flow(self):
        self._inflight: Optional[int] = None
        self._sent_at = 0.0
        self._last_digest = None  # (digest, view, s, maxw) of the last frame sent
        self._last_capture = float("-inf")

    async def open(self, win_id: int, maxw: int):
        """Opening while already open switches window and restarts the flow
        (in-flight, last digest, view); the frame counter keeps counting."""
        self._gen += 1
        self.win_id, self._maxw = win_id, maxw
        self._view, self._s = View(), 0
        self._reset_flow()
        self._idle = self._idle_poll
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._run())
        self._wake.set()

    def set_view(self, view: View, s: int):
        self._view, self._s = view, s
        self._last_digest = None  # a new view must be sent even if pixels match
        self.poke()

    def set_size(self, maxw: int):
        self._maxw = maxw
        self._last_digest = None
        self.poke()

    def poke(self):
        """Something may change soon (input, new view): look again at the base pace."""
        self._idle = self._idle_poll
        self._wake.set()

    def ack(self, n: int):
        if self._inflight is not None and n == self._inflight:
            self._inflight = None
            self._wake.set()

    async def close(self, reason: Optional[str] = None):
        self._gen += 1
        was_open = self.win_id is not None
        self.win_id = None
        task, self._task = self._task, None
        if task is not None and task is not asyncio.current_task():
            # On Python 3.11 asyncio.wait_for can swallow a cancel that lands just as
            # the awaited event is set (gh-86296): ask again until the task really ends.
            while not task.done():
                task.cancel()
                await asyncio.wait({task}, timeout=0.1)
        if reason is not None and was_open:
            try:
                await self._send_json({"type": "win_closed", "text": reason})
            except Exception:
                pass

    async def _sleep(self, timeout: float):
        try:
            await asyncio.wait_for(self._wake.wait(), max(timeout, 0.001))
        except asyncio.TimeoutError:
            pass
        self._wake.clear()

    async def _run(self):
        try:
            while True:
                if self.win_id is None:
                    await self._sleep(1.0)
                    continue
                now = self._clock()
                if self._inflight is not None:
                    left = self._ack_timeout - (now - self._sent_at)
                    if left > 0:
                        await self._sleep(left)
                        continue
                    self._inflight = None  # no ack in time: start again
                    self._last_digest = None
                wait = self._last_capture + self._interval - now
                if wait > 0:
                    await asyncio.sleep(wait)
                    continue
                # snapshot together: the header must describe what is captured
                gen, win_id = self._gen, self.win_id
                view, s, maxw = self._view, self._s, self._maxw
                self._last_capture = self._clock()
                try:
                    frame = await asyncio.to_thread(self._host.capture, win_id, view, maxw)
                except Exception as exc:
                    if gen != self._gen:
                        continue
                    if self._log is not None:
                        self._log(f"[window] capture failed: {type(exc).__name__}")
                    frame = None  # Quartz or AX failed: for the device the window is gone
                if gen != self._gen:
                    continue  # window switched or closed while capturing
                if frame is None:
                    await self._gone(tell=True)
                    continue
                key = (frame.digest, view, s, maxw)
                if key == self._last_digest:
                    idle, self._idle = self._idle, min(self._idle * 2, self._max_idle)
                    await self._sleep(idle)  # a poke meanwhile brings back the base pace
                    continue
                self._idle = self._idle_poll
                # record the flow state before sending: an ack can arrive
                # before the send returns, and open() may reset it meanwhile
                self._n += 1
                n = self._n
                self._last_digest = key
                self._inflight = n
                self._sent_at = self._clock()
                await self._send_bytes(pack_frame(n, frame.width, frame.height, s, frame.jpeg))
        except asyncio.CancelledError:
            raise
        except Exception:
            # socket gone: stop quietly
            await self._gone(tell=False)

    async def _gone(self, tell: bool):
        """The stream stopped by itself: tell the device if asked, and the owner always."""
        self.win_id = None
        if self._on_gone is not None:
            try:
                self._on_gone()  # before any await: a window opened meanwhile is not touched
            except Exception:
                pass
        if tell:
            try:
                await self._send_json({"type": "win_closed", "text": GONE})
            except Exception:
                pass  # socket gone as well
