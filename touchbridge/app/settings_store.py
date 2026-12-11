"""Small switches of this computer that must survive a restart (for example Finestre on or off)."""
from __future__ import annotations
import json
import os
from pathlib import Path
from typing import Optional


class SettingsStore:
    def __init__(self, path: Optional[Path] = None):
        self.path = path  # None keeps everything in memory
        self.values: dict = {}
        if path:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self.values = data
            except (OSError, ValueError):
                pass  # missing or damaged: start empty

    def get(self, key: str, default=None):
        return self.values.get(key, default)

    def set(self, key: str, value) -> None:
        self.values[key] = value
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w",
                       encoding="utf-8") as file:
            json.dump(self.values, file)
        os.replace(temporary, self.path)  # a crash never leaves half a file
