"""Windows 10 tablet mode: on while the device is a touchscreen, back as it was afterwards."""
from __future__ import annotations
import sys
import threading

from . import win32

KEY = "tablet_set_by_us"


class TabletMode:
    def __init__(self, store, api=win32, enabled=None, log=None):
        self.store = store
        self.api = api
        self.log = log
        if enabled is None:  # is_windows_10 only exists on Windows
            enabled = sys.platform == "win32" and bool(api.is_windows_10())
        self.enabled = enabled
        self._lock = threading.Lock()

    def _failed(self) -> None:
        if self.log:
            try:
                self.log("[tablet] failed")
            except Exception:
                pass

    def enter(self) -> None:
        """Turn tablet mode on, unless it is already on or already ours."""
        if not self.enabled:
            return
        with self._lock:
            try:
                if self.store.get(KEY) is True or self.api.tablet_mode() != 0:
                    return
                self.api.set_tablet_mode(True)
                self.store.set(KEY, True)  # only once we know we did it
            except Exception:
                self._failed()

    def leave(self) -> None:
        """Put tablet mode back, only if we turned it on and it is still on. Also run at start."""
        if not self.enabled:
            return
        with self._lock:
            if self.store.get(KEY) is not True:
                return
            try:
                if self.api.tablet_mode() == 1:
                    self.api.set_tablet_mode(False)
            except Exception:
                self._failed()
            try:
                self.store.set(KEY, False)  # never retry forever, even after a failure
            except Exception:
                self._failed()
