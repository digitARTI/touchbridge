"""The Mac window host: Quartz capture, ImageIO JPEG, Accessibility raise, key events.

The three pure helpers at the top work on the dicts of CGWindowListCopyWindowInfo and need
no Quartz, so they are tested everywhere. Quartz, AppKit and ApplicationServices are only
imported by MacWindowHost.
"""
import functools
import hashlib
import re
import subprocess
import time
from typing import List, Optional, Tuple

from .base import SCREEN_ID, Frame, Snap, View, WindowHost, WindowInfo, crop_rect
from .watch import SNAP_W

MIN_W, MIN_H = 200, 150
KEY_CODES = {"esc": 53, "tab": 48, "enter": 36, "backspace": 51, "left": 123, "right": 124,
             "down": 125, "up": 126, "a": 0, "c": 8, "v": 9, "z": 6}
JPEG_QUALITY = 0.6
THUMB_QUALITY = 0.5
RAISE_TOLERANCE = 2
POLL = 0.02


def _layer(info) -> Optional[int]:
    layer = info.get("kCGWindowLayer")
    return None if layer is None else int(layer)


def _to_window(info) -> WindowInfo:
    b = info.get("kCGWindowBounds") or {}
    return WindowInfo(
        id=int(info["kCGWindowNumber"]),
        pid=int(info.get("kCGWindowOwnerPID", 0)),
        app=str(info.get("kCGWindowOwnerName") or ""),
        title=str(info.get("kCGWindowName") or ""),
        x=float(b.get("X", 0)), y=float(b.get("Y", 0)),
        w=float(b.get("Width", 0)), h=float(b.get("Height", 0)),
    )


def normal_windows(infos: list) -> List[WindowInfo]:
    """The windows a person would pick: level 0, at least 200x150, with an owner. Order kept."""
    out = []
    for info in infos or []:
        if _layer(info) != 0 or "kCGWindowNumber" not in info:
            continue
        w = _to_window(info)
        if not w.app or w.w < MIN_W or w.h < MIN_H:
            continue
        out.append(w)
    return out


def in_front(infos: list, wid: int, pid: int) -> bool:
    """True when no other app's normal window lies above `wid` (infos are front to back)."""
    for info in infos or []:
        if _layer(info) != 0:
            continue
        if int(info.get("kCGWindowNumber", -1)) == wid:
            return True
        if int(info.get("kCGWindowOwnerPID", -1)) != pid:
            return False
    return False


def screen_info(bounds: Tuple[float, float, float, float]) -> WindowInfo:
    """The main screen as a window: `bounds` is (x, y, w, h) in points."""
    x, y, w, h = bounds
    return WindowInfo(id=SCREEN_ID, pid=0, app="Schermo", title="", x=x, y=y, w=w, h=h)


def ready(infos: list, wid: int, pid: int, focused_pid: Optional[int]) -> bool:
    """Input may go to the window: it is in front and its app has the keyboard focus."""
    return focused_pid is not None and focused_pid == pid and in_front(infos, wid, pid)


def parse_ls_pid(text: str) -> Optional[int]:
    """The pid in `lsappinfo info -only pid` output ('"pid"=41890'), or None."""
    m = re.search(r'"pid"\s*=\s*(\d+)', text or "")
    return int(m.group(1)) if m else None


def focused_pid(ax_pid, system_pid) -> Optional[int]:
    """Who has the keyboard: Accessibility first; when it cannot tell (Electron apps such as
    Claude answer -25204 / -25212), the app LaunchServices has in front."""
    pid = ax_pid()
    return pid if pid is not None else system_pid()


def is_on_screen(info) -> bool:
    """A window minimized to the Dock or on another Space counts as gone."""
    return bool(info.get("kCGWindowIsOnscreen", False))


def wants_best(view: View, window_w: float, maxw: int) -> bool:
    """Retina pixels only when the nominal ones are not enough: zoomed, or asked wider than the window."""
    return view.w < 1 or window_w < maxw


def _pooled(method):
    """Run in an autorelease pool: the stream calls us on worker threads (asyncio.to_thread)
    that have none, so autoreleased ObjC objects would live until the thread exits."""
    @functools.wraps(method)
    def wrapper(*args, **kwargs):
        import objc
        with objc.autorelease_pool():
            return method(*args, **kwargs)
    return wrapper


