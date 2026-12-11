"""Two-finger scroll keeps going after the fingers lift, with the trackpad's phases on the Mac."""
import asyncio
import time
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from tests.fake_window_host import FakeHost
from tests.test_drag import Quartz
from tests.test_token_exposure import TOKEN
from tests.test_windows_access import SENTINEL, of_type, receive_until, wait_for
from touchbridge.app import momentum as inertia
from touchbridge.app.config import Settings
from touchbridge.app.input import base
from touchbridge.app.main import create_app
from touchbridge.app.momentum import Momentum

if Quartz:
    from touchbridge.app.input.macos_quartz import MacOSBackend


class FakeTime:
    def __init__(self):
        self.now = 100.0

    def clock(self):
        return self.now

    async def sleep(self, seconds):
        self.now += seconds
        await asyncio.sleep(0)


def run_momentum(vx, vy, stop_after=None):
    """Momentum with a fake clock until it ends (or until stop_after ticks, then stop())."""
    calls = []
    fake = FakeTime()

    async def main():
        momentum = Momentum(lambda dx, dy, phase: calls.append((dx, dy, phase)), clock=fake.clock, sleep=fake.sleep)
        started = momentum.start(vx, vy)
        while momentum.running:
            if stop_after is not None and len(calls) >= stop_after:
                momentum.stop()
                for _ in range(5):
                    await asyncio.sleep(0)
                break
            await asyncio.sleep(0)
        return started, fake.now

    started, end = asyncio.run(main())
    return started, calls, end - 100.0


