"""The Dashboard of this computer: chosen widgets, notes, lists, city and other settings.

Devices keep their own copy, but a browser can forget it, so the computer keeps one too.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
from typing import Optional


class DashboardStore:
    def __init__(self, path: Optional[Path] = None):
        self.path = path  # None keeps everything in memory
        self.values: dict = {}
        if path:
            try:
                self._merge(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                pass  # missing or damaged: the next device fills it again

    def all(self) -> dict:
        return dict(self.values)

    def _merge(self, changes) -> bool:
        if not isinstance(changes, dict):
            return False
        for key, value in changes.items():
            if not key.startswith("tbw.") or len(key) > 80:
                continue
            if value is None:
                self.values.pop(key, None)
            elif (len(json.dumps(value, ensure_ascii=False)) <= 100_000
                    and (key in self.values or len(self.values) < 300)):
                self.values[key] = value
        return True

    def put(self, changes) -> dict:
        """Merge {key: value}; a value of None removes the key. Returns what was accepted."""
        if not self._merge(changes):
            return {}
        accepted = {key: value for key, value in changes.items() if self.values.get(key) == value}
        if not self.path:
            return accepted
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w",
                       encoding="utf-8") as file:
            json.dump(self.values, file)  # may hold private notes: readable by this user only
        os.replace(temporary, self.path)
        return accepted
