"""Finestre over the socket: only for a paired device in control, only with the switch on."""
import contextlib
import io
import json
import queue
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from tests.fake_window_host import FakeHost
from tests.test_token_exposure import TOKEN
from tests.test_window_input import Recorder
from touchbridge.app.config import Settings
from touchbridge.app.input import base
from touchbridge.app.main import create_app
from touchbridge.app.windowview.base import WindowInfo
from touchbridge.app.windowview.stream import pack_frame

TITLE = "Banca segreta"
SENTINEL = {"type": "auth", "key": "nessuna"}  # always answered: marks the end of a reply


def wait_for(condition, timeout=2.0):
    deadline = time.time() + timeout
    while not condition() and time.time() < deadline:
        time.sleep(0.01)
    return condition()


def receive(ws, timeout=3.0):
    """Like ws.receive(), but a missing message fails the test instead of hanging it."""
    try:
        msg = ws._send_queue.get(timeout=timeout)
    except queue.Empty:
        raise AssertionError("no message within %.1f s" % timeout)
    if isinstance(msg, BaseException):
        raise msg
    return msg


def receive_until(ws, match, timeout=3.0):
    """Next message that matches, skipping frames, configs and pings in between."""
    deadline = time.time() + timeout
    while True:
        msg = receive(ws, max(deadline - time.time(), 0.01))
        if msg.get("type") == "websocket.close":
            raise AssertionError("socket closed")
        if match(msg):
            return msg


def json_of(msg):
    return json.loads(msg["text"]) if msg.get("text") is not None else None


def of_type(kind):
    return lambda msg: (json_of(msg) or {}).get("type") == kind


def is_frame(msg):
    return msg.get("bytes") is not None


class WindowsAccessTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "settings.json"
        self.host = FakeHost([WindowInfo(1, 10, "Safari", TITLE, 0, 0, 800, 600)])
        self.backend = Recorder()

    def client(self, on=True, **settings):
        base.BACKEND_CACHE = self.backend
        app = create_app(Settings(token=TOKEN, settings_file=self.file, **settings),
                         window_host=self.host)

        async def from_here(scope, receive, send):
            await app(dict(scope, client=("127.0.0.1", 50000)), receive, send)

        # Entered, so HTTP calls and sockets share one event loop, as under uvicorn.
        client = TestClient(from_here, base_url="http://127.0.0.1").__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        if on:
            self.assertEqual(client.post("/api/windows", json={"enabled": True}).status_code, 200)
        return client

    def open_window(self, ws):
        ws.send_json({"type": "win_list"})
        listing = json_of(receive_until(ws, of_type("win_list")))
        ws.send_json({"type": "win_open", "id": 1, "maxw": 1024})
        return listing, receive_until(ws, is_frame)

    def test_switch_off_lists_nothing(self):
        client = self.client(on=False)
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            self.assertTrue(ws.receive_json()["active"])
            ws.send_json({"type": "win_list"})
            listing = json_of(receive_until(ws, of_type("win_list")))
            self.assertFalse(listing["enabled"])
            self.assertEqual(listing["windows"], [])
            ws.send_json({"type": "win_open", "id": 1, "maxw": 1024})
            ws.send_json(SENTINEL)
            self.assertTrue(of_type("auth")(receive(ws)))  # nothing came before it
            time.sleep(0.1)
            self.assertEqual(self.host.captures, [])

    def test_unpaired_gets_nothing(self):
        client = self.client()
        with client.websocket_connect("/ws") as ws:
            self.assertFalse(ws.receive_json()["paired"])
            ws.send_json({"type": "win_list"})
            ws.send_json({"type": "win_open", "id": 1, "maxw": 1024})
            ws.send_json(SENTINEL)
            self.assertTrue(of_type("auth")(receive(ws)))
            time.sleep(0.1)
            self.assertNotIn(("list",), self.host.calls)
            self.assertEqual(self.host.captures, [])

    def test_opens_and_streams(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            listing, frame = self.open_window(ws)
            self.assertEqual(listing["windows"], [{"id": 1, "app": "Safari", "title": TITLE}])
            self.assertTrue(listing["enabled"])
            self.assertTrue(listing["permitted"])
            self.assertTrue(listing["supported"])
            self.assertEqual(frame["bytes"][:8], pack_frame(1, 100, 60, 0, b"")[:8])

    def test_view_and_ack_reach_the_stream(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.open_window(ws)
            ws.send_json({"type": "win_view", "x": 0.5, "y": 0.5, "w": 0.5, "h": 0.5, "s": 7})
            ws.send_json({"type": "win_ack", "n": 1})
            frame = receive_until(ws, is_frame)
            self.assertEqual(frame["bytes"][:10], pack_frame(2, 100, 60, 7, b""))
            view = self.host.captures[-1][1]
            self.assertEqual((view.x, view.y, view.w, view.h), (0.5, 0.5, 0.5, 0.5))

    def test_cannot_open_unknown_id(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            ws.send_json({"type": "win_list"})
            receive_until(ws, of_type("win_list"))
            ws.send_json({"type": "win_open", "id": 99, "maxw": 1024})
            self.assertTrue(json_of(receive_until(ws, of_type("win_error")))["text"])
            self.assertEqual(self.host.captures, [])

    def test_cannot_open_a_window_no_longer_listed(self):
        """Only what the computer lists right now, not what an older list showed."""
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            ws.send_json({"type": "win_list"})
            receive_until(ws, of_type("win_list"))
            self.host.windows.clear()
            ws.send_json({"type": "win_open", "id": 1, "maxw": 1024})
            error = json_of(receive_until(ws, of_type("win_error")))
            self.assertEqual(error["text"], "La finestra non è più disponibile")
            self.assertEqual(self.host.captures, [])

    def test_losing_control_closes_stream(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as a, \
                client.websocket_connect(f"/ws?token={TOKEN}") as b:
            self.assertTrue(a.receive_json()["active"])
            b_id = b.receive_json()["client_id"]
            self.open_window(a)
            self.assertEqual(client.post("/api/active", json={"client_id": b_id}).status_code, 200)
            closed = json_of(receive_until(a, of_type("win_closed")))
            self.assertEqual(closed["text"], "Un altro dispositivo ha il controllo")
            # and A can no longer open it
            a.send_json({"type": "win_list"})
            a.send_json(SENTINEL)
            receive_until(a, of_type("auth"))
            calls = len(self.host.captures)
            time.sleep(0.2)
            self.assertEqual(len(self.host.captures), calls)

    def test_turning_off_closes_stream(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.open_window(ws)
            client.post("/api/windows", json={"enabled": False})
            closed = json_of(receive_until(ws, of_type("win_closed")))
            self.assertEqual(closed["text"], "Finestre spente dal computer")

    def test_win_close_stops_quietly(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.open_window(ws)
            ws.send_json({"type": "win_close"})
            ws.send_json(SENTINEL)
            receive_until(ws, of_type("auth"))
            calls = len(self.host.captures)
            ws.send_json({"type": "win_ack", "n": 1})
            time.sleep(0.2)
            self.assertEqual(len(self.host.captures), calls)

    def test_disconnect_stops_stream_and_releases(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.open_window(ws)
            ws.send_json({"type": "win_input", "kind": "down", "x": 0.5, "y": 0.5})
            self.assertTrue(wait_for(lambda: ("down", "left") in self.backend.calls))
        self.assertTrue(wait_for(lambda: ("up", "left") in self.backend.calls))
        calls = len(self.host.captures)
        time.sleep(0.2)
        self.assertEqual(len(self.host.captures), calls)

    def test_window_gone_during_drag_releases_button(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.open_window(ws)
            ws.send_json({"type": "win_ack", "n": 1})
            ws.send_json({"type": "win_input", "kind": "down", "x": 0.5, "y": 0.5})
            self.assertTrue(wait_for(lambda: ("down", "left") in self.backend.calls))
            self.host.windows.clear()  # the window goes away mid-drag; the device says nothing more
            closed = json_of(receive_until(ws, of_type("win_closed")))
            self.assertEqual(closed["text"], "La finestra non è più disponibile")
            self.assertTrue(wait_for(lambda: ("up", "left") in self.backend.calls))

    def test_host_error_answers_and_keeps_socket(self):
        class Broken(FakeHost):
            def list(self):
                raise RuntimeError("AX failed: " + TITLE)

        self.host = Broken(self.host.windows)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            client = self.client(debug=True)
            with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
                ws.receive_json()
                ws.send_json({"type": "win_list"})
                error = json_of(receive_until(ws, of_type("win_error")))
                self.assertEqual(error["text"], "Errore del computer, riprova")
                ws.send_json(SENTINEL)
                receive_until(ws, of_type("auth"))  # the socket is still alive
        self.assertIn("RuntimeError", out.getvalue())
        self.assertNotIn(TITLE, out.getvalue())

    def test_input_pokes_the_stream(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.open_window(ws)
            ws.send_json({"type": "win_ack", "n": 1})
            time.sleep(0.8)  # a still window: the polls have backed off
            before = len(self.host.captures)
            ws.send_json({"type": "win_input", "kind": "key", "k": "c", "cmd": False})
            self.assertTrue(wait_for(lambda: len(self.host.captures) >= before + 3, timeout=0.35))

    def test_logs_no_titles_or_text(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            client = self.client(debug=True)
            with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
                ws.receive_json()
                self.open_window(ws)
                ws.send_json({"type": "win_input", "kind": "text", "text": "segreto"})
                self.assertTrue(wait_for(lambda: self.host.typed == ["segreto"]))
        log = out.getvalue()
        self.assertIn("[window] win_input", log)
        self.assertNotIn("segreto", log)
        self.assertNotIn(TITLE, log)

    def test_bad_messages_are_ignored(self):
        client = self.client()
        with client.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            ws.send_json({"type": "win_view", "x": 0, "y": 0, "w": 1, "h": 1, "s": 0})  # nothing open
            ws.send_json({"type": "win_open", "id": "x"})
            ws.send_json({"type": "win_input", "kind": "nope"})
            ws.send_json(SENTINEL)
            receive_until(ws, of_type("auth"))


if __name__ == "__main__":
    unittest.main()
