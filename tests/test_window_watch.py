"""The change rule of the tab watcher: pure, runs anywhere."""
import asyncio
import unittest

from touchbridge.app.windowview.watch import (PIXEL_DELTA, PIXELS_CHANGED, SNAP_W, WATCH_PERIOD,
                                              changed)


def snap(px=0, w=160, h=100, changes=()):
    b = bytearray([px] * (w * h))
    for i, v in changes:
        b[i] = v
    return (bytes(b), w, h)


class ConstantsTest(unittest.TestCase):
    def test_values(self):
        self.assertEqual((SNAP_W, PIXEL_DELTA, PIXELS_CHANGED, WATCH_PERIOD), (160, 24, 8, 2.0))


class ChangedTest(unittest.TestCase):
    def test_cursor_blink_is_not_a_change(self):
        # measured: a blinking cursor moves up to 39 pixels by 8..24 levels, none by more
        self.assertFalse(changed(snap(), snap(changes=[(i, 20) for i in range(39)])))

    def test_seven_strong_pixels_are_not_enough(self):
        self.assertFalse(changed(snap(), snap(changes=[(i, 200) for i in range(7)])))

    def test_new_line_of_text_is_a_change(self):
        self.assertTrue(changed(snap(), snap(changes=[(i, 200) for i in range(8)])))

    def test_resize_is_a_change(self):
        self.assertTrue(changed(snap(), snap(h=101)))

    def test_width_change_is_a_change(self):
        self.assertTrue(changed(snap(), snap(w=161)))

    def test_exactly_the_delta_does_not_count(self):
        self.assertFalse(changed(snap(), snap(changes=[(i, PIXEL_DELTA) for i in range(50)])))
        self.assertTrue(changed(snap(), snap(changes=[(i, PIXEL_DELTA + 1) for i in range(8)])))

    def test_darker_counts_like_lighter(self):
        self.assertTrue(changed(snap(200), snap(200, changes=[(i, 0) for i in range(8)])))


class FakeHostSnapshotTest(unittest.TestCase):
    def test_fake_snapshots_and_thumbnails(self):
        from tests.fake_window_host import FakeHost
        from touchbridge.app.windowview.base import Frame, WindowInfo
        host = FakeHost([WindowInfo(1, 10, "Notes", "A", 0, 0, 800, 600)])
        self.assertEqual(host.snapshot(1), (bytes(160 * 100), 160, 100))
        host.snaps[1] = snap(7)
        self.assertEqual(host.snapshot(1), snap(7))
        self.assertIsNone(host.snapshot(2))
        self.assertEqual(host.thumbnail(1, 200), Frame(b"th1", 120, 80, b""))
        self.assertIsNone(host.thumbnail(2, 200))
        self.assertEqual(host.calls, [("snapshot", 1), ("snapshot", 1), ("snapshot", 2),
                                      ("thumbnail", 1, 200), ("thumbnail", 2, 200)])


def win(id, title="T"):
    from touchbridge.app.windowview.base import WindowInfo
    return WindowInfo(id, 10 + id, "App%d" % id, title, 0, 0, 800, 600)


class Rig:
    """A TabWatcher on a FakeHost with windows 1, 2, 3, a recording sleep and a sent list."""

    def __init__(self, host=None, **kw):
        from tests.fake_window_host import FakeHost
        from touchbridge.app.windowview.watch import TabWatcher
        self.host = host or FakeHost([win(1), win(2), win(3)])
        self.sent, self.sleeps, self.logs = [], [], []

        async def send_json(m):
            self.sent.append(m)

        async def sleep(d):
            self.sleeps.append(d)
            await asyncio.sleep(0)

        self.watcher = TabWatcher(self.host, send_json, sleep=sleep, log=self.logs.append, **kw)
        self.task = None

    def start(self):
        self.task = asyncio.get_running_loop().create_task(self.watcher.run())

    async def rounds(self, n):
        target = len(self.sleeps) + n
        deadline = asyncio.get_running_loop().time() + 5
        while len(self.sleeps) < target:
            if asyncio.get_running_loop().time() > deadline:
                raise AssertionError("watcher stalled after %d rounds" % len(self.sleeps))
            await asyncio.sleep(0.001)

    def marks(self, state, id=None):
        return [m for m in self.sent
                if m["type"] == "win_mark" and m["state"] == state and (id is None or m["id"] == id)]

    def snapshots(self, id):
        return [c for c in self.host.calls if c == ("snapshot", id)]

    async def stop(self):
        await self.watcher.close()