class MacWindowHost(WindowHost):
    def __init__(self):
        import Quartz  # noqa: F401  (ImportError here makes get_window_host fall back)
        self._Q = Quartz

    # -- listing --------------------------------------------------------------------------

    def _on_screen(self) -> list:
        Q = self._Q
        return list(Q.CGWindowListCopyWindowInfo(
            Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements,
            Q.kCGNullWindowID) or [])

    def _raw_info(self, id: int):
        Q = self._Q
        infos = Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionIncludingWindow, id) or []
        for info in infos:
            if int(info.get("kCGWindowNumber", -1)) == id:
                return info if is_on_screen(info) else None
        return None

    def supported(self) -> bool:
        return True

    @_pooled
    def permitted(self) -> bool:
        return bool(self._Q.CGPreflightScreenCaptureAccess())

    @_pooled
    def request_permission(self) -> None:
        self._Q.CGRequestScreenCaptureAccess()

    def has_screen(self) -> bool:
        return True

    def _screen_bounds(self):
        b = self._Q.CGDisplayBounds(self._Q.CGMainDisplayID())
        return b.origin.x, b.origin.y, b.size.width, b.size.height

    @_pooled
    def list(self) -> List[WindowInfo]:
        return normal_windows(self._on_screen())

    @_pooled
    def info(self, id: int) -> Optional[WindowInfo]:
        if id == SCREEN_ID:
            return screen_info(self._screen_bounds())
        raw = self._raw_info(id)
        return _to_window(raw) if raw is not None else None

    # -- capture --------------------------------------------------------------------------

    @_pooled
    def capture(self, id: int, view: View, maxw: int) -> Optional[Frame]:
        Q = self._Q
        win = self.info(id)
        if win is None or win.w <= 0 or win.h <= 0:
            return None
        resolution = (Q.kCGWindowImageBestResolution if wants_best(view, win.w, maxw)
                      else Q.kCGWindowImageNominalResolution)
        bounds = Q.CGRectMake(win.x, win.y, win.w, win.h)
        if id == SCREEN_ID:
            img = Q.CGWindowListCreateImage(bounds, Q.kCGWindowListOptionOnScreenOnly,
                                            Q.kCGNullWindowID, resolution)
        else:
            above = Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenAboveWindow, id) or []
            ids = [int(i["kCGWindowNumber"]) for i in above
                   if int(i.get("kCGWindowOwnerPID", -1)) == win.pid] + [id]
            img = Q.CGWindowListCreateImageFromArray(bounds, ids, resolution)
            if img is None:
                # Fallback: the chosen window alone (menus above it are then not seen).
                img = Q.CGWindowListCreateImage(bounds, Q.kCGWindowListOptionIncludingWindow, id, resolution)
        return self._crop_and_encode(img, view, maxw)

    def _crop_and_encode(self, img, view: View, maxw: int) -> Optional[Frame]:
        """Crop to the zoomed view, scale to maxw and compress: shared by windows and the screen."""
        Q = self._Q
        if img is None:
            return None
        pw, ph = Q.CGImageGetWidth(img), Q.CGImageGetHeight(img)
        if pw == 0 or ph == 0:
            return None
        if view.w < 1:
            img = Q.CGImageCreateWithImageInRect(img, Q.CGRectMake(*crop_rect(view, pw, ph)))
            if img is None:
                return None
            pw, ph = Q.CGImageGetWidth(img), Q.CGImageGetHeight(img)
        out = self.encode(img, pw, ph, maxw)
        if out is None:
            return None
        jpeg, width, height, digest = out
        return Frame(jpeg=jpeg, width=width, height=height, digest=digest)

    @_pooled
    def encode(self, img, pw: int, ph: int, maxw: int):
        """Scale to maxw, hash the pixels, compress: (jpeg, width, height, digest) or None."""
        Q = self._Q
        img = self._scale(img, pw, ph, maxw)
        if img is None:
            return None
        width, height = Q.CGImageGetWidth(img), Q.CGImageGetHeight(img)
        pixels = bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(img)))
        digest = hashlib.blake2b(pixels, digest_size=16).digest()
        jpeg = self._jpeg(img)
        if not jpeg:
            return None
        return jpeg, width, height, digest

    def _scale(self, img, pw: int, ph: int, maxw: int):
        """Draw into a fresh bitmap no wider than maxw: same pixel format every time, so the
        digest compares like with like, and a cropped image no longer shares its parent's data."""
        Q = self._Q
        nw = min(pw, max(1, int(maxw)))
        nh = max(1, int(round(ph * nw / float(pw))))
        ctx = Q.CGBitmapContextCreate(None, nw, nh, 8, 0, Q.CGColorSpaceCreateDeviceRGB(),
                                      Q.kCGImageAlphaNoneSkipFirst | Q.kCGBitmapByteOrder32Little)
        if ctx is None:
            return None
        Q.CGContextSetInterpolationQuality(ctx, Q.kCGInterpolationMedium)
        Q.CGContextDrawImage(ctx, Q.CGRectMake(0, 0, nw, nh), img)
        return Q.CGBitmapContextCreateImage(ctx)

    def _window_image(self, id: int):
        """The window alone, without its shadow, at nominal resolution. None when not on screen."""
        Q = self._Q
        if self._raw_info(id) is None:
            return None
        img = Q.CGWindowListCreateImage(
            Q.CGRectNull, Q.kCGWindowListOptionIncludingWindow, id,
            Q.kCGWindowImageBoundsIgnoreFraming | Q.kCGWindowImageNominalResolution)
        if img is None or Q.CGImageGetWidth(img) == 0 or Q.CGImageGetHeight(img) == 0:
            return None
        return img

    @_pooled
    def snapshot(self, id: int) -> Optional[Snap]:
        Q = self._Q
        img = self._window_image(id)
        if img is None:
            return None
        pw, ph = Q.CGImageGetWidth(img), Q.CGImageGetHeight(img)
        w = SNAP_W
        h = max(1, int(round(ph * w / float(pw))))
        ctx = Q.CGBitmapContextCreate(None, w, h, 8, w, Q.CGColorSpaceCreateDeviceGray(), Q.kCGImageAlphaNone)
        if ctx is None:
            return None
        Q.CGContextSetInterpolationQuality(ctx, Q.kCGInterpolationMedium)
        Q.CGContextDrawImage(ctx, Q.CGRectMake(0, 0, w, h), img)
        grey = Q.CGBitmapContextCreateImage(ctx)
        if grey is None:
            return None
        pixels = bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(grey)))
        row = Q.CGImageGetBytesPerRow(grey)
        if row != w:  # CoreGraphics padded the rows: keep only the pixels
            pixels = b"".join(pixels[r * row:r * row + w] for r in range(h))
        if len(pixels) != w * h:
            return None
        return pixels, w, h

    @_pooled
    def thumbnail(self, id: int, maxw: int) -> Optional[Frame]:
        Q = self._Q
        img = self._window_image(id)
        if img is None:
            return None
        img = self._scale(img, Q.CGImageGetWidth(img), Q.CGImageGetHeight(img), maxw)
        if img is None:
            return None
        jpeg = self._jpeg(img, THUMB_QUALITY)
        if not jpeg:
            return None
        return Frame(jpeg=jpeg, width=Q.CGImageGetWidth(img), height=Q.CGImageGetHeight(img), digest=b"")

    def _jpeg(self, img, quality: float = JPEG_QUALITY) -> bytes:
        Q = self._Q
        from Foundation import NSMutableData
        data = NSMutableData.alloc().init()
        dest = Q.CGImageDestinationCreateWithData(data, "public.jpeg", 1, None)
        if dest is None:
            return b""
        Q.CGImageDestinationAddImage(dest, img, {Q.kCGImageDestinationLossyCompressionQuality: quality})
        if not Q.CGImageDestinationFinalize(dest):
            return b""
        return bytes(data)

    # -- bringing to front ----------------------------------------------------------------

    def _focused_pid(self) -> Optional[int]:
        """The pid of the app with the keyboard focus. None when unknown."""
        return focused_pid(self._ax_focused_pid, self._front_app_pid)

    def _ax_focused_pid(self) -> Optional[int]:
        """Via Accessibility (works off the main thread, unlike NSWorkspace.frontmostApplication)."""
        import ApplicationServices as AS
        err, app = AS.AXUIElementCopyAttributeValue(
            AS.AXUIElementCreateSystemWide(), AS.kAXFocusedApplicationAttribute, None)
        if err != 0 or app is None:
            return None
        err, pid = AS.AXUIElementGetPid(app, None)
        return int(pid) if err == 0 else None

    def _front_app_pid(self) -> Optional[int]:
        """The front app according to LaunchServices (about 12 ms, asked only when Accessibility
        cannot tell). NSWorkspace would be stale here: this process runs no AppKit event loop."""
        try:
            asn = subprocess.run(["lsappinfo", "front"], capture_output=True, text=True,
                                 timeout=1).stdout.strip()
            if not asn:
                return None
            out = subprocess.run(["lsappinfo", "info", "-only", "pid", asn], capture_output=True,
                                 text=True, timeout=1).stdout
        except (OSError, subprocess.SubprocessError):
            return None
        return parse_ls_pid(out)

    def _ready(self, id: int, pid: int) -> bool:
        return ready(self._on_screen(), id, pid, self._focused_pid())

    @_pooled
    def bring_to_front(self, id: int, timeout: float = 0.4) -> bool:
        if id == SCREEN_ID:
            return True  # the screen has no "front" rule
        win = self.info(id)
        if win is None:
            return False
        if self._ready(id, win.pid):
            return True
        self._activate(win.pid)
        self._ax_raise(win)
        deadline = time.monotonic() + timeout
        while True:
            if self._ready(id, win.pid):
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(POLL)

    def _activate(self, pid: int) -> None:
        """Ask the app to come forward; activateWithOptions_ is only a request since macOS 14,
        so the app's AX element is also told it is frontmost."""
        import ApplicationServices as AS
        from AppKit import NSRunningApplication
        app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        if app is not None:
            app.activateWithOptions_(1 << 1)  # NSApplicationActivateIgnoringOtherApps
        AS.AXUIElementSetAttributeValue(AS.AXUIElementCreateApplication(pid), AS.kAXFrontmostAttribute, True)

    @_pooled
    def _ax_raise(self, win: WindowInfo) -> None:
        """Raise the AX window with the same position and size (the only link between the
        CG window number and its Accessibility element)."""
        import ApplicationServices as AS

        def attr(el, name):
            err, val = AS.AXUIElementCopyAttributeValue(el, name, None)
            return val if err == 0 else None

        axapp = AS.AXUIElementCreateApplication(win.pid)
        for axwin in attr(axapp, AS.kAXWindowsAttribute) or []:
            pos, size = attr(axwin, AS.kAXPositionAttribute), attr(axwin, AS.kAXSizeAttribute)
            if pos is None or size is None:
                continue
            _, p = AS.AXValueGetValue(pos, AS.kAXValueCGPointType, None)
            _, s = AS.AXValueGetValue(size, AS.kAXValueCGSizeType, None)
            if (abs(p.x - win.x) <= RAISE_TOLERANCE and abs(p.y - win.y) <= RAISE_TOLERANCE
                    and abs(s.width - win.w) <= RAISE_TOLERANCE and abs(s.height - win.h) <= RAISE_TOLERANCE):
                AS.AXUIElementPerformAction(axwin, AS.kAXRaiseAction)
                return

    # -- text and keys --------------------------------------------------------------------

    @_pooled
    def type_text(self, text: str) -> None:
        from ..host_mac import MacSystem
        MacSystem().type_text(text)

    @_pooled
    def press_key(self, k: str, cmd: bool) -> None:
        Q = self._Q
        code = KEY_CODES.get(k)
        if code is None:
            return
        flags = Q.kCGEventFlagMaskCommand if cmd else 0
        for down in (True, False):
            ev = Q.CGEventCreateKeyboardEvent(None, code, down)
            Q.CGEventSetFlags(ev, flags)
            Q.CGEventPost(Q.kCGHIDEventTap, ev)
