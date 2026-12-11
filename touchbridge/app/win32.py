"""The Windows system calls, through ctypes so that nothing extra has to be installed.

Importing this file is safe anywhere: Windows is only touched when a function runs.
Sizes are spelled out (c_uint32...) so the structures are also right when tested elsewhere.
"""
from __future__ import annotations
import ctypes
import os
import sys
import time
import uuid
from contextlib import contextmanager
from typing import Optional

MOVE, WHEEL, HWHEEL = 0x0001, 0x0800, 0x1000
VIRTUALDESK, ABSOLUTE = 0x4000, 0x8000
_KEY_EXTENDED, _KEY_UP = 0x1, 0x2
_EXTENDED_KEYS = {0x25, 0x27, 0x2C, 0x5B}  # arrows, print screen, Windows key


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_int32), ("dy", ctypes.c_int32), ("mouseData", ctypes.c_uint32),
                ("dwFlags", ctypes.c_uint32), ("time", ctypes.c_uint32), ("dwExtraInfo", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_uint16), ("wScan", ctypes.c_uint16), ("dwFlags", ctypes.c_uint32),
                ("time", ctypes.c_uint32), ("dwExtraInfo", ctypes.c_size_t)]


class _DATA(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("data",)
    _fields_ = [("type", ctypes.c_uint32), ("data", _DATA)]


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int32), ("y", ctypes.c_int32)]


def _user32():
    return ctypes.WinDLL("user32", use_last_error=True)


def _send(item: INPUT):
    if _user32().SendInput(1, ctypes.byref(item), ctypes.sizeof(INPUT)) != 1:
        raise OSError(ctypes.get_last_error(), "SendInput refused")


def mouse(flags: int, x: int = 0, y: int = 0, data: int = 0):
    _send(INPUT(type=0, mi=MOUSEINPUT(x, y, data & 0xFFFFFFFF, flags, 0, 0)))


def press(*keys: int):
    """Press the keys in order and release them backwards."""
    for key, up in [(k, 0) for k in keys] + [(k, _KEY_UP) for k in reversed(keys)]:
        flags = up | (_KEY_EXTENDED if key in _EXTENDED_KEYS else 0)
        _send(INPUT(type=1, ki=KEYBDINPUT(key, 0, flags, 0, 0)))


def dpi_aware():
    """Without this Windows reports scaled coordinates on screens set to 125% or more."""
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(2)
    except (OSError, AttributeError):
        _user32().SetProcessDPIAware()


def cursor():
    point = _POINT()
    _user32().GetCursorPos(ctypes.byref(point))
    return point.x, point.y


def screen_size():
    """Main screen only, like on the Mac."""
    user32 = _user32()
    return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)


def virtual_screen():
    """(left, top, width, height) of all screens together."""
    user32 = _user32()
    return tuple(user32.GetSystemMetrics(n) for n in (76, 77, 78, 79))


def lock():
    if not _user32().LockWorkStation():
        raise OSError(ctypes.get_last_error(), "LockWorkStation failed")


def start(program: str):
    os.startfile(program)  # fixed names, a checked web address, or a favourite chosen on this PC


def type_text(text: str):
    """Type characters whatever the keyboard layout is."""
    unicode_key = 0x4
    for character in text:
        if character in "\n\t":
            press(0x0D if character == "\n" else 0x09)
            continue
        data = character.encode("utf-16-le")
        for start_at in range(0, len(data), 2):  # two units for emoji
            unit = int.from_bytes(data[start_at:start_at + 2], "little")
            for flags in (unicode_key, unicode_key | _KEY_UP):
                _send(INPUT(type=1, ki=KEYBDINPUT(0, unit, flags, 0, 0)))


def _kernel32():
    return ctypes.WinDLL("kernel32", use_last_error=True)


class _POWER(ctypes.Structure):
    _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("percent", ctypes.c_ubyte),
                ("saver", ctypes.c_ubyte), ("left", ctypes.c_uint32), ("full", ctypes.c_uint32)]


def battery():
    """(percent or None without a battery, plugged in, minutes left or None)."""
    status = _POWER()
    if not _kernel32().GetSystemPowerStatus(ctypes.byref(status)):
        raise OSError(ctypes.get_last_error(), "GetSystemPowerStatus failed")
    if status.flag & 128 or status.percent > 100:
        return None, False, None
    minutes = None if status.left == 0xFFFFFFFF else status.left // 60
    return status.percent, status.ac == 1, minutes


