"""The pure parts of the Mac window host: they run anywhere, without Quartz."""
import sys
import unittest

from touchbridge.app.windowview.base import View, WindowInfo, crop_rect
from touchbridge.app.windowview.mac import (focused_pid, in_front, is_on_screen, normal_windows,
                                            parse_ls_pid, ready, screen_info, wants_best)


def win(wid, pid, layer=0, app="Safari", title="Home", w=800, h=600, x=0, y=0):
    return {"kCGWindowNumber": wid, "kCGWindowOwnerPID": pid, "kCGWindowLayer": layer,
            "kCGWindowOwnerName": app, "kCGWindowName": title,
            "kCGWindowBounds": {"X": x, "Y": y, "Width": w, "Height": h}}


class InFrontTest(unittest.TestCase):
    def test_in_front_rule(self):
        target = win(5, 100)
        # the window is first
        self.assertTrue(in_front([target, win(6, 200)], 5, 100))
        # a menu of the same app above it
        self.assertTrue(in_front([win(9, 100, layer=101), target], 5, 100))
        # a normal window of the same app above it
        self.assertTrue(in_front([win(7, 100), target], 5, 100))
        # a normal window of another app above it
        self.assertFalse(in_front([win(8, 200), target], 5, 100))
        # the Dock (another app, level 20) above it
        self.assertTrue(in_front([win(3, 300, layer=20, app="Dock"), target], 5, 100))
        # the window is not there
        self.assertFalse(in_front([win(6, 100), win(8, 200)], 5, 100))
        self.assertFalse(in_front([], 5, 100))


class CropRectTest(unittest.TestCase):
    def test_crop_rect(self):
        self.assertEqual(crop_rect(View(0.25, 0.5, 0.5, 0.5), 3360, 2040), (840, 1020, 1680, 1020))

    def test_crop_rect_never_empty(self):
        self.assertEqual(crop_rect(View(0, 0, 0.0001, 0.0001), 100, 100), (0, 0, 1, 1))


class NormalWindowsTest(unittest.TestCase):
    def test_list_entry_names(self):
        infos = [
            win(1, 100, app="Finder", title=""),
            win(2, 100, title="x" * 200),
            win(3, 100, title="Ciao \U0001F600"),
            win(4, 100, w=150, h=100),
        ]
        got = normal_windows(infos)
        self.assertEqual([w.id for w in got], [1, 2, 3])
        self.assertEqual(got[0].label(), "Finder")
        self.assertEqual(len(got[1].label()), 120)
        self.assertEqual(got[2].label(), "Ciao \U0001F600")

    def test_keeps_order_and_fields(self):
        infos = [win(9, 300, app="Notes", title="B", x=10, y=20, w=400, h=300), win(2, 100, title="A")]
        got = normal_windows(infos)
        self.assertEqual([w.id for w in got], [9, 2])
        w = got[0]
        self.assertEqual((w.pid, w.app, w.title, w.x, w.y, w.w, w.h), (300, "Notes", "B", 10, 20, 400, 300))

    def test_excludes_other_levels_small_and_ownerless(self):
        infos = [
            win(1, 100, layer=25),        # menu bar item
            win(2, 100, w=199, h=600),    # too narrow
            win(3, 100, w=800, h=149),    # too short
            win(4, 100, app=""),          # no owner
            win(5, 100, w=200, h=150),    # just big enough
        ]
        self.assertEqual([w.id for w in normal_windows(infos)], [5])

    def test_missing_keys_are_tolerated(self):
        info = win(1, 100)
        del info["kCGWindowName"]
        del info["kCGWindowLayer"]
        self.assertEqual(normal_windows([info]), [])  # unknown level: not a normal window
        info["kCGWindowLayer"] = 0
        self.assertEqual(normal_windows([info])[0].title, "")


class ReadyTest(unittest.TestCase):
    def test_needs_front_and_keyboard_focus(self):
        target = win(5, 100)
        self.assertTrue(ready([target], 5, 100, 100))
        # first among normal windows, but another app (Finder after a desktop click) has the keys
        self.assertFalse(ready([target], 5, 100, 732))
        # focus unknown (no Accessibility, or the query failed)
        self.assertFalse(ready([target], 5, 100, None))
        # focused, but another app's window covers it
        self.assertFalse(ready([win(8, 200), target], 5, 100, 100))


class FocusedPidTest(unittest.TestCase):
    def test_accessibility_answer_wins(self):
        asked = []
        self.assertEqual(focused_pid(lambda: 707, lambda: asked.append(1) or 41890), 707)
        self.assertEqual(asked, [])  # the system is not asked when Accessibility answers

    def test_electron_app_that_does_not_answer_falls_back_to_the_system(self):
        # Claude (Electron) in front: AX gives -25204 / -25212, lsappinfo knows the pid
        self.assertEqual(focused_pid(lambda: None, lambda: 41890), 41890)

    def test_unknown_when_neither_answers(self):
        self.assertIsNone(focused_pid(lambda: None, lambda: None))

    def test_parse_lsappinfo(self):
        self.assertEqual(parse_ls_pid('"pid"=41890\n'), 41890)
        self.assertIsNone(parse_ls_pid(''))
        self.assertIsNone(parse_ls_pid('"pid"=[ NULL ]'))


