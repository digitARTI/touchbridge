"""Tabs and thumbnails over the socket: the watcher, its stops, and the access rules."""
import contextlib
import io
import struct
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from tests.fake_window_host import FakeHost
from tests.test_token_exposure import TOKEN
from tests.test_window_input import Recorder
from tests.test_windows_access import (
    SENTINEL, is_frame, json_of, of_type, receive, receive_until, wait_for)
from touchbridge.app.config import Settings
from touchbridge.app.input import base
from touchbridge.app.main import create_app
from touchbridge.app.windowview.base import WindowInfo
from touchbridge.app.windowview.watch import TabWatcher

TITLE = "Banca segreta"
OTHER = "Diario privato"


def fast_watcher(*args, **kwargs):
    return TabWatcher(*args, period=0.2, **kwargs)


def is_thumb(msg):
    return msg.get("bytes") is not None and msg["bytes"][:4] == b"\0\0\0\0"


def is_mark(state, id=None):
    def match(msg):
        m = json_of(msg) or {}
        return m.get("type") == "win_mark" and m.get("state") == state and (id is None or m.get("id") == id)
    return match


class WindowTabsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "settings.json"
        self.host = FakeHost([WindowInfo(5, 10, "Safari", TITLE, 0, 0, 800, 600),
                              WindowInfo(9, 11, "Note", OTHER, 0, 0, 800, 600)])
        self.backend = Recorder()
        patcher = mock.patch("touchbridge.app.main.TabWatcher", fast_watcher)
        patcher.start()
        self.addCleanup(patcher.stop)

    def client(self, on=True, **settings):
        base.BACKEND_CACHE = self.backend
        app = create_app(Settings(token=TOKEN, settings_file=self.file, **settings),
                         window_host=self.host)

        async def from_here(scope, receive, send):
            await app(dict(scope, client=("127.0.0.1", 50000)), receive, send)

        client = TestClient(from_here, base_url="http://127.0.0.1").__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        if on:
            self.assertEqual(client.post("/api/windows", json={"enabled": True}).status_code, 200)
        return client

    def count(self, kind):
        return sum(1 for c in self.host.calls if c[0] == kind)

    def settle(self, kinds=("snapshot", "thumbnail"), quiet=0.5, limit=5.0):
        """Wait until the counts stop growing for `quiet` seconds (at most `limit`)."""
        end = time.monotonic() + limit
        before = [self.count(k) for k in kinds]
        while time.monotonic() < end:
            time.sleep(quiet)
            now = [self.count(k) for k in kinds]
            if now == before:
                return
            before = now
        self.fail("snapshots and thumbnails never stopped")

    def assert_still(self, kinds=("snapshot", "thumbnail"), wait=0.6):
        before = [self.count(k) for k in kinds]
        time.sleep(wait)
        self.assertEqual([self.count(k) for k in kinds], before)

    def assert_quiet(self, ws, wait=0.6):
        """Nothing about windows reaches the device any more."""
        ws.send_json(SENTINEL)
        receive_until(ws, of_type("auth"))  # whatever was already on its way
        time.sleep(wait)
        ws.send_json(SENTINEL)
        while True:
            msg = receive(ws)
            if of_type("auth")(msg):
                return
            self.assertIsNone(msg.get("bytes"), "a frame or thumbnail arrived")
            self.assertNotEqual((json_of(msg) or {}).get("type"), "win_mark")

    def watch(self, ws, ids=(5, 9), active=None):
        ws.send_json({"type": "win_tabs", "ids": list(ids), "active": active})

    def many_windows(self, n=10):
        self.host.windows = [WindowInfo(100 + i, 10, "App", "w%d" % i, 0, 0, 800, 600) for i in range(n)]

    # thumbnails

    def test_list_with_thumbs_sends_one_per_window_in_order(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            ws.send_json({"type": "win_list", "thumbs": 200})
            listing = json_of(receive_until(ws, of_type("win_list")))
            self.assertEqual([w["id"] for w in listing["windows"]], [5, 9])
            first, second = receive(ws), receive(ws)
            self.assertEqual(struct.unpack(">IHHHI", first["bytes"][:14]), (0, 120, 80, 0, 5))
            self.assertEqual(first["bytes"][14:], b"th5")
            self.assertEqual(struct.unpack(">IHHHI", second["bytes"][:14]), (0, 120, 80, 0, 9))
            self.assertIn(("thumbnail", 5, 200), self.host.calls)

    def test_list_without_thumbs_sends_none(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            ws.send_json({"type": "win_list"})
            receive_until(ws, of_type("win_list"))
            ws.send_json({"type": "win_list", "thumbs": 0})
            receive_until(ws, of_type("win_list"))
            self.assert_quiet(ws, wait=0.2)
            self.assertEqual(self.count("thumbnail"), 0)

    def test_bad_thumbs_width_is_ignored(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            ws.send_json({"type": "win_list", "thumbs": 50})
            ws.send_json(SENTINEL)
            self.assertTrue(of_type("auth")(receive(ws)))  # no list came before it
            self.assertEqual(self.count("thumbnail"), 0)

    def test_new_list_cancels_thumbnails(self):
        self.many_windows()
        self.host.thumb_delay = 0.3
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            ws.send_json({"type": "win_list", "thumbs": 200})
            ws.send_json({"type": "win_list"})
            receive_until(ws, of_type("win_list"))
            receive_until(ws, of_type("win_list"))
            time.sleep(1.0)
            thumbs = 0
            ws.send_json(SENTINEL)
            while True:
                msg = receive(ws)
                if of_type("auth")(msg):
                    break
                thumbs += is_thumb(msg)
            self.assertLess(thumbs, 10)
            self.assertLess(self.count("thumbnail"), 10)

    # opening

    def test_open_checks_the_current_list(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            ws.send_json({"type": "win_open", "id": 5, "maxw": 1024})  # no win_list first
            receive_until(ws, is_frame)
            self.assertEqual(self.host.captures[0][0], 5)
            ws.send_json({"type": "win_open", "id": 77, "maxw": 1024})
            error = json_of(receive_until(ws, of_type("win_error")))
            self.assertEqual(error["text"], "La finestra non è più disponibile")
            self.assertNotIn(("capture", 77), self.host.calls)

    # the watcher

    def test_tabs_start_watcher_and_marks_arrive(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.watch(ws, active=5)
            first = json_of(receive_until(ws, is_mark("title")))
            second = json_of(receive_until(ws, is_mark("title")))
            self.assertEqual({first["id"], second["id"]}, {5, 9})
            self.assertTrue(wait_for(lambda: ("snapshot", 9) in self.host.calls))
            self.assertNotIn(("snapshot", 5), self.host.calls)  # the tab in view is not watched

    def test_close_keeps_the_watcher(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            ws.send_json({"type": "win_open", "id": 5, "maxw": 1024})
            receive_until(ws, is_frame)
            self.watch(ws, active=5)
            self.assertTrue(wait_for(lambda: self.host.calls.count(("snapshot", 9)) >= 2))
            ws.send_json({"type": "win_close"})
            ws.send_json(SENTINEL)
            receive_until(ws, of_type("auth"))
            captures = len(self.host.captures)
            self.host.snaps[9] = (bytes([200]) * (160 * 100), 160, 100)
            receive_until(ws, is_mark("changed", 9))
            self.assertEqual(len(self.host.captures), captures)  # the stream did stop

    def test_watcher_that_ended_is_made_again(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.watch(ws, ids=[5])
            receive_until(ws, is_mark("title", 5))
            self.watch(ws, ids=[])
            ws.send_json(SENTINEL)
            receive_until(ws, of_type("auth"))
            self.watch(ws, ids=[9])
            receive_until(ws, is_mark("title", 9))

    def test_empty_tabs_stop_the_watcher(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.watch(ws)
            self.assertTrue(wait_for(lambda: self.count("snapshot") >= 2))
            self.watch(ws, ids=[])
            ws.send_json(SENTINEL)
            receive_until(ws, of_type("auth"))
            self.assert_still()
            self.assert_quiet(ws, wait=0.1)

    def test_empty_tabs_stop_the_thumbnails(self):
        self.many_windows()
        self.host.thumb_delay = 0.2
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            ws.send_json({"type": "win_list", "thumbs": 200})
            receive_until(ws, of_type("win_list"))
            self.watch(ws, ids=[100, 101])
            self.assertTrue(wait_for(lambda: self.count("thumbnail") >= 1))
            self.watch(ws, ids=[])  # the screen went off or the page was left
            ws.send_json(SENTINEL)
            receive_until(ws, of_type("auth"))
            self.assert_still()
            self.assert_quiet(ws, wait=0.1)
            self.assertLess(self.count("thumbnail"), 10)

    def test_one_failed_thumbnail_skips_only_that_window(self):
        class Flaky(FakeHost):
            def thumbnail(self, id, maxw):
                if id == 5:
                    raise RuntimeError("window closed mid call")
                return super().thumbnail(id, maxw)

        self.host = Flaky(self.host.windows)
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            ws.send_json({"type": "win_list", "thumbs": 200})
            receive_until(ws, of_type("win_list"))
            thumb = receive_until(ws, is_thumb)
            self.assertEqual(struct.unpack(">IHHHI", thumb["bytes"][:14])[4], 9)

    def test_losing_control_stops_watcher_and_thumbnails(self):
        self.many_windows()
        self.host.thumb_delay = 0.2
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as a, \
                client.websocket_connect(f"/ws?token={TOKEN}") as b:
            self.assertTrue(a.receive_json()["active"])
            b_id = b.receive_json()["client_id"]
            a.send_json({"type": "win_list", "thumbs": 200})
            receive_until(a, of_type("win_list"))
            self.watch(a, ids=[100, 101])
            self.assertTrue(wait_for(lambda: self.count("snapshot") >= 2 and self.count("thumbnail") >= 1))
            self.assertEqual(client.post("/api/active", json={"client_id": b_id}).status_code, 200)
            self.assert_still()
            self.assert_quiet(a, wait=0.1)
            self.assertLess(self.count("thumbnail"), 10)

    def test_switch_off_stops_watcher(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.watch(ws)
            self.assertTrue(wait_for(lambda: self.count("snapshot") >= 2))
            client.post("/api/windows", json={"enabled": False})
            self.assert_still()
            self.assert_quiet(ws, wait=0.1)

    def test_disconnect_stops_watcher(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.watch(ws)
            self.assertTrue(wait_for(lambda: self.count("snapshot") >= 2))
        self.settle()  # the cleanup runs in its own task, fire and forget
        self.assert_still()

    def test_stale_take_over_stops_the_old_watcher(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as stale:
            stale.receive_json()
            stale.send_json({"type": "hello", "device_id": "ipad"})
            self.watch(stale)
            self.assertTrue(wait_for(lambda: self.count("snapshot") >= 2))
            with client.websocket_connect(f"/ws?token={TOKEN}") as woken:
                woken.receive_json()
                woken.send_json({"type": "hello", "device_id": "ipad"})
                self.assertTrue(json_of(receive_until(woken, of_type("config")))["active"])
                self.settle()
                self.assert_still()  # the old socket is still open, its watcher is not

    def test_forget_stops_watcher(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            ws.send_json({"type": "remember"})
            receive_until(ws, of_type("remember"))
            self.watch(ws)
            self.assertTrue(wait_for(lambda: self.count("snapshot") >= 2))
            device = client.get("/api/devices").json()["devices"][0]["id"]
            self.assertEqual(client.post("/api/devices/forget", json={"id": device}).status_code, 200)
            self.assert_still()
            self.assert_quiet(ws, wait=0.1)

    def test_tabs_need_pairing_control_and_switch(self):
        # not paired
        client = self.client()
        with client.websocket_connect("/ws") as ws:
            self.assertFalse(ws.receive_json()["paired"])
            self.watch(ws)
            self.assert_quiet(ws, wait=0.4)
        # not in control
        with client.websocket_connect(f"/ws?token={TOKEN}") as a, \
                client.websocket_connect(f"/ws?token={TOKEN}") as b:
            self.assertTrue(a.receive_json()["active"])
            self.assertFalse(b.receive_json()["active"])
            self.watch(b)
            self.assert_quiet(b, wait=0.4)
        # switch off
        client.post("/api/windows", json={"enabled": False})
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.watch(ws)
            self.assert_quiet(ws, wait=0.4)
        self.assertEqual(self.count("snapshot"), 0)
        self.assertEqual(self.count("list"), 0)

    def test_log_has_no_titles(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            client = self.client(debug=True)
            with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
                ws.receive_json()
                ws.send_json({"type": "win_list", "thumbs": 200})
                receive_until(ws, is_thumb)
                self.watch(ws)
                receive_until(ws, is_mark("title"))
        log = out.getvalue()
        self.assertIn("[window] win_tabs", log)
        self.assertIn("[window] win_list", log)
        self.assertNotIn(TITLE, log)
        self.assertNotIn(OTHER, log)


if __name__ == "__main__":
    unittest.main()