class TabWatcherTest(unittest.IsolatedAsyncioTestCase):
    async def test_first_round_sends_titles_and_takes_references(self):
        r = Rig()
        r.watcher.set_tabs([1, 2], 1)
        r.start()
        await r.rounds(2)
        self.assertEqual(r.marks("title"), [
            {"type": "win_mark", "id": 1, "state": "title", "app": "App1", "title": "T"},
            {"type": "win_mark", "id": 2, "state": "title", "app": "App2", "title": "T"}])
        self.assertIn(("snapshot", 2), r.host.calls)
        self.assertNotIn(("snapshot", 1), r.host.calls)
        self.assertEqual(r.marks("changed"), [])
        await r.stop()

    async def test_change_over_threshold_marks_once(self):
        r = Rig()
        r.watcher.set_tabs([1, 2], 1)
        r.start()
        await r.rounds(2)
        r.host.snaps[2] = snap(changes=[(i, 200) for i in range(8)])
        await r.rounds(5)
        self.assertEqual(r.marks("changed"), [{"type": "win_mark", "id": 2, "state": "changed"}])
        n = len(r.snapshots(2))
        await r.rounds(3)
        self.assertEqual(len(r.snapshots(2)), n)  # marked: not looked at any more
        await r.stop()

    async def test_cursor_blink_does_not_mark(self):
        r = Rig()
        r.watcher.set_tabs([1, 2], 1)
        r.start()
        await r.rounds(2)
        r.host.snaps[2] = snap(changes=[(i, 20) for i in range(39)])
        await r.rounds(5)
        self.assertGreaterEqual(len(r.snapshots(2)), 3)
        self.assertEqual(r.marks("changed"), [])
        await r.stop()

    async def test_leaving_a_tab_takes_a_new_reference(self):
        r = Rig()
        r.watcher.set_tabs([1, 2], 1)
        r.start()
        await r.rounds(2)
        r.host.snaps[2] = snap(changes=[(i, 200) for i in range(8)])
        await r.rounds(3)
        self.assertEqual(len(r.marks("changed", 2)), 1)
        r.watcher.set_tabs([1, 2], 2)
        await r.rounds(2)
        r.watcher.set_tabs([1, 2], 1)
        n = len(r.snapshots(2))
        await r.rounds(4)
        self.assertGreater(len(r.snapshots(2)), n)
        self.assertEqual(len(r.marks("changed", 2)), 1)  # new reference, not compared
        r.host.snaps[2] = snap(changes=[(i, 200) for i in range(100, 108)])
        await r.rounds(4)
        self.assertEqual(len(r.marks("changed", 2)), 2)
        await r.stop()

    async def test_active_tab_is_never_snapshotted(self):
        r = Rig()
        r.watcher.set_tabs([1, 2, 3], 2)
        r.start()
        await r.rounds(6)
        self.assertEqual(r.snapshots(2), [])
        self.assertTrue(r.snapshots(1) and r.snapshots(3))
        await r.stop()

    async def test_gone_and_back(self):
        r = Rig()
        r.watcher.set_tabs([1, 2], 1)
        r.start()
        await r.rounds(2)
        w2 = r.host.windows.pop(1)
        await r.rounds(2)
        self.assertEqual(r.marks("gone"), [{"type": "win_mark", "id": 2, "state": "gone"}])
        n = len(r.snapshots(2))
        await r.rounds(4)
        self.assertEqual(len(r.snapshots(2)), n)
        self.assertEqual(len(r.marks("gone")), 1)
        r.host.snaps[2] = snap(changes=[(i, 200) for i in range(8)])
        r.host.windows.insert(1, w2)
        await r.rounds(3)
        self.assertEqual(r.marks("back"), [{"type": "win_mark", "id": 2, "state": "back"}])
        self.assertGreater(len(r.snapshots(2)), n)
        self.assertEqual(r.marks("changed"), [])  # the first look after coming back is a reference
        await r.stop()

    async def test_tab_never_listed_is_only_checked_for_presence(self):
        r = Rig()
        r.watcher.set_tabs([1, 9], 1)
        r.start()
        await r.rounds(4)
        self.assertEqual(r.marks("gone"), [{"type": "win_mark", "id": 9, "state": "gone"}])
        self.assertEqual(r.snapshots(9), [])
        await r.stop()

    async def test_title_change_is_sent(self):
        r = Rig()
        r.watcher.set_tabs([1, 2], 1)
        r.start()
        await r.rounds(2)
        r.host.windows[0] = win(1, "make test")
        await r.rounds(3)
        self.assertEqual(r.marks("title", 1), [
            {"type": "win_mark", "id": 1, "state": "title", "app": "App1", "title": "T"},
            {"type": "win_mark", "id": 1, "state": "title", "app": "App1", "title": "make test"}])
        self.assertEqual(len(r.marks("title", 2)), 1)
        await r.stop()

    async def test_period_spread_over_hidden_tabs(self):
        r = Rig()
        r.watcher.set_tabs([1, 2, 3], 1)
        r.start()
        await r.rounds(4)
        self.assertEqual(r.sleeps[:4], [1.0] * 4)
        await r.stop()
        r = Rig()
        r.watcher.set_tabs([1, 2], 1)
        r.start()
        await r.rounds(4)
        self.assertEqual(r.sleeps[:4], [2.0] * 4)
        await r.stop()

    async def test_set_tabs_wakes_the_loop(self):
        from tests.fake_window_host import FakeHost
        from touchbridge.app.windowview.watch import TabWatcher
        sent = []

        async def send_json(m):
            sent.append(m)

        w = TabWatcher(FakeHost([win(1), win(2)]), send_json, period=60.0)
        task = asyncio.get_running_loop().create_task(w.run())
        await asyncio.sleep(0.05)
        w.set_tabs([1, 2], 1)
        for _ in range(500):
            if sent:
                break
            await asyncio.sleep(0.01)
        self.assertTrue(sent)
        await w.close()
        self.assertTrue(task.done())

    async def test_close_ends_run(self):
        r = Rig()
        r.watcher.set_tabs([1, 2], 1)
        r.start()
        await r.rounds(2)
        await r.watcher.close()
        self.assertTrue(r.task.done())
        await r.watcher.close()  # idempotent
        n = len(r.sleeps)
        await asyncio.sleep(0.02)
        self.assertEqual(len(r.sleeps), n)

    async def test_close_before_run(self):
        r = Rig()
        await r.watcher.close()
        await asyncio.wait_for(r.watcher.run(), 1)  # returns at once

    async def test_host_error_is_logged_by_type_only(self):
        from tests.fake_window_host import FakeHost

        class Broken(FakeHost):
            def list(self):
                raise RuntimeError("Terminale secret")

        r = Rig(Broken([win(1), win(2)]))
        r.watcher.set_tabs([1, 2], 1)
        r.start()
        await r.rounds(3)
        self.assertFalse(r.task.done())
        self.assertTrue(r.logs)
        self.assertTrue(all("RuntimeError" in l for l in r.logs))
        self.assertFalse(any("secret" in l for l in r.logs))
        await r.stop()

    async def test_snapshot_error_is_logged_and_run_goes_on(self):
        from tests.fake_window_host import FakeHost

        class Broken(FakeHost):
            def snapshot(self, id):
                raise OSError("secret")

        r = Rig(Broken([win(1), win(2)]))
        r.watcher.set_tabs([1, 2], 1)
        r.start()
        await r.rounds(3)
        self.assertFalse(r.task.done())
        self.assertTrue(any("OSError" in l for l in r.logs))
        self.assertFalse(any("secret" in l for l in r.logs))
        await r.stop()