class _MEMORY(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
        (name, ctypes.c_uint64) for name in ("total", "free", "page_total", "page_free",
                                             "virtual_total", "virtual_free", "extended")]


def memory():
    """(bytes in use, bytes installed)."""
    status = _MEMORY(length=ctypes.sizeof(_MEMORY))
    if not _kernel32().GlobalMemoryStatusEx(ctypes.byref(status)):
        raise OSError(ctypes.get_last_error(), "GlobalMemoryStatusEx failed")
    return status.total - status.free, status.total


def processor_times():
    """(idle, total) time of all processors since the start."""
    idle, kernel, user = ctypes.c_uint64(), ctypes.c_uint64(), ctypes.c_uint64()
    if not _kernel32().GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
        raise OSError(ctypes.get_last_error(), "GetSystemTimes failed")
    return idle.value, kernel.value + user.value  # kernel time includes the idle time


def fixed_drives():
    kernel32 = _kernel32()
    present = kernel32.GetLogicalDrives()
    return [chr(65 + n) for n in range(26)
            if present & (1 << n) and kernel32.GetDriveTypeW(chr(65 + n) + ":\\") == 3]


def uptime() -> float:
    kernel32 = _kernel32()
    kernel32.GetTickCount64.restype = ctypes.c_uint64
    return kernel32.GetTickCount64() / 1000


def keep_awake(on: bool):
    continuous, system, display = 0x80000000, 0x1, 0x2
    _kernel32().SetThreadExecutionState(ctypes.c_uint32(continuous | (system | display if on else 0)))


def suspend():
    if not ctypes.WinDLL("powrprof", use_last_error=True).SetSuspendState(0, 0, 0):
        raise OSError(ctypes.get_last_error(), "SetSuspendState failed")


def message_box(text: str):
    """A window in front of everything, with the system sound. Waits until it is closed."""
    information, on_top = 0x40, 0x40000
    _user32().MessageBoxW(None, text, "Touchbridge", information | on_top)


_UNICODE_TEXT = 13


@contextmanager
def _clipboard():
    user32 = _user32()
    for _ in range(10):  # another program may be holding it for a moment
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        raise OSError(ctypes.get_last_error(), "the clipboard is busy")
    try:
        yield user32
    finally:
        user32.CloseClipboard()


def _global_memory():
    kernel32 = _kernel32()
    handle = ctypes.c_void_p
    kernel32.GlobalAlloc.restype, kernel32.GlobalAlloc.argtypes = handle, [ctypes.c_uint, ctypes.c_size_t]
    kernel32.GlobalLock.restype, kernel32.GlobalLock.argtypes = handle, [handle]
    kernel32.GlobalUnlock.argtypes = [handle]
    kernel32.GlobalFree.argtypes = [handle]
    return kernel32


def clipboard() -> str:
    kernel32 = _global_memory()
    with _clipboard() as user32:
        user32.GetClipboardData.restype = ctypes.c_void_p
        data = user32.GetClipboardData(_UNICODE_TEXT)
        if not data:
            return ""
        address = kernel32.GlobalLock(data)
        try:
            return ctypes.wstring_at(address) if address else ""
        finally:
            kernel32.GlobalUnlock(data)


def set_clipboard(text: str):
    kernel32 = _global_memory()
    raw = text.encode("utf-16-le") + b"\0\0"
    with _clipboard() as user32:
        user32.SetClipboardData.restype = ctypes.c_void_p
        user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
        user32.EmptyClipboard()
        data = kernel32.GlobalAlloc(2, len(raw))  # movable, as the clipboard wants
        address = kernel32.GlobalLock(data) if data else None
        if not address:
            raise OSError(ctypes.get_last_error(), "no memory for the clipboard")
        ctypes.memmove(address, raw, len(raw))
        kernel32.GlobalUnlock(data)
        if not user32.SetClipboardData(_UNICODE_TEXT, data):
            kernel32.GlobalFree(data)  # on success Windows owns it
            raise OSError(ctypes.get_last_error(), "SetClipboardData failed")


