import asyncio
import time
import unittest
from unittest import mock

try:
    import Quartz
except ImportError:  # pragma: no cover
    Quartz = None

from tests.fake_window_host import FakeHost
from touchbridge.app.input import base
from touchbridge.app.protocol import WinInput
from touchbridge.app.windowview.base import WindowInfo
from touchbridge.app.windowview.inputs import WindowInput, to_screen

NOT_FRONT = "La finestra non viene in primo piano"


class Recorder(base.NoOpBackend):
    def __init__(self):
        self.calls = []

    def move_absolute(self, x, y):
        self.calls.append(("move", x, y))

    def mouse_down(self, button):
        self.calls.append(("down", button))

    def mouse_up(self, button):
        self.calls.append(("up", button))

    def click(self, button, clicks=None):
        self.calls.append(("click", button) if clicks is None else ("click", button, clicks))

    def scroll(self, dx, dy):
        self.calls.append(("scroll", dx, dy))


def win(id=1, x=100, y=50, w=800, h=600):
    return WindowInfo(id, 1, "App", "Title", x, y, w, h)


class Setup:
    def __init__(self, host, clock=None):
        self.host, self.backend, self.sent = host, Recorder(), []

        async def send(m):
            self.sent.append(m)

        kw = {"clock": clock} if clock else {}
        self.wi = WindowInput(host, self.backend, send, **kw)

    async def play(self, msgs, win_id=1, close=True):
        task = asyncio.get_running_loop().create_task(self.wi.run())
        for m in msgs:
            self.wi.submit(win_id, WinInput(**m))
        await self.wi._queue.join()
        if close:
            await self.wi.close()
            await task


def run(coro):
    return asyncio.run(coro)