class OnScreenTest(unittest.TestCase):
    def test_hidden_window_counts_as_gone(self):
        shown = dict(win(5, 100), kCGWindowIsOnscreen=True)
        self.assertTrue(is_on_screen(shown))
        # minimized to the Dock or on another Space
        self.assertFalse(is_on_screen(dict(win(5, 100), kCGWindowIsOnscreen=False)))
        self.assertFalse(is_on_screen(win(5, 100)))  # key missing: not on screen


class BestResolutionTest(unittest.TestCase):
    def test_best_only_when_zoomed_or_window_narrower_than_asked(self):
        self.assertFalse(wants_best(View(), 1680, 1024))
        self.assertFalse(wants_best(View(), 1680, 1600))
        self.assertTrue(wants_best(View(), 1200, 1600))
        self.assertTrue(wants_best(View(0, 0, 0.5, 0.5), 1680, 1024))


def _rss_kb() -> int:
    import os
    import subprocess
    return int(subprocess.run(["ps", "-o", "rss=", "-p", str(os.getpid())],
                              capture_output=True, text=True).stdout.strip())


@unittest.skipUnless(sys.platform == "darwin", "needs macOS")
class MacHostImportTest(unittest.TestCase):
    def test_host_is_supported(self):
        from touchbridge.app.windowview.mac import MacWindowHost
        self.assertTrue(MacWindowHost().supported())

    def test_encoding_on_a_worker_thread_does_not_leak(self):
        """Encodes a synthetic noisy image (no screen capture) many times on one long-lived
        worker thread, as asyncio.to_thread does: without autorelease pools every JPEG buffer
        stays alive until the thread exits."""
        import os
        from concurrent.futures import ThreadPoolExecutor

        import Quartz as Q
        from Foundation import NSData

        from touchbridge.app.windowview.mac import MacWindowHost

        w, h = 1024, 640
        noise = os.urandom(w * h * 4)
        provider = Q.CGDataProviderCreateWithCFData(NSData.dataWithBytes_length_(noise, len(noise)))
        img = Q.CGImageCreate(w, h, 8, 32, w * 4, Q.CGColorSpaceCreateDeviceRGB(),
                              Q.kCGImageAlphaNoneSkipFirst | Q.kCGBitmapByteOrder32Little,
                              provider, None, False, Q.kCGRenderingIntentDefault)
        host = MacWindowHost()

        def work(n):
            size = 0
            for _ in range(n):
                size = len(host.encode(img, w, h, w)[0])
            return size

        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(work, 20).result()  # warm up caches and the thread
            before = _rss_kb()
            size = pool.submit(work, 300).result()
            grown = _rss_kb() - before
        self.assertGreater(size, 100_000)  # big enough that a leak would show
        self.assertLess(grown, 60_000, "RSS grew by %d KB" % grown)

    def test_snapshot_and_thumbnail_of_a_listed_window(self):
        """Reads one listed window (no mouse, no clicks): a grey snapshot SNAP_W wide and a JPEG thumbnail."""
        from touchbridge.app.windowview.base import Frame
        from touchbridge.app.windowview.mac import MacWindowHost

        host = MacWindowHost()
        if not host.permitted():
            self.skipTest("no Screen Recording permission")
        wins = host.list()
        if not wins:
            self.skipTest("no window on screen")
        # take the first window still there when asked: short-lived windows come and go
        wid, snap = None, None
        for win in wins:
            snap = host.snapshot(win.id)
            if snap is not None or host.info(win.id) is not None:
                wid = win.id
                break
        self.assertIsNotNone(wid, "every listed window went away")
        self.assertIsNotNone(snap)
        pixels, w, h = snap
        self.assertIsInstance(pixels, bytes)
        self.assertEqual(w, 160)
        self.assertGreater(h, 0)
        self.assertEqual(len(pixels), 160 * h)
        th = host.thumbnail(wid, 200)
        if th is None and host.info(wid) is None:
            self.skipTest("the window went away")
        self.assertIsInstance(th, Frame)
        self.assertLessEqual(th.width, 200)
        self.assertTrue(th.jpeg.startswith(b"\xff\xd8"))
        self.assertIsNone(host.snapshot(999999999))
        self.assertIsNone(host.thumbnail(999999999, 200))


class ScreenInfoTest(unittest.TestCase):
    def test_screen_info_from_display_bounds(self):
        self.assertEqual(screen_info((0, 0, 1512, 982)), WindowInfo(0, 0, "Schermo", "", 0, 0, 1512, 982))


if __name__ == "__main__":
    unittest.main()