def windows():
    """Return (window handles on this desktop, index of the focused one or None)."""
    user32, dwm = _user32(), ctypes.WinDLL("dwmapi")
    handle = ctypes.c_void_p
    user32.GetShellWindow.restype = user32.GetForegroundWindow.restype = user32.GetWindow.restype = handle
    shell, found = user32.GetShellWindow(), []

    def visit(window, _):
        cloaked = ctypes.c_int32(0)  # set for windows on other desktops and hidden store apps
        dwm.DwmGetWindowAttribute(handle(window), 14, ctypes.byref(cloaked), 4)
        if (user32.IsWindowVisible(handle(window)) and not user32.IsIconic(handle(window))
                and user32.GetWindowTextLengthW(handle(window)) and not user32.GetWindow(handle(window), 4)
                and not user32.GetWindowLongW(handle(window), -20) & 0x80  # tool window
                and not cloaked.value and window != shell):
            found.append(window)
        return True

    callback = ctypes.WINFUNCTYPE(ctypes.c_int, handle, handle)(visit)
    user32.EnumWindows(callback, None)
    found.sort()  # an order that does not change when focus moves
    focused = user32.GetForegroundWindow()
    return found, found.index(focused) if focused in found else None


def raise_window(window) -> bool:
    # Windows lets a program change the front window only if it was the last to send input.
    mouse(MOVE)
    return bool(_user32().SetForegroundWindow(ctypes.c_void_p(window)))


def desktop_position(ids, current):
    """(index, count) from the registry values: 16 bytes per virtual desktop."""
    if not ids or not current:
        return None
    desktops = [ids[n:n + 16] for n in range(0, len(ids), 16)]
    return (desktops.index(current), len(desktops)) if current in desktops else None


def desktops():
    """Where we are among the virtual desktops, or None. Windows has no official call for it."""
    import winreg

    def read(path, name):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                return winreg.QueryValueEx(key, name)[0]
        except OSError:
            return None

    explorer = r"Software\Microsoft\Windows\CurrentVersion\Explorer"
    current = read(explorer + r"\VirtualDesktops", "CurrentVirtualDesktop")
    if current is None:  # Windows 10 keeps it per session
        session = ctypes.c_uint32()
        ctypes.WinDLL("kernel32").ProcessIdToSessionId(os.getpid(), ctypes.byref(session))
        current = read(rf"{explorer}\SessionInfo\{session.value}\VirtualDesktops", "CurrentVirtualDesktop")
    return desktop_position(read(explorer + r"\VirtualDesktops", "VirtualDesktopIDs"), current)


# ---- sound (Core Audio, a COM interface: methods are called by their position) ----

def _guid(text: str):
    return (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


def _call(obj, index: int, types: tuple, *args):
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    method = ctypes.WINFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, *types)(table[index])
    result = method(obj, *args)
    if result < 0:
        raise OSError(result, "Core Audio call failed")


@contextmanager
def _endpoint(flow: int):
    """The volume control of the default speakers (flow 0) or microphone (flow 1)."""
    ole32 = ctypes.WinDLL("ole32")
    started = ole32.CoInitializeEx(None, 0) >= 0
    held = [ctypes.c_void_p() for _ in range(3)]
    enumerator, device, volume = held
    pointer = ctypes.POINTER(ctypes.c_void_p)
    try:
        result = ole32.CoCreateInstance(
            _guid("BCDE0395-E52F-467C-8E3D-C4579291692E"), None, 23,
            _guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), ctypes.byref(enumerator))
        if result < 0:
            raise OSError(result, "no audio system")
        _call(enumerator, 4, (ctypes.c_int, ctypes.c_int, pointer), flow, 0, ctypes.byref(device))
        _call(device, 3, (ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, pointer),
              _guid("5CDF2C82-841E-4546-9722-0CF74078229A"), 23, None, ctypes.byref(volume))
        yield volume
    finally:
        for obj in reversed(held):
            if obj:
                _call_release(obj)
        if started:
            ole32.CoUninitialize()


def _call_release(obj):
    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    ctypes.WINFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p)(table[2])(obj)


def _muted(volume) -> bool:
    muted = ctypes.c_int()
    _call(volume, 15, (ctypes.POINTER(ctypes.c_int),), ctypes.byref(muted))
    return bool(muted.value)