class MomentumTest(unittest.TestCase):
    def test_decays_per_tick(self):
        started, calls, _ = run_momentum(1000, 0)
        self.assertTrue(started)
        self.assertEqual(calls[0][2], "momentum_begin")
        self.assertAlmostEqual(calls[0][0], 1000 * 0.016)
        self.assertEqual(calls[-1], (0, 0, "momentum_end"))
        moves = calls[:-1]
        self.assertTrue(all(phase == "momentum" for _, _, phase in moves[1:]))
        for before, after in zip(moves, moves[1:]):
            self.assertAlmostEqual(after[0] / before[0], 0.998 ** 16)
        # it stops once the speed falls below 20 px/s
        self.assertGreaterEqual(moves[-1][0] / 0.016, 20)
        self.assertLess(moves[-1][0] / 0.016 * 0.998 ** 16, 20)

    def test_same_sign_and_both_axes(self):
        _, calls, _ = run_momentum(-300, 400)
        self.assertAlmostEqual(calls[0][0], -300 * 0.016)
        self.assertAlmostEqual(calls[0][1], 400 * 0.016)

    def test_slow_lift_does_not_start(self):
        started, calls, _ = run_momentum(30, 30)  # about 42 px/s
        self.assertFalse(started)
        self.assertEqual(calls, [])

    def test_speed_is_capped(self):
        _, calls, _ = run_momentum(50000, -50000)
        self.assertAlmostEqual(calls[0][0], 6000 * 0.016)
        self.assertAlmostEqual(calls[0][1], -6000 * 0.016)

    def test_ends_by_three_seconds(self):
        _, calls, elapsed = run_momentum(6000, 0)
        self.assertEqual(calls[-1][2], "momentum_end")
        self.assertLessEqual(elapsed, 3.0 + 1e-9)
        # at the top speed the decay alone takes about 2.85 s: a shorter limit cuts it
        with mock.patch.object(inertia, "MAX_TIME", 1.0):
            _, calls, elapsed = run_momentum(6000, 0)
        self.assertAlmostEqual(elapsed, 1.0)
        self.assertAlmostEqual(sum(dx for dx, _, _ in calls), sum(6000 * 0.998 ** (16 * i) * 0.016 for i in range(62))
                               + 6000 * 0.998 ** (16 * 62) * 0.008)
        self.assertEqual(calls[-1][2], "momentum_end")

    def test_stop_ends_it_with_momentum_end(self):
        _, calls, _ = run_momentum(1000, 0, stop_after=3)
        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[-1], (0, 0, "momentum_end"))

    def test_refused_scroll_is_reported_and_closed(self):
        calls, errors = [], []
        fake = FakeTime()

        def scroll(dx, dy, phase):
            calls.append(phase)
            if len(calls) == 3:
                raise OSError("refused")

        async def main():
            momentum = Momentum(scroll, clock=fake.clock, sleep=fake.sleep, on_error=errors.append)
            momentum.start(1000, 0)
            while momentum.running:
                await asyncio.sleep(0)

        asyncio.run(main())
        self.assertEqual(calls, ["momentum_begin", "momentum", "momentum", "momentum_end"])
        self.assertEqual([type(e) for e in errors], [OSError])

    def test_refused_end_is_reported_too(self):
        calls, errors = [], []
        fake = FakeTime()

        def scroll(dx, dy, phase):
            calls.append(phase)
            if len(calls) >= 2:
                raise OSError("refused")

        async def main():
            momentum = Momentum(scroll, clock=fake.clock, sleep=fake.sleep, on_error=errors.append)
            momentum.start(1000, 0)
            while momentum.running:
                await asyncio.sleep(0)

        asyncio.run(main())
        self.assertEqual(calls, ["momentum_begin", "momentum", "momentum_end"])  # tried once
        self.assertEqual(len(errors), 2)

    def test_refused_first_step_sends_no_end(self):
        calls = []

        def scroll(dx, dy, phase):
            calls.append(phase)
            raise OSError("refused")

        async def main():
            momentum = Momentum(scroll, sleep=FakeTime().sleep)
            momentum.start(1000, 0)
            while momentum.running:
                await asyncio.sleep(0)

        asyncio.run(main())
        self.assertEqual(calls, ["momentum_begin"])

    def test_refused_end_does_not_stop_a_new_start(self):
        calls, errors = [], []
        fake = FakeTime()

        def scroll(dx, dy, phase):
            calls.append(phase)
            if calls.count("momentum_end") == 1 and phase == "momentum_end":
                raise OSError("refused")

        async def main():
            momentum = Momentum(scroll, clock=fake.clock, sleep=fake.sleep, on_error=errors.append)
            momentum.start(1000, 0)
            while "momentum" not in calls:
                await asyncio.sleep(0)
            started = momentum.start(1000, 0)  # its stop of the first one is refused
            while calls.count("momentum_begin") < 2:
                await asyncio.sleep(0)
            momentum.stop()
            return started

        self.assertTrue(asyncio.run(main()))
        self.assertEqual(calls, ["momentum_begin", "momentum", "momentum_end", "momentum_begin", "momentum_end"])
        self.assertEqual([type(e) for e in errors], [OSError])

    def test_stop_when_idle_does_nothing(self):
        calls = []
        Momentum(lambda dx, dy, phase: calls.append(phase)).stop()
        self.assertEqual(calls, [])


class PhaseRecorder(base.NoOpBackend):
    def __init__(self):
        self.calls = []

    def scroll_phase(self, dx, dy, phase):
        self.calls.append((dx, dy, phase))

    def scroll(self, dx, dy):
        self.calls.append((dx, dy, "plain"))

    def phases(self):
        return [phase for _, _, phase in self.calls]


def scroll(dx=0, dy=5):
    return {"type": "scroll", "dx": dx, "dy": dy}


