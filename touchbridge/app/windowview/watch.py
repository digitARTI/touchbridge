"""Which tabs changed while you looked elsewhere: small grey snapshots compared by a pure rule."""
import asyncio
from typing import Callable, Dict, List, Optional, Tuple

from .base import Snap

SNAP_W = 160          # width of a grey snapshot, in pixels
PIXEL_DELTA = 24      # a pixel counts as changed only above this many grey levels
PIXELS_CHANGED = 8    # ...and the window only when at least this many pixels did
WATCH_PERIOD = 2.0    # seconds between two looks at the watched windows


def changed(ref: Snap, now: Snap) -> bool:
    """True when the size differs, or when at least PIXELS_CHANGED pixels moved by more than
    PIXEL_DELTA (a blinking cursor moves fewer pixels, by less)."""
    a, aw, ah = ref
    b, bw, bh = now
    if aw != bw or ah != bh or len(a) != len(b):
        return True
    n = 0
    for x, y in zip(a, b):
        if x - y > PIXEL_DELTA or y - x > PIXEL_DELTA:
            n += 1
            if n >= PIXELS_CHANGED:
                return True
    return False


class _SocketGone(Exception):
    pass


class _Tab:
    __slots__ = ("ref", "sent", "gone", "changed", "needs_ref", "epoch", "rushed")

    def __init__(self):
        self.ref: Optional[Snap] = None
        self.sent: Optional[Tuple[str, str]] = None  # last (app, label) sent
        self.gone = False
        self.changed = False
        self.needs_ref = True
        self.epoch = 0  # bumped whenever a new reference is asked for
        self.rushed = -1  # the epoch whose reference was already tried out of turn


class TabWatcher:
    """Looks at the device's hidden tabs in turn and sends win_mark notices.

    One round: re-read host.list() (gone / back / title for every tab), then at most one
    snapshot: a reference for a tab that needs one, else a comparison for the next hidden
    tab in turn. Ids not in host.list() are only checked for presence, never snapshotted."""

    def __init__(self, host, send_json, *, period: float = WATCH_PERIOD, sleep=asyncio.sleep,
                 log: Optional[Callable[[str], None]] = None):
        self._host, self._send_json = host, send_json
        self._period, self._sleep_fn, self._log = period, sleep, log
        self._ids: List[int] = []
        self._tabs: Dict[int, _Tab] = {}
        self._active: Optional[int] = None
        self._last: Optional[int] = None  # last tab compared, for the turn
        self._wake = asyncio.Event()
        self._task: Optional[asyncio.Task] = None
        self._closed = False

    def set_tabs(self, ids: List[int], active: Optional[int]) -> None:
        tabs = {}
        for i in ids:
            tabs[i] = self._tabs.get(i) or _Tab()
        old = self._active
        if old is not None and old != active and old in tabs:
            t = tabs[old]
            t.changed = False
            t.needs_ref = True
            t.epoch += 1
        self._ids, self._tabs, self._active = list(tabs), tabs, active
        self._wake.set()

    async def run(self) -> None:
        if self._closed:
            return
        self._task = asyncio.current_task()
        try:
            while not self._closed:
                if self._ids:
                    await self._round()
                await self._pause(self._period / max(1, len(self._candidates())))
        except _SocketGone:
            pass  # stop quietly

    async def close(self) -> None:
        self._closed = True
        task, self._task = self._task, None
        if task is not None and task is not asyncio.current_task():
            # As in WindowStream.close: on 3.11 a cancel can be swallowed (gh-86296), ask again.
            while not task.done():
                task.cancel()
                await asyncio.wait({task}, timeout=0.1)

    async def _pause(self, delay: float) -> None:
        """Sleep for delay, or less if set_tabs wakes us. No wait_for: see close()."""
        sleeper = asyncio.ensure_future(self._sleep_fn(delay))
        waker = asyncio.ensure_future(self._wake.wait())
        try:
            await asyncio.wait({sleeper, waker}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            sleeper.cancel()
            waker.cancel()
        self._wake.clear()

    async def _send(self, msg: dict) -> None:
        try:
            await self._send_json(msg)
        except Exception as exc:
            self._fail(exc)
            raise _SocketGone() from exc

    def _candidates(self) -> List[int]:
        """Hidden tabs that are being looked at: not active, present, not marked."""
        return [i for i in self._ids
                if i != self._active and not self._tabs[i].gone and not self._tabs[i].changed]

    def _fail(self, exc: Exception) -> None:
        if self._log is not None:
            self._log(f"[window] watch failed: {type(exc).__name__}")

    async def _round(self) -> None:
        try:
            infos = await asyncio.to_thread(self._host.list)
        except Exception as exc:
            self._fail(exc)
            return
        listed = {w.id: w for w in infos}
        for i in list(self._ids):
            t = self._tabs.get(i)
            if t is None:
                continue  # dropped by set_tabs while sending
            w = listed.get(i)
            if w is None:
                if not t.gone:
                    t.gone = True
                    await self._send({"type": "win_mark", "id": i, "state": "gone"})
                continue
            if t.gone:
                t.gone = False  # a changed mark stays: only the reference is taken again
                t.needs_ref = True
                t.epoch += 1
                await self._send({"type": "win_mark", "id": i, "state": "back"})
            key = (w.app, w.label())
            if key != t.sent:
                t.sent = key
                await self._send({"type": "win_mark", "id": i, "state": "title",
                                       "app": key[0], "title": key[1]})
        await self._look(set(listed))

    async def _look(self, listed) -> None:
        """One snapshot: a reference for a tab that has not had its one try out of turn yet
        (the tab just left, so what appears next lights its dot), else the next hidden tab in
        turn, a reference if it needs one, else a comparison. A reference that fails falls back
        into the turn, so it cannot starve the others. Only ids in this round's list: one added
        meanwhile waits for the next."""
        hidden = [i for i in self._candidates() if i in listed
                  and (self._tabs[i].needs_ref or self._tabs[i].ref is not None)]
        if not hidden:
            return
        rush = next((j for j in hidden
                     if self._tabs[j].needs_ref and self._tabs[j].rushed != self._tabs[j].epoch),
                    None)
        if rush is not None:
            i = rush
            self._tabs[i].rushed = self._tabs[i].epoch  # the turn itself is left as it was
        else:
            i = hidden[0]
            if self._last in self._ids:  # the next one after the last looked at, in tab order
                last = self._ids.index(self._last)
                i = next((j for j in hidden if self._ids.index(j) > last), hidden[0])
            self._last = i
        t = self._tabs[i]
        epoch = t.epoch
        try:
            now = await asyncio.to_thread(self._host.snapshot, i)
        except Exception as exc:
            self._fail(exc)
            return
        if now is None:
            return  # gone: the next round's list says so
        # the tab may have been removed, made active or asked for a new reference meanwhile
        if self._tabs.get(i) is not t or i == self._active or t.gone or t.epoch != epoch:
            return
        if t.needs_ref:
            t.ref, t.needs_ref = now, False
            return
        if t.ref is not None and not t.changed and changed(t.ref, now):
            t.changed = True
            await self._send({"type": "win_mark", "id": i, "state": "changed"})