def audio_state():
    """Return (speakers muted, microphone muted or None without one, speaker volume 0-100)."""
    with _endpoint(0) as speakers:
        muted = _muted(speakers)
        level = ctypes.c_float()
        _call(speakers, 9, (ctypes.POINTER(ctypes.c_float),), ctypes.byref(level))
    try:
        with _endpoint(1) as microphone:
            mic_muted = _muted(microphone)
    except OSError:
        mic_muted = None
    return muted, mic_muted, round(level.value * 100)


def set_volume(percent: int):
    with _endpoint(0) as speakers:
        _call(speakers, 7, (ctypes.c_float, ctypes.c_void_p), percent / 100, None)


def toggle_mic():
    with _endpoint(1) as microphone:
        _call(microphone, 14, (ctypes.c_int, ctypes.c_void_p), not _muted(microphone), None)


# ---- screen grab (GDI) ----

class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32), ("biHeight", ctypes.c_int32),
                ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16),
                ("biCompression", ctypes.c_uint32), ("biSizeImage", ctypes.c_uint32),
                ("biXPelsPerMeter", ctypes.c_int32), ("biYPelsPerMeter", ctypes.c_int32),
                ("biClrUsed", ctypes.c_uint32), ("biClrImportant", ctypes.c_uint32)]


_SRCCOPY, _CAPTUREBLT = 0x00CC0020, 0x40000000
_HGDI_ERROR = 0xFFFFFFFF


def _gdi32():
    return ctypes.WinDLL("gdi32", use_last_error=True)


def grab_screen():
    """The main screen as (width, height, BGRA bytes, rows from the top)."""
    user32 = _user32()
    gdi32 = _gdi32()
    handle = ctypes.c_void_p  # HDC and HBITMAP are pointer-sized: the default int would cut them
    user32.GetDC.restype = handle
    user32.GetDC.argtypes = [handle]
    user32.ReleaseDC.argtypes = [handle, handle]
    gdi32.CreateCompatibleDC.restype = handle
    gdi32.CreateCompatibleDC.argtypes = [handle]
    gdi32.CreateCompatibleBitmap.restype = handle
    gdi32.CreateCompatibleBitmap.argtypes = [handle, ctypes.c_int, ctypes.c_int]
    gdi32.SelectObject.restype = handle
    gdi32.SelectObject.argtypes = [handle, handle]
    gdi32.BitBlt.argtypes = [handle, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                             handle, ctypes.c_int, ctypes.c_int, ctypes.c_uint32]
    gdi32.GetDIBits.argtypes = [handle, handle, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p,
                                ctypes.c_void_p, ctypes.c_uint]
    gdi32.DeleteObject.argtypes = [handle]
    gdi32.DeleteDC.argtypes = [handle]
    width, height = screen_size()
    screen = memory_dc = bitmap = old = None
    try:
        screen = user32.GetDC(None)
        if not screen:
            raise OSError(ctypes.get_last_error(), "GetDC failed")
        memory_dc = gdi32.CreateCompatibleDC(screen)
        bitmap = gdi32.CreateCompatibleBitmap(screen, width, height)
        if not memory_dc or not bitmap:
            raise OSError(ctypes.get_last_error(), "no bitmap for the screen")
        old = gdi32.SelectObject(memory_dc, bitmap)
        if not old or old == _HGDI_ERROR:
            old = None
            raise OSError(ctypes.get_last_error(), "SelectObject failed")
        if not gdi32.BitBlt(memory_dc, 0, 0, width, height, screen, 0, 0, _SRCCOPY | _CAPTUREBLT):
            raise OSError(ctypes.get_last_error(), "BitBlt failed")
        gdi32.SelectObject(memory_dc, old)  # GetDIBits wants a bitmap that is not in a DC
        old = None
        header = _BITMAPINFOHEADER(biSize=ctypes.sizeof(_BITMAPINFOHEADER), biWidth=width,
                                   biHeight=-height, biPlanes=1, biBitCount=32)  # negative: top-down
        pixels = ctypes.create_string_buffer(width * height * 4)
        if gdi32.GetDIBits(memory_dc, bitmap, 0, height, pixels, ctypes.byref(header), 0) != height:
            raise OSError(ctypes.get_last_error(), "GetDIBits failed")
        return width, height, pixels.raw
    finally:
        if old:
            gdi32.SelectObject(memory_dc, old)
        if memory_dc:
            gdi32.DeleteDC(memory_dc)
        if bitmap:
            gdi32.DeleteObject(bitmap)
        if screen:
            user32.ReleaseDC(None, screen)