class ScrollOverSocketTest(unittest.TestCase):
    def setUp(self):
        self.backend = PhaseRecorder()
        base.BACKEND_CACHE = self.backend
        self.app = app = create_app(Settings(token=TOKEN), window_host=FakeHost([]))

        async def from_here(scope, receive, send):
            await app(dict(scope, client=("127.0.0.1", 50000)), receive, send)

        self.client = TestClient(from_here, base_url="http://127.0.0.1").__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def settle(self, ws):
        ws.send_json(SENTINEL)
        receive_until(ws, of_type("auth"))

    def connect(self):
        return self.client.websocket_connect(f"/ws?token={TOKEN}")

    def assert_quiet_after(self, phase):
        self.assertTrue(wait_for(lambda: phase in self.backend.phases()))
        count = len(self.backend.calls)
        time.sleep(0.1)
        self.assertEqual(len(self.backend.calls), count)
        self.assertEqual(self.backend.phases()[-1], phase)

    def test_scrolls_begin_then_change(self):
        with self.connect() as ws:
            ws.receive_json()
            ws.send_json(scroll(0, 5))
            ws.send_json(scroll(1, 6))
            self.settle(ws)
            self.assertEqual(self.backend.calls, [(0, 5, "began"), (1, 6, "changed")])

    def test_resting_fingers_end_without_momentum(self):
        with self.connect() as ws:
            ws.receive_json()
            ws.send_json(scroll())
            ws.send_json({"type": "scroll_end", "vx": 0, "vy": 0})
            self.settle(ws)
            time.sleep(0.1)
            self.assertEqual(self.backend.phases(), ["began", "ended"])

    def test_flick_ends_then_keeps_going(self):
        with self.connect() as ws:
            ws.receive_json()
            ws.send_json(scroll())
            ws.send_json({"type": "scroll_end", "vx": 800, "vy": 0})
            self.assertTrue(wait_for(lambda: self.backend.phases().count("momentum") >= 2))
            phases = self.backend.phases()
            self.assertEqual(phases[:3], ["began", "ended", "momentum_begin"])
            self.assertGreater(self.backend.calls[2][0], 0)  # same sign as the scroll
            ws.send_json({"type": "scroll_stop"})
            self.assert_quiet_after("momentum_end")

    def test_touch_stops_the_momentum(self):
        with self.connect() as ws:
            ws.receive_json()
            ws.send_json(scroll())
            ws.send_json({"type": "scroll_end", "vx": 0, "vy": 800})
            self.assertTrue(wait_for(lambda: "momentum" in self.backend.phases()))
            ws.send_json({"type": "touch", "mode": "touchpad", "dx": 1, "dy": 1})
            self.assert_quiet_after("momentum_end")

    def test_new_scroll_stops_the_momentum_and_begins_again(self):
        with self.connect() as ws:
            ws.receive_json()
            ws.send_json(scroll())
            ws.send_json({"type": "scroll_end", "vx": 0, "vy": 800})
            self.assertTrue(wait_for(lambda: "momentum" in self.backend.phases()))
            ws.send_json(scroll(0, 3))
            self.settle(ws)
            time.sleep(0.1)
            phases = self.backend.phases()
            self.assertEqual(phases[-2:], ["momentum_end", "began"])

    def test_buttons_stop_the_momentum(self):
        with self.connect() as ws:
            ws.receive_json()
            ws.send_json(scroll())
            ws.send_json({"type": "scroll_end", "vx": 0, "vy": 800})
            self.assertTrue(wait_for(lambda: "momentum" in self.backend.phases()))
            ws.send_json({"type": "buttons", "button": "left", "action": "click"})
            self.assert_quiet_after("momentum_end")

    def test_window_input_stops_the_momentum(self):
        with self.connect() as ws:
            ws.receive_json()
            ws.send_json(scroll())
            ws.send_json({"type": "scroll_end", "vx": 0, "vy": 6000})  # nearly 3 s on its own
            self.assertTrue(wait_for(lambda: "momentum" in self.backend.phases()))
            ws.send_json({"type": "win_input", "kind": "tap", "x": 0.5, "y": 0.5})
            self.assertTrue(wait_for(lambda: "momentum_end" in self.backend.phases(), timeout=0.5))
            self.assert_quiet_after("momentum_end")

    def test_screen_stops_the_momentum(self):
        with self.connect() as ws:
            ws.receive_json()
            ws.send_json(scroll())
            ws.send_json({"type": "scroll_end", "vx": 0, "vy": 6000})  # nearly 3 s on its own
            self.assertTrue(wait_for(lambda: "momentum" in self.backend.phases()))
            ws.send_json({"type": "screen", "on": False})
            self.assertTrue(wait_for(lambda: "momentum_end" in self.backend.phases(), timeout=0.5))
            self.assert_quiet_after("momentum_end")

    def test_refused_scroll_still_closes_the_phase(self):
        def refuse(dx, dy, phase):
            self.backend.calls.append((dx, dy, phase))
            if phase == "changed":
                raise OSError("refused")

        self.backend.scroll_phase = refuse
        with mock.patch.object(inertia, "SCROLL_GAP", 0.05):
            with self.assertRaises(OSError), self.connect() as ws:  # a refused event drops the socket
                ws.receive_json()
                ws.send_json(scroll())
                ws.send_json(scroll())
                self.assertTrue(wait_for(lambda: "changed" in self.backend.phases()))
            self.assertTrue(wait_for(lambda: self.backend.phases() == ["began", "changed", "ended"]))

    def test_refused_end_of_fingers_still_starts_the_momentum(self):
        def refuse(dx, dy, phase):
            self.backend.calls.append((dx, dy, phase))
            if phase == "ended":
                raise OSError("refused")

        self.backend.scroll_phase = refuse
        with self.connect() as ws:
            ws.receive_json()
            ws.send_json(scroll())
            ws.send_json({"type": "scroll_end", "vx": 0, "vy": 800})
            self.assertTrue(wait_for(lambda: "momentum_begin" in self.backend.phases()))
            ws.send_json({"type": "scroll_stop"})
            self.assert_quiet_after("momentum_end")

    def test_disconnect_mid_scroll_ends_the_phase(self):
        with self.connect() as ws:
            ws.receive_json()
            ws.send_json(scroll())
            self.settle(ws)
        self.assertTrue(wait_for(lambda: self.backend.phases() == ["began", "ended"]))

    def test_disconnect_mid_momentum_ends_it(self):
        with self.connect() as ws:
            ws.receive_json()
            ws.send_json(scroll())
            ws.send_json({"type": "scroll_end", "vx": 3000, "vy": 0})
            self.assertTrue(wait_for(lambda: "momentum" in self.backend.phases()))
        self.assert_quiet_after("momentum_end")

    def test_losing_control_stops_the_momentum(self):
        with self.connect() as ws, self.connect() as other:
            ws.receive_json()
            other_config = other.receive_json()
            ws.send_json(scroll())
            ws.send_json({"type": "scroll_end", "vx": 3000, "vy": 0})
            self.assertTrue(wait_for(lambda: "momentum" in self.backend.phases()))
            res = self.client.post("/api/active", json={"client_id": other_config["client_id"]})
            self.assertEqual(res.status_code, 200)
            self.assert_quiet_after("momentum_end")

    def test_losing_control_mid_scroll_ends_the_phase(self):
        with self.connect() as ws, self.connect() as other:
            ws.receive_json()
            other_config = other.receive_json()
            ws.send_json(scroll())
            self.settle(ws)
            res = self.client.post("/api/active", json={"client_id": other_config["client_id"]})
            self.assertEqual(res.status_code, 200)
            self.assertEqual(self.backend.phases(), ["began", "ended"])

    def test_refused_end_still_releases_the_button(self):
        def refuse(dx, dy, phase):
            self.backend.calls.append((dx, dy, phase))
            if phase == "ended":
                raise OSError("refused")

        self.backend.scroll_phase = refuse
        ups = []
        self.backend.mouse_up = lambda button="left": ups.append(button)
        with self.connect() as ws, self.connect() as other:
            ws.receive_json()
            other_config = other.receive_json()
            ws.send_json({"type": "buttons", "button": "left", "action": "down"})
            ws.send_json(scroll())
            self.settle(ws)
            res = self.client.post("/api/active", json={"client_id": other_config["client_id"]})
            self.assertEqual(res.status_code, 200)
            self.assertEqual(self.backend.phases(), ["began", "ended"])
            self.assertEqual(ups, ["left"])

    def shut_down(self):
        for handler in self.app.router.on_shutdown:
            self.client.portal.call(handler)

    def test_shutdown_ends_the_phase(self):
        with self.connect() as ws:
            ws.receive_json()
            ws.send_json(scroll())
            self.settle(ws)
            self.shut_down()
            self.assertEqual(self.backend.phases(), ["began", "ended"])

    def test_shutdown_stops_the_momentum(self):
        with self.connect() as ws:
            ws.receive_json()
            ws.send_json(scroll())
            ws.send_json({"type": "scroll_end", "vx": 3000, "vy": 0})
            self.assertTrue(wait_for(lambda: "momentum" in self.backend.phases()))
            self.shut_down()
            self.assert_quiet_after("momentum_end")

    def test_not_in_control_does_nothing(self):
        with self.connect() as ws, self.connect() as other:
            ws.receive_json()
            other_config = other.receive_json()
            self.assertFalse(other_config["active"])
            other.send_json(scroll())
            other.send_json({"type": "scroll_end", "vx": 800, "vy": 0})
            other.send_json({"type": "scroll_stop"})
            self.settle(other)
            time.sleep(0.1)
            self.assertEqual(self.backend.calls, [])

    def test_a_pause_closes_the_phase(self):
        with mock.patch.object(inertia, "SCROLL_GAP", 0.05):
            with self.connect() as ws:
                ws.receive_json()
                ws.send_json(scroll())
                self.assertTrue(wait_for(lambda: self.backend.phases() == ["began", "ended"]))
                ws.send_json(scroll())
                self.settle(ws)
                self.assertEqual(self.backend.phases(), ["began", "ended", "began"])

    def test_scroll_end_without_a_scroll_only_starts_momentum(self):
        with self.connect() as ws:
            ws.receive_json()
            ws.send_json({"type": "scroll_end", "vx": 0, "vy": 0})
            self.settle(ws)
            self.assertEqual(self.backend.calls, [])


