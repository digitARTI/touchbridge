"""A WindowHost, a touch pointer and a tablet mode that record calls and never touch the computer."""
import time

from touchbridge.app.windowview.base import SCREEN_ID, Frame, View, WindowHost, WindowInfo

SCREEN = WindowInfo(SCREEN_ID, 0, "Schermo", "", 0, 0, 1000, 500)


class FakeHost(WindowHost):
    def __init__(self, windows=None, permitted=True, front=True, screen=False):
        self.windows = list(windows or [])
        self.screen = screen
        self._permitted = permitted
        self.front = front
        self.bring_delay = 0.0
        self.calls = []
        self.captures = []  # (id, View, maxw)
        self.typed = []
        self.keys = []
        self.permission_requests = 0
        self.digest = b"d0"
        self.snaps = {}  # id -> Snap; a listed window without one gets a plain grey 160x100
        self.thumb_delay = 0.0
        self._n = 0

    def change(self):
        self._n += 1
        self.digest = ("d%d" % self._n).encode()

    def supported(self):
        return True

    def permitted(self):
        return self._permitted

    def request_permission(self):
        self.permission_requests += 1
        self.calls.append(("request_permission",))

    def has_screen(self):
        return self.screen

    def list(self):
        self.calls.append(("list",))
        return list(self.windows)

    def info(self, id):
        if id == SCREEN_ID:
            return SCREEN if self.screen else None
        for w in self.windows:
            if w.id == id:
                return w
        return None

    def capture(self, id, view, maxw):
        self.calls.append(("capture", id))
        self.captures.append((id, view, maxw))
        if self.info(id) is None:
            return None
        d = self.digest
        return Frame(b"jpg" + d, 100, 60, d)

    def snapshot(self, id):
        self.calls.append(("snapshot", id))
        if self.info(id) is None:
            return None
        return self.snaps.get(id) or (bytes(160 * 100), 160, 100)

    def thumbnail(self, id, maxw):
        self.calls.append(("thumbnail", id, maxw))
        if self.thumb_delay:
            time.sleep(self.thumb_delay)
        if self.info(id) is None:
            return None
        return Frame(b"th%d" % id, 120, 80, b"")

    def bring_to_front(self, id, timeout=0.4):
        self.calls.append(("bring_to_front", id))
        if self.bring_delay:
            time.sleep(self.bring_delay)
        return self.front

    def type_text(self, text):
        self.typed.append(text)
        self.calls.append(("type_text", text))

    def press_key(self, k, cmd):
        self.keys.append((k, cmd))
        self.calls.append(("press_key", k, cmd))


class FakePointer:
    """Stands in for the Windows touch pointer: records the mouse-backend calls it gets."""

    def __init__(self):
        self.calls = []
        self.releases = 0

    def move_absolute(self, x, y):
        self.calls.append(("move", x, y))

    def mouse_down(self, button="left"):
        self.calls.append(("down", button))

    def mouse_up(self, button="left"):
        self.calls.append(("up", button))

    def click(self, button="left", clicks=None):
        self.calls.append(("click", button))

    def scroll(self, dx, dy):
        self.calls.append(("scroll", dx, dy))

    def move_relative(self, dx, dy):
        self.calls.append(("rel", dx, dy))

    def release(self):
        self.releases += 1


class FakeTablet:
    def __init__(self):
        self.enters = 0
        self.leaves = 0
        self.on_enter = None  # called inside enter, to change things while it runs

    def enter(self):
        self.enters += 1
        if self.on_enter:
            self.on_enter()

    def leave(self):
        self.leaves += 1