# ---- touch injection ----

PT_TOUCH = 2
TOUCH_DOWN = 0x00010000 | 0x2 | 0x4    # new, in range, in contact
TOUCH_UPDATE = 0x00020000 | 0x2 | 0x4
TOUCH_UP = 0x00040000
TOUCH_MASK_NONE = 0


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_int32), ("top", ctypes.c_int32),
                ("right", ctypes.c_int32), ("bottom", ctypes.c_int32)]


class POINTER_INFO(ctypes.Structure):
    _fields_ = [("pointerType", ctypes.c_uint32), ("pointerId", ctypes.c_uint32),
                ("frameId", ctypes.c_uint32), ("pointerFlags", ctypes.c_uint32),
                ("sourceDevice", ctypes.c_void_p), ("hwndTarget", ctypes.c_void_p),
                ("ptPixelLocation", _POINT), ("ptHimetricLocation", _POINT),
                ("ptPixelLocationRaw", _POINT), ("ptHimetricLocationRaw", _POINT),
                ("dwTime", ctypes.c_uint32), ("historyCount", ctypes.c_uint32),
                ("InputData", ctypes.c_int32), ("dwKeyStates", ctypes.c_uint32),
                ("PerformanceCount", ctypes.c_uint64), ("ButtonChangeType", ctypes.c_int32)]


class POINTER_TOUCH_INFO(ctypes.Structure):
    _fields_ = [("pointerInfo", POINTER_INFO), ("touchFlags", ctypes.c_uint32),
                ("touchMask", ctypes.c_uint32), ("rcContact", _RECT), ("rcContactRaw", _RECT),
                ("orientation", ctypes.c_uint32), ("pressure", ctypes.c_uint32)]


def init_touch() -> bool:
    """Allow one touch contact with the default feedback. False on Windows 7 or on any error."""
    try:
        return bool(_user32().InitializeTouchInjection(1, 1))
    except (OSError, AttributeError):
        return False


def inject_touch(flags: int, x: int, y: int) -> bool:
    """Send the one contact (id 0) at a screen pixel. Never raises."""
    try:
        x, y = int(round(x)), int(round(y))
        touch = POINTER_TOUCH_INFO()
        touch.pointerInfo.pointerType = PT_TOUCH
        touch.pointerInfo.pointerId = 0
        touch.pointerInfo.pointerFlags = flags
        touch.pointerInfo.ptPixelLocation = _POINT(x, y)
        touch.touchMask = TOUCH_MASK_NONE
        touch.rcContact = _RECT(x - 1, y - 1, x + 1, y + 1)
        return bool(_user32().InjectTouchInput(1, ctypes.byref(touch)))
    except (OSError, AttributeError, TypeError, ValueError, OverflowError, ctypes.ArgumentError):
        return False


# ---- tablet mode (Windows 10) ----

_IMMERSIVE_SHELL = r"Software\Microsoft\Windows\CurrentVersion\ImmersiveShell"


def is_windows_10() -> bool:
    """Windows 11 (build 22000 and later) has no tablet mode."""
    return sys.getwindowsversion().build < 22000


def tablet_mode() -> Optional[int]:
    """The TabletMode value (0 or 1), or None when it cannot be read."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _IMMERSIVE_SHELL) as key:
            return int(winreg.QueryValueEx(key, "TabletMode")[0])
    except (OSError, ValueError, TypeError):
        return None


def set_tablet_mode(on: bool) -> None:
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _IMMERSIVE_SHELL, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, "TabletMode", 0, winreg.REG_DWORD, 1 if on else 0)
    user32 = _user32()
    user32.SendMessageTimeoutW.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_size_t,
                                           ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                                           ctypes.c_void_p]
    # tell the shell the setting changed (WM_SETTINGCHANGE to every window)
    user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "UserInteractionMode", 0x0002, 1000, None)
