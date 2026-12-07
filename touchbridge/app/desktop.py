"""Windows of the current desktop, and which desktop (Space) is showing."""
from __future__ import annotations


def _attribute(element, name):
    import ApplicationServices as AX

    error, value = AX.AXUIElementCopyAttributeValue(element, name, None)
    return None if error else value


def windows():
    """Return (windows, index of the focused one or None). Needs the Accessibility permission.

    Each window is an (app element, window element) pair, in an order that does not change
    when focus moves, so that stepping through it really visits every window.
    """
    import ApplicationServices as AX
    import Quartz

    # The window server list is always fresh and holds only what is on this desktop.
    on_screen = Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
        Quartz.kCGNullWindowID) or []
    front_to_back = [w["kCGWindowOwnerPID"] for w in on_screen if w["kCGWindowLayer"] == 0]

    found, focused = [], None
    for pid in sorted(set(front_to_back)):
        app = AX.AXUIElementCreateApplication(pid)
        current = _attribute(app, "AXFocusedWindow") if pid == front_to_back[0] else None
        for window in sorted(_attribute(app, "AXWindows") or [], key=hash):
            if _attribute(window, "AXSubrole") != "AXStandardWindow" or _attribute(window, "AXMinimized"):
                continue
            if current is not None and window == current:
                focused = len(found)
            found.append((app, window))
    return found, focused


def raise_window(target):
    import ApplicationServices as AX

    app, window = target
    AX.AXUIElementPerformAction(window, "AXRaise")
    AX.AXUIElementSetAttributeValue(app, "AXFrontmost", True)


def desktops():
    """Return (index of the current desktop, how many there are) on the main display.

    Uses a private but long-standing CoreGraphics call: macOS has no public one.
    """
    import objc
    from Foundation import NSBundle

    bundle = NSBundle.bundleWithPath_("/System/Library/Frameworks/CoreGraphics.framework")
    private = {}
    objc.loadBundleFunctions(bundle, private, [("CGSMainConnectionID", b"I"),
                                               ("CGSCopyManagedDisplaySpaces", b"@I")])
    display = private["CGSCopyManagedDisplaySpaces"](private["CGSMainConnectionID"]())[0]
    ids = [space["ManagedSpaceID"] for space in display["Spaces"]]
    return ids.index(display["Current Space"]["ManagedSpaceID"]), len(ids)
