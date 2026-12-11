from __future__ import annotations
import hmac
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from asyncio import Lock

from fastapi import WebSocket


@dataclass
class RTTStats:
    last: float = 0.0
    avg: float = 0.0
    p95: float = 0.0
    history: List[float] = field(default_factory=list)

    def add(self, value: float):
        self.last = value
        self.history.append(value)
        if len(self.history) > 100:
            self.history = self.history[-100:]
        self.avg = sum(self.history) / len(self.history)
        self.p95 = sorted(self.history)[int(0.95 * len(self.history)) - 1]


@dataclass
class ClientSession:
    id: str
    websocket: WebSocket
    ip: str
    ua: Optional[str] = None
    screen_w: Optional[int] = None
    screen_h: Optional[int] = None
    dpr: Optional[float] = None
    paired: bool = False
    active: bool = False
    device_id: Optional[str] = None  # stays the same when a page reconnects
    key_id: Optional[str] = None  # remembered device, if any
    held: set = field(default_factory=set)  # mouse buttons currently pressed
    screen_on: bool = False  # in the Touchscreen with the computer's screen and real touches
    stream: Optional[Any] = None  # WindowStream of the open Finestre window, if any
    win_input: Optional[Any] = None  # WindowInput for that window
    win_task: Optional[Any] = None  # asyncio task running win_input
    watcher: Optional[Any] = None  # TabWatcher of the device's tabs, if any
    watch_task: Optional[Any] = None  # asyncio task running the watcher
    thumbs_task: Optional[Any] = None  # asyncio task sending the thumbnails of a list
    scroll_timer: Optional[Any] = None  # ends the fingers' scroll after a pause; None: not scrolling
    momentum: Optional[Any] = None  # the scroll that goes on after a flick, made on the first one
    connected_at: float = field(default_factory=time.time)
    last_seen: float = field(default_factory=time.time)
    rtt: RTTStats = field(default_factory=RTTStats)

    def mark_seen(self):
        self.last_seen = time.time()


class SessionManager:
    def __init__(self, pairing_token: str, require_token: bool = True):
        self.pairing_token = pairing_token
        self.require_token = require_token
        self.sessions: Dict[str, ClientSession] = {}
        self.active_id: Optional[str] = None
        self.failures: Dict[str, List[float]] = {}  # wrong codes per address
        self._lock = Lock()

    def check_code(self, ip: str, code: str) -> bool:
        """Compare a pairing code: 10 wrong ones per address per minute, 100 in all."""
        now = time.time()
        self.failures = {address: recent for address, times in self.failures.items()
                         if (recent := [t for t in times if now - t < 60])}
        if len(self.failures.get(ip, [])) >= 10 or sum(map(len, self.failures.values())) >= 100:
            return False
        if hmac.compare_digest(code.upper().encode(), self.pairing_token.upper().encode()):
            return True
        self.failures.setdefault(ip, []).append(now)
        return False

    def crowded(self, ip: str) -> bool:
        """Too many connections are waiting for the code to accept another from here."""
        waiting = [s.ip for s in self.sessions.values() if not s.paired]
        return waiting.count(ip) >= 8 or len(waiting) >= 32

    async def take_over(self, sid: str, device_id: str) -> Optional[ClientSession]:
        """Give a reconnecting device the control its old connection still holds."""
        async with self._lock:
            session = self.sessions.get(sid)
            if session is None:
                return None
            device_id = device_id[:64]  # ours are short: a stranger may send anything
            session.device_id = device_id
            holder = self.sessions.get(self.active_id)
            if not session.paired or holder is None or holder is session or holder.device_id != device_id:
                return None
            holder.active, session.active = False, True
            self.active_id = sid
            return holder

    async def pair_remembered(self, sid: str, key_id: str):
        async with self._lock:
            session = self.sessions.get(sid)
            if session:
                session.paired, session.key_id = True, key_id
                self._claim_if_free(session)

    async def unpair(self, key_id: str) -> List[ClientSession]:
        """Drop the pairing of every connection of a forgotten device."""
        async with self._lock:
            dropped = [s for s in self.sessions.values() if s.key_id == key_id]
            for session in dropped:
                session.paired = session.active = False
                session.key_id = None
                if self.active_id == session.id:
                    self.active_id = None
            for session in self.sessions.values():
                self._claim_if_free(session)
            return dropped

    def _claim_if_free(self, session: ClientSession):
        # Only paired clients may hold the control slot.
        if session.paired and self.active_id is None:
            self.active_id = session.id
            session.active = True

    async def add(
        self, websocket: WebSocket, ip: str, ua: Optional[str], paired: bool = False
    ) -> ClientSession:
        async with self._lock:
            sid = str(uuid.uuid4())
            session = ClientSession(id=sid, websocket=websocket, ip=ip, ua=ua)
            self.sessions[sid] = session
            session.paired = paired or not self.require_token
            self._claim_if_free(session)
            return session

    async def remove(self, sid: str) -> Optional[ClientSession]:
        """Drop a session; return the one promoted to active in its place, if any."""
        async with self._lock:
            if sid in self.sessions:
                was_active = self.sessions[sid].active
                self.sessions.pop(sid)
                if was_active:
                    self.active_id = None
                    # Promote another paired session, if any
                    for other in self.sessions.values():
                        self._claim_if_free(other)
                    return self.sessions.get(self.active_id)
            return None

    async def set_active(self, sid: str) -> bool:
        async with self._lock:
            if sid not in self.sessions or not self.sessions[sid].paired:
                return False
            self.active_id = sid
            for s in self.sessions.values():
                s.active = s.id == sid
            return True

    async def admit(self, sid: str) -> Optional[ClientSession]:
        """Pair without the code: only for the person at the computer."""
        async with self._lock:
            session = self.sessions.get(sid)
            if session:
                session.paired = True
                self._claim_if_free(session)
            return session

    async def pair(self, sid: str, token: str):
        async with self._lock:
            session = self.sessions.get(sid)
            if session is None:
                return None
            if not self.check_code(session.ip, str(token)):
                return None
            session.paired = True
            self._claim_if_free(session)
            return session

    async def status(self) -> dict:
        async with self._lock:
            return {
                "active": self.active_id,
                "pairing_token": self.pairing_token if self.require_token else None,
                "clients": [
                    {
                        "id": s.id,
                        "ip": s.ip,
                        "ua": s.ua,
                        "paired": s.paired,
                        "active": s.active,
                        "rtt": {
                            "last": s.rtt.last,
                            "avg": s.rtt.avg,
                            "p95": s.rtt.p95,
                        },
                        "screen": {
                            "w": s.screen_w,
                            "h": s.screen_h,
                            "dpr": s.dpr,
                        },
                        "connected_at": s.connected_at,
                        "last_seen": s.last_seen,
                    }
                    for s in self.sessions.values()
                ],
            }

    async def record_rtt(self, sid: str, value: float):
        async with self._lock:
            if sid in self.sessions:
                self.sessions[sid].rtt.add(value)

    async def update_device_info(
        self, sid: str, screen_w: Optional[int], screen_h: Optional[int], dpr: Optional[float]
    ):
        async with self._lock:
            session = self.sessions.get(sid)
            if session:
                session.screen_w = screen_w
                session.screen_h = screen_h
                session.dpr = dpr

    async def mark_seen(self, sid: str):
        async with self._lock:
            if sid in self.sessions:
                self.sessions[sid].mark_seen()

    def is_paired(self, sid: str) -> bool:
        session = self.sessions.get(sid)
        return session is not None and session.paired

    def is_active(self, sid: str) -> bool:
        return self.active_id == sid
