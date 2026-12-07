"""Devices that paired once and may come back without the code.

Each gets a random key; only its SHA-256 fingerprint is kept here.
"""
from __future__ import annotations
import hashlib
import json
import os
import secrets
import time
from pathlib import Path
from typing import Optional


def _fingerprint(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


class DeviceStore:
    def __init__(self, path: Optional[Path] = None):
        self.path = path  # None keeps everything in memory
        self.devices: dict = {}
        if path:
            try:
                self.devices = dict(json.loads(path.read_text()))
            except (OSError, ValueError, TypeError):
                pass  # missing or damaged: devices simply pair again

    def add(self, name: str) -> str:
        key = secrets.token_urlsafe(32)
        self.devices[_fingerprint(key)] = {"name": name[:160], "added": time.time()}
        self._save()
        return key

    def find(self, key: str) -> Optional[str]:
        device_id = _fingerprint(key)
        return device_id if device_id in self.devices else None

    def forget(self, device_id: str) -> bool:
        if self.devices.pop(device_id, None) is None:
            return False
        self._save()
        return True

    def list(self) -> list:
        return [{"id": device_id, **info} for device_id, info in self.devices.items()]

    def _save(self):
        if not self.path:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as file:
            json.dump(self.devices, file)
        os.replace(temporary, self.path)
