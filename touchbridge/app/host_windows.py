"""The Windows side of the widgets. Importing is safe anywhere: Windows is only touched when called."""
from __future__ import annotations
import csv
import ctypes
import io
import os
import re
import shutil
import subprocess
import threading
import time

from . import win32

CONTROL, ALT_V = 0x11, 0x56
KEYS = {"copy": 0x43, "cut": 0x58, "paste": 0x56, "undo": 0x5A, "save": 0x53, "select_all": 0x41}
SLIDE_KEYS = {"previous": 0x25, "next": 0x27, "black": 0x42, "end": 0x1B}

BRIGHTNESS_SCRIPT = (
    "$now = (Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightness -ErrorAction Stop)[0]"
    ".CurrentBrightness; $next = [Math]::Max(0, [Math]::Min(100, $now + STEP)); "
    "Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightnessMethods | "
    "Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{Timeout=0; Brightness=[byte]$next} | Out-Null")

# The media controls Windows shows next to the volume, read through WinRT.
PLAYING_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
  $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait($operation, $type) {
  $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
  if (-not $task.Wait(4000)) { exit 0 }
  $task.Result
}
$null = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]
$manager = Wait ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]::RequestAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager])
$session = $manager.GetCurrentSession()
if ($session -and $session.GetPlaybackInfo().PlaybackStatus -eq 'Playing') {
  $media = Wait ($session.TryGetMediaPropertiesAsync()) ([Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties])
  $media.Title
  $media.Artist
}
"""


def _run(command: list) -> str:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    encoding = "utf-8" if command[0] == "powershell" else "oem"  # console tools speak the old code page
    return subprocess.run(command, capture_output=True, encoding=encoding, errors="replace", timeout=15,
                          check=True, creationflags=flags).stdout


def parse_netstat(output: str):
    """`netstat -e`: the first line with two numbers is the bytes, whatever the language."""
    for line in output.splitlines():
        found = re.search(r"(\d+)\s+(\d+)\s*$", line)
        if found:
            return int(found.group(1)), int(found.group(2))
    raise OSError("netstat gave no counters")


def parse_tasklist(output: str, most: int = 5):
    memory: dict = {}
    for row in csv.reader(io.StringIO(output)):
        if len(row) >= 5:
            name = row[0][:-4] if row[0].lower().endswith(".exe") else row[0]
            memory[name] = memory.get(name, 0) + int(re.sub(r"\D", "", row[4]) or 0) * 1024
    return [(name, None, size) for name, size in sorted(memory.items(), key=lambda x: -x[1])[:most]]


class WindowsSystem:
    def __init__(self, api=win32, run=_run, clock=time.monotonic, sleep=time.sleep):
        self.api, self.run, self.clock, self.sleep = api, run, clock, sleep
        self.processor = None  # (when, idle, total) of the last look
        self.brightness_kept = None  # (until when, level)
        self.keeper = None  # releases the keep-awake request when set

    def _powershell(self, script: str) -> str:
        return self.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script])

    def battery(self):
        return self.api.battery()

    def cpu(self) -> int:
        """Use since the last look; the first time, or after a pause, over a short wait."""
        if self.processor and self.clock() - self.processor[0] < 30:
            _, idle, total = self.processor
        else:
            idle, total = self.api.processor_times()
            self.sleep(0.3)
        idle_after, total_after = self.api.processor_times()
        self.processor = (self.clock(), idle_after, total_after)
        if total_after <= total:
            return 0
        return max(0, min(100, round(100 * (1 - (idle_after - idle) / (total_after - total)))))

    def memory(self):
        return self.api.memory()

    def disks(self):
        found = []
        for letter in self.api.fixed_drives():
            try:
                usage = shutil.disk_usage(letter + ":\\")
            except OSError:
                continue
            found.append((f"Disco {letter}", usage.free, usage.total))
        return found

    def net_counters(self):
        return parse_netstat(self.run(["netstat", "-e"]))

    def wifi(self):
        try:
            output = self.run(["netsh", "wlan", "show", "interfaces"])
        except subprocess.CalledProcessError:
            return None  # no Wi-Fi card, or Windows wants the location permission
        found = re.search(r"^\s*SSID\s*:\s*(.+)$", output, re.MULTILINE)
        return found.group(1).strip() if found else None

    def uptime(self) -> float:
        return self.api.uptime()

    def processes(self):
        return parse_tasklist(self.run(["tasklist", "/fo", "csv", "/nh"]))

    def volume(self):
        return self.api.audio_state()[2]

    def set_volume(self, level: int):
        self.api.set_volume(level)

    def brightness(self, direction: str):
        self.brightness_kept = None
        try:
            self._powershell(BRIGHTNESS_SCRIPT.replace("STEP", "10" if direction == "up" else "-10"))
        except subprocess.CalledProcessError:
            raise ValueError("Questo schermo non si può regolare")

    def brightness_level(self):
        """Reading it starts PowerShell, so the answer is kept: briefly, or for long
        when the screen cannot be read at all (desktop monitors)."""
        if self.brightness_kept and self.clock() < self.brightness_kept[0]:
            return self.brightness_kept[1]
        level = self._read_brightness()
        self.brightness_kept = (self.clock() + (30 if level is not None else 600), level)
        return level

    def _read_brightness(self):
        try:
            found = self._powershell("(Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightness "
                                     "-ErrorAction Stop)[0].CurrentBrightness").strip()
        except subprocess.CalledProcessError:
            return None  # desktop monitors do not offer it
        return int(found) if found.isdigit() else None

    def set_brightness(self, level: int):
        self.brightness_kept = None
        try:
            self._powershell("Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBrightnessMethods "
                             "-ErrorAction Stop | Invoke-CimMethod -MethodName WmiSetBrightness "
                             f"-Arguments @{{Timeout=0; Brightness=[byte]{int(level)}}} | Out-Null")
        except subprocess.CalledProcessError:
            raise ValueError("Questo schermo non si può regolare")

    def power(self, what: str):
        if what == "sleep":
            self.api.suspend()
        else:
            self.run(["shutdown", "/r" if what == "restart" else "/s", "/t", "0"])

    def awake(self, seconds: int):
        if self.keeper:
            self.keeper.set()
            self.keeper = None
        if not seconds:
            return
        release = self.keeper = threading.Event()

        def hold():  # the request belongs to the thread that makes it
            self.api.keep_awake(True)
            release.wait(seconds)
            self.api.keep_awake(False)

        threading.Thread(target=hold, daemon=True).start()

    def clipboard(self) -> str:
        return self.api.clipboard()

    def set_clipboard(self, text: str):
        self.api.set_clipboard(text)

    def type_text(self, text: str):
        self.api.type_text(text)

    def open(self, target: str):
        self.api.start(target)

    def shortcut(self, name: str):
        self.api.press(CONTROL, KEYS[name])

    def slides(self, name: str):
        self.api.press(SLIDE_KEYS[name])

    def now_playing(self):
        lines = self._powershell(PLAYING_SCRIPT).splitlines()
        if not lines or not lines[0].strip():
            return None, None
        return lines[0], lines[1] if len(lines) > 1 else ""

    def outputs(self):
        return None  # Windows has no official way to switch: open its own chooser instead

    def set_output(self, device):
        self.api.press(0x5B, CONTROL, ALT_V)  # Win+Ctrl+V

    def notify(self, text: str):
        threading.Thread(target=self.api.message_box, args=(text,), daemon=True).start()