class DefaultPhaseTest(unittest.TestCase):
    def test_base_scroll_phase_scrolls(self):
        class Plain(base.NoOpBackend):
            def __init__(self):
                self.scrolls = []

            def scroll(self, dx, dy):
                self.scrolls.append((dx, dy))

        plain = Plain()
        plain.scroll_phase(3, -4, "changed")
        self.assertEqual(plain.scrolls, [(3, -4)])


@unittest.skipUnless(Quartz, "needs macOS")
class MacPhaseTest(unittest.TestCase):
    def posted(self, steps):
        events = []

        def read(tap, ev):
            field = lambda name: Quartz.CGEventGetIntegerValueField(ev, getattr(Quartz, name))
            events.append((field("kCGScrollWheelEventIsContinuous"), field("kCGScrollWheelEventScrollPhase"),
                           field("kCGScrollWheelEventMomentumPhase"),
                           field("kCGScrollWheelEventDeltaAxis1")))

        with mock.patch.object(Quartz, "CGEventPost", read):
            mac = MacOSBackend()
            for dx, dy, phase in steps:
                mac.scroll_phase(dx, dy, phase)
        return events

    def test_finger_phases(self):
        events = self.posted([(0, 5, "began"), (0, 5, "changed"), (0, 0, "ended")])
        self.assertEqual([e[:3] for e in events], [(1, 1, 0), (1, 2, 0), (1, 4, 0)])

    def test_momentum_phases(self):
        events = self.posted([(0, 5, "momentum_begin"), (0, 5, "momentum"), (0, 0, "momentum_end")])
        self.assertEqual([e[:3] for e in events], [(1, 0, 1), (1, 0, 2), (1, 0, 3)])

    def test_fractions_add_up(self):
        events = self.posted([(0, 0.4, "momentum")] * 5)
        self.assertEqual(sum(e[3] for e in events), -2)  # dy positive goes up: the wheel delta is -dy