class WindowInputTest(unittest.TestCase):
    def test_to_screen(self):
        self.assertEqual(to_screen(win(), 0.5, 0.5), (500, 350))

    def test_tap_maps_into_window(self):
        s = Setup(FakeHost([win()]))
        run(s.play([{"kind": "tap", "x": 0.5, "y": 0.5}]))
        self.assertEqual(s.backend.calls, [("move", 500, 350), ("click", "left", 1)])

    def test_maps_to_negative_coordinates(self):
        s = Setup(FakeHost([win(x=-1200, y=0, w=1000, h=800)]))
        run(s.play([{"kind": "tap", "x": 0.1, "y": 0.1}]))
        self.assertEqual(s.backend.calls[0], ("move", -1100, 80))

    def test_not_in_front_drops_and_tells(self):
        s = Setup(FakeHost([win()], front=False))
        run(s.play([{"kind": "tap", "x": 0.5, "y": 0.5}]))
        self.assertEqual(s.backend.calls, [])
        self.assertEqual(s.sent, [{"type": "win_error", "text": NOT_FRONT}])

    def test_drag_does_not_recheck_front(self):
        host = FakeHost([win()])
        s = Setup(host)
        msgs = [{"kind": "down", "x": 0.1, "y": 0.1}] + \
            [{"kind": "drag", "x": 0.2, "y": 0.2}] * 3 + [{"kind": "up", "x": 0.3, "y": 0.3}]
        run(s.play(msgs))
        self.assertEqual([c for c in host.calls if c[0] == "bring_to_front"], [("bring_to_front", 1)])
        self.assertEqual([c[0] for c in s.backend.calls],
                         ["move", "down", "move", "move", "move", "move", "up"])

    def test_dropped_down_ignores_drag_and_up(self):
        s = Setup(FakeHost([win()], front=False))
        run(s.play([{"kind": "down", "x": 0.1, "y": 0.1}, {"kind": "drag", "x": 0.2, "y": 0.2},
                    {"kind": "up", "x": 0.2, "y": 0.2}]))
        self.assertEqual(s.backend.calls, [])
        self.assertEqual(len(s.sent), 1)

    def test_scroll_direction(self):
        s = Setup(FakeHost([win()]))
        run(s.play([{"kind": "scroll", "x": 0.5, "y": 0.5, "ny": 0.1}]))
        self.assertIn(("scroll", 0, -60), s.backend.calls)
        s = Setup(FakeHost([win()]))
        run(s.play([{"kind": "scroll", "x": 0.5, "y": 0.5, "nx": 0.1}]))
        self.assertIn(("scroll", 80, 0), s.backend.calls)

    def test_scroll_brings_front_only_on_first_of_sequence(self):
        t = [0.0]
        host = FakeHost([win()])
        s = Setup(host, clock=lambda: t[0])
        sc = {"kind": "scroll", "x": 0.5, "y": 0.5, "ny": 0.1}

        async def go():
            task = asyncio.get_running_loop().create_task(s.wi.run())
            for dt in (0, 0.1, 0.1, 0.5):
                t[0] += dt
                s.wi.submit(1, WinInput(**sc))
                await s.wi._queue.join()
            await s.wi.close()
            await task
        run(go())
        self.assertEqual(len([c for c in host.calls if c[0] == "bring_to_front"]), 2)

    def test_failed_front_rechecks_next_scroll(self):
        t = [0.0]
        host = FakeHost([win()], front=False)
        s = Setup(host, clock=lambda: t[0])
        sc = {"kind": "scroll", "x": 0.5, "y": 0.5, "ny": 0.1}

        async def go():
            task = asyncio.get_running_loop().create_task(s.wi.run())
            for _ in range(2):
                t[0] += 0.1
                s.wi.submit(1, WinInput(**sc))
                await s.wi._queue.join()
            await s.wi.close()
            await task
        run(go())
        self.assertEqual([c for c in s.backend.calls if c[0] == "scroll"], [])
        self.assertEqual(len([c for c in host.calls if c[0] == "bring_to_front"]), 2)

    def test_close_discards_pending_events(self):
        host = FakeHost([win()])
        s = Setup(host)

        async def go():
            task = asyncio.get_running_loop().create_task(s.wi.run())
            s.wi.submit(1, WinInput(kind="down", x=0.1, y=0.1))
            await s.wi._queue.join()
            host.bring_delay = 0.2
            s.wi.submit(1, WinInput(kind="tap", x=0.5, y=0.5))
            await asyncio.sleep(0.05)  # the first tap is now in flight
            s.wi.submit(1, WinInput(kind="tap", x=0.6, y=0.6))
            s.wi.submit(1, WinInput(kind="text", text="secret"))
            s.wi.submit(1, WinInput(kind="key", k="c", cmd=True))
            await s.wi.close()
            await task
        run(go())
        self.assertEqual(host.typed, [])
        self.assertEqual(host.keys, [])
        self.assertLessEqual(len([c for c in s.backend.calls if c[0] == "click"]), 1)
        self.assertNotIn(("move", 580, 350), s.backend.calls)
        self.assertEqual(s.backend.calls[-1], ("up", "left"))

    def test_rclick_text_key(self):
        host = FakeHost([win()])
        s = Setup(host)
        run(s.play([{"kind": "rclick", "x": 0.5, "y": 0.5}, {"kind": "text", "text": "ciao"},
                    {"kind": "key", "k": "c", "cmd": True}]))
        self.assertEqual(s.backend.calls, [("move", 500, 350), ("click", "right", 1)])
        self.assertEqual(host.typed, ["ciao"])
        self.assertEqual(host.keys, [("c", True)])

    def test_gone_window_drops_event(self):
        host = FakeHost([])
        s = Setup(host)
        run(s.play([{"kind": "tap", "x": 0.5, "y": 0.5}, {"kind": "text", "text": "x"}]))
        self.assertEqual(s.backend.calls, [])
        self.assertEqual(host.typed, [])

    def test_close_releases_held_button(self):
        s = Setup(FakeHost([win()]))
        run(s.play([{"kind": "down", "x": 0.1, "y": 0.1}]))
        self.assertEqual(s.backend.calls[-1], ("up", "left"))

    def test_close_releases_even_if_window_gone(self):
        host = FakeHost([win()])
        s = Setup(host)

        async def go():
            task = asyncio.get_running_loop().create_task(s.wi.run())
            s.wi.submit(1, WinInput(kind="down", x=0.1, y=0.1))
            await s.wi._queue.join()
            host.windows.clear()
            await s.wi.close()
            await task
        run(go())
        self.assertEqual(s.backend.calls[-1], ("up", "left"))

    def test_up_clears_held_and_submit_after_close_ignored(self):
        s = Setup(FakeHost([win()]))
        run(s.play([{"kind": "down", "x": 0.1, "y": 0.1}, {"kind": "up", "x": 0.1, "y": 0.1}]))
        self.assertEqual([c for c in s.backend.calls if c[0] == "up"], [("up", "left")])
        n = len(s.backend.calls)
        s.wi.submit(1, WinInput(kind="tap", x=0.5, y=0.5))
        self.assertEqual(len(s.backend.calls), n)

    def test_receive_loop_not_blocked(self):
        host = FakeHost([win()])
        host.bring_delay = 0.2
        s = Setup(host)

        async def go():
            task = asyncio.get_running_loop().create_task(s.wi.run())
            t0 = time.monotonic()
            s.wi.submit(1, WinInput(kind="tap", x=0.5, y=0.5))
            elapsed = time.monotonic() - t0
            await s.wi.close()
            await task
            return elapsed
        self.assertLess(run(go()), 0.05)
        self.assertEqual(s.backend.calls[-1], ("click", "left", 1))

    def test_double_tap_clicks_twice_at_the_first_point(self):
        s = Setup(FakeHost([win()]))
        # 0.03 of 800 px = 24 pt apart: too far for macOS on its own
        run(s.play([{"kind": "tap", "x": 0.5, "y": 0.5},
                    {"kind": "tap", "x": 0.53, "y": 0.5, "clicks": 2}]))
        self.assertEqual(s.backend.calls, [("move", 500, 350), ("click", "left", 1),
                                           ("move", 500, 350), ("click", "left", 2)])

    def test_single_taps_force_click_state_one(self):
        s = Setup(FakeHost([win()]))
        run(s.play([{"kind": "tap", "x": 0.5, "y": 0.5}, {"kind": "tap", "x": 0.5, "y": 0.5}]))
        self.assertEqual([c for c in s.backend.calls if c[0] == "click"],
                         [("click", "left", 1), ("click", "left", 1)])

    def test_double_without_a_first_tap_is_single(self):
        s = Setup(FakeHost([win()]))
        run(s.play([{"kind": "down", "x": 0.1, "y": 0.1}, {"kind": "up", "x": 0.1, "y": 0.1},
                    {"kind": "tap", "x": 0.5, "y": 0.5, "clicks": 2}]))
        self.assertEqual(s.backend.calls[-2:], [("move", 500, 350), ("click", "left", 1)])


@unittest.skipUnless(Quartz, "needs macOS")
class MacClickCountTest(unittest.TestCase):
    def states(self, clicks_list, times):
        from touchbridge.app.input.macos_quartz import MacOSBackend
        states = []
        read = lambda tap, ev: states.append(
            Quartz.CGEventGetIntegerValueField(ev, Quartz.kCGMouseEventClickState))
        with mock.patch.object(Quartz, "CGEventPost", read), \
             mock.patch("touchbridge.app.input.macos_quartz.time.monotonic", side_effect=times):
            mac = MacOSBackend()
            for clicks in clicks_list:
                mac.click("left", clicks)
        return states

    def test_forced_double_even_when_slow(self):
        self.assertEqual(self.states([1, 2], [10.0, 10.45]), [1, 1, 2, 2])
        self.assertEqual(self.states([1, 2], [10.0, 13.0]), [1, 1, 2, 2])

    def test_forced_single_even_when_quick(self):
        self.assertEqual(self.states([1, 1], [10.0, 10.1]), [1, 1, 1, 1])

    def test_no_count_keeps_guessing(self):
        self.assertEqual(self.states([None, None], [10.0, 10.2]), [1, 1, 2, 2])


if __name__ == "__main__":
    unittest.main()