class TabWatcherFixRound1Test(unittest.IsolatedAsyncioTestCase):
    async def test_tab_added_during_a_send_is_not_snapshotted_before_listing(self):
        r = Rig()
        orig = r.watcher._send_json

        async def send_json(m):
            await orig(m)
            if len(r.sent) == 1:
                r.watcher.set_tabs([1, 9], 1)  # 9 arrives while the round is sending

        r.watcher._send_json = send_json
        r.watcher.set_tabs([1, 2], 1)
        r.start()
        await r.rounds(4)
        self.assertEqual(r.snapshots(9), [])
        self.assertEqual(r.marks("gone", 9), [{"type": "win_mark", "id": 9, "state": "gone"}])
        await r.stop()

    async def test_tab_without_reference_does_not_starve_the_others(self):
        from tests.fake_window_host import FakeHost

        class NoSnap2(FakeHost):
            def snapshot(self, id):
                s = super().snapshot(id)
                return None if id == 2 else s

        r = Rig(NoSnap2([win(1), win(2), win(3)]))
        r.watcher.set_tabs([1, 2, 3], 1)
        r.start()
        await r.rounds(4)
        self.assertTrue(r.snapshots(3))
        r.host.snaps[3] = snap(changes=[(i, 200) for i in range(8)])
        await r.rounds(6)
        self.assertEqual(r.marks("changed"), [{"type": "win_mark", "id": 3, "state": "changed"}])
        await r.stop()

    async def test_send_failure_is_logged_by_type_and_ends_run(self):
        r = Rig()

        async def send_json(m):
            raise ConnectionError("secret")

        r.watcher._send_json = send_json
        r.watcher.set_tabs([1, 2], 1)
        r.start()
        await asyncio.wait_for(r.task, 2)
        self.assertTrue(any("ConnectionError" in l for l in r.logs))
        self.assertFalse(any("secret" in l for l in r.logs))

    async def test_changed_mark_survives_gone_and_back(self):
        r = Rig()
        r.watcher.set_tabs([1, 2], 1)
        r.start()
        await r.rounds(2)
        r.host.snaps[2] = snap(changes=[(i, 200) for i in range(8)])
        await r.rounds(3)
        self.assertEqual(len(r.marks("changed", 2)), 1)
        w2 = r.host.windows.pop(1)
        await r.rounds(2)
        r.host.windows.insert(1, w2)
        await r.rounds(2)
        self.assertEqual(len(r.marks("back", 2)), 1)
        r.host.snaps[2] = snap(changes=[(i, 200) for i in range(100, 108)])
        await r.rounds(4)
        self.assertEqual(len(r.marks("changed", 2)), 1)  # still marked: not looked at again
        await r.stop()

    async def test_tab_just_left_gets_its_reference_first(self):
        from tests.fake_window_host import FakeHost
        r = Rig(FakeHost([win(i) for i in range(1, 7)]))
        r.watcher.set_tabs([1, 2, 3, 4, 5, 6], 1)
        mark = []
        orig_sleep = r.watcher._sleep_fn

        async def sleep(d):
            # once every reference is taken and the turn has just looked at 3, leave tab 1
            if not mark and len(r.sleeps) >= 8 and r.watcher._last == 3:
                mark.append(len(r.host.calls))
                r.watcher.set_tabs([1, 2, 3, 4, 5, 6], 2)
            await orig_sleep(d)

        r.watcher._sleep_fn = sleep
        r.start()
        deadline = asyncio.get_running_loop().time() + 5
        while not mark:
            self.assertLess(asyncio.get_running_loop().time(), deadline, "never reached tab 3")
            await asyncio.sleep(0.001)
        await r.rounds(2)
        after = [c for c in r.host.calls[mark[0]:] if c[0] == "snapshot"]
        self.assertEqual(after[0], ("snapshot", 1))
        await r.stop()


if __name__ == "__main__":
    unittest.main()
