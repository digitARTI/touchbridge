"""Window stream pacing: one frame in flight, next only after the ack."""
import asyncio
import struct
import unittest

from tests.fake_window_host import FakeHost
from touchbridge.app.windowview.base import View, WindowInfo
from touchbridge.app.windowview.stream import WindowStream, pack_frame, pack_thumb

WIN = WindowInfo(5, 100, "Safari", "Home", 0, 0, 800, 600)


class Rig:
    def __init__(self, host, **kw):
        self.bytes, self.json = [], []
        kw.setdefault("max_fps", 1000)
        kw.setdefault("idle_poll", 0.01)

        async def sb(b):
            self.bytes.append(b)

        async def sj(m):
            self.json.append(m)

        self.stream = WindowStream(host, sb, sj, **kw)


def n_of(frame):
    return struct.unpack(">I", frame[:4])[0]


class WindowStreamTest(unittest.TestCase):
    def test_pack_thumb(self):
        b = pack_thumb(70000, 300, 200, b"JPG")
        self.assertEqual(struct.unpack(">IHHHI", b[:14]), (0, 300, 200, 0, 70000))
        self.assertEqual(b[14:], b"JPG")

    def test_pack_frame_header(self):
        self.assertEqual(pack_frame(1, 1024, 622, 70000, b"J")[:10],
                         struct.pack(">IHHH", 1, 1024, 622, 70000 & 0xFFFF))
        self.assertTrue(pack_frame(1, 1, 1, 0, b"J").endswith(b"J"))

    def test_nothing_before_open(self):
        async def go():
            r = Rig(FakeHost([WIN]))
            await asyncio.sleep(0.1)
            self.assertEqual((r.bytes, r.json), ([], []))
            await r.stream.close()
        asyncio.run(go())

    def test_one_frame_in_flight_until_ack(self):
        async def go():
            h = FakeHost([WIN])
            r = Rig(h)
            await r.stream.open(5, 1024)
            await asyncio.sleep(0.2)
            self.assertEqual(len(r.bytes), 1)
            self.assertEqual(n_of(r.bytes[0]), 1)
            h.change()
            r.stream.ack(1)
            await asyncio.sleep(0.2)
            self.assertEqual(len(r.bytes), 2)
            self.assertEqual(n_of(r.bytes[1]), 2)
            await r.stream.close()
        asyncio.run(go())

    def test_identical_frame_not_sent(self):
        async def go():
            h = FakeHost([WIN])
            r = Rig(h)
            await r.stream.open(5, 1024)
            await asyncio.sleep(0.1)
            r.stream.ack(1)
            await asyncio.sleep(0.2)
            self.assertEqual(len(r.bytes), 1)
            await r.stream.close()
        asyncio.run(go())

    def test_view_seq_in_header(self):
        async def go():
            h = FakeHost([WIN])
            r = Rig(h)
            await r.stream.open(5, 1024)
            await asyncio.sleep(0.1)
            r.stream.set_view(View(0, 0, 0.5, 0.5), 7)
            h.change()
            r.stream.ack(1)
            await asyncio.sleep(0.2)
            self.assertEqual(len(r.bytes), 2)
            self.assertEqual(struct.unpack(">H", r.bytes[1][8:10])[0], 7)
            self.assertEqual(h.captures[-1][1].w, 0.5)
            await r.stream.close()
        asyncio.run(go())

    def test_ack_timeout_restarts(self):
        async def go():
            h = FakeHost([WIN])
            r = Rig(h, ack_timeout=0.05)
            await r.stream.open(5, 1024)
            h.change()
            await asyncio.sleep(0.3)
            self.assertGreaterEqual(len(r.bytes), 2)
            await r.stream.close()
        asyncio.run(go())

    def test_max_fps(self):
        async def go():
            h = FakeHost([WIN])
            r = Rig(h, max_fps=10)
            await r.stream.open(5, 1024)
            end = asyncio.get_running_loop().time() + 0.5
            k = 0
            while asyncio.get_running_loop().time() < end:
                h.change()
                k = len(r.bytes)
                if k:
                    r.stream.ack(k)
                await asyncio.sleep(0.005)
            self.assertGreaterEqual(len(r.bytes), 2)
            self.assertLessEqual(len(r.bytes), 6)
            await r.stream.close()
        asyncio.run(go())

    def test_window_gone_closes(self):
        async def go():
            r = Rig(FakeHost([]))
            await r.stream.open(5, 1024)
            await asyncio.sleep(0.2)
            self.assertEqual(r.json, [{"type": "win_closed",
                                       "text": "La finestra non è più disponibile"}])
            self.assertIsNone(r.stream.win_id)
            self.assertEqual(r.bytes, [])
            await r.stream.close()
        asyncio.run(go())

    def test_close_with_reason_tells_device(self):
        async def go():
            h = FakeHost([WIN])
            r = Rig(h)
            await r.stream.open(5, 1024)
            await asyncio.sleep(0.1)
            await r.stream.close("Finestre spente dal computer")
            self.assertEqual(r.json, [{"type": "win_closed",
                                       "text": "Finestre spente dal computer"}])
            h.change()
            r.stream.ack(1)
            await asyncio.sleep(0.1)
            self.assertEqual(len(r.bytes), 1)
            self.assertEqual(len(r.json), 1)
        asyncio.run(go())

    def test_close_without_reason_is_silent(self):
        async def go():
            r = Rig(FakeHost([WIN]))
            await r.stream.open(5, 1024)
            await asyncio.sleep(0.05)
            await r.stream.close()
            self.assertEqual(r.json, [])
        asyncio.run(go())

    def test_send_failure_stops_quietly(self):
        async def go():
            h = FakeHost([WIN])
            calls = []

            async def sb(b):
                calls.append(b)
                raise RuntimeError("socket gone")

            async def sj(m):
                pass

            s = WindowStream(h, sb, sj, max_fps=1000, idle_poll=0.01)
            await s.open(5, 1024)
            await asyncio.sleep(0.2)
            self.assertEqual(len(calls), 1)
            await s.close()
        asyncio.run(go())

    def test_header_s_matches_captured_view(self):
        import time

        class Slow(FakeHost):
            def capture(self, id, view, maxw):
                f = super().capture(id, view, maxw)
                time.sleep(0.15)
                return f

        async def go():
            h = Slow([WIN])
            r = Rig(h)
            await r.stream.open(5, 1024)
            await asyncio.sleep(0.05)  # capture in progress, default view
            r.stream.set_view(View(0, 0, 0.5, 0.5), 9)
            await asyncio.sleep(0.2)
            first = r.bytes[0]
            self.assertEqual(h.captures[0][1].w, 1)
            self.assertEqual(struct.unpack(">H", first[8:10])[0], 0)
            r.stream.ack(1)
            await asyncio.sleep(0.5)
            self.assertEqual(h.captures[-1][1].w, 0.5)
            self.assertEqual(struct.unpack(">H", r.bytes[-1][8:10])[0], 9)
            await r.stream.close()
        asyncio.run(go())

    def test_ack_during_send_is_not_lost(self):
        async def go():
            h = FakeHost([WIN])
            r = Rig(h)
            sent = []

            async def sb(b):
                sent.append(b)
                r.stream.ack(n_of(b))
                h.change()

            r.stream._send_bytes = sb
            await r.stream.open(5, 1024)
            await asyncio.sleep(0.3)
            self.assertGreaterEqual(len(sent), 2)
            await r.stream.close()
        asyncio.run(go())

    def test_open_during_send_is_prompt(self):
        async def go():
            w2 = WindowInfo(6, 100, "Notes", "N", 0, 0, 10, 10)
            h = FakeHost([WIN, w2])
            r = Rig(h, ack_timeout=3.0)
            sent = []

            async def sb(b):
                sent.append(b)
                if len(sent) == 1:
                    await asyncio.sleep(0.2)

            r.stream._send_bytes = sb
            await r.stream.open(5, 1024)
            await asyncio.sleep(0.1)  # first send in progress
            await r.stream.open(6, 1024)
            await asyncio.sleep(0.5)
            self.assertEqual(h.captures[-1][0], 6)
            self.assertGreaterEqual(len(sent), 2)
            await r.stream.close()
        asyncio.run(go())

    def test_capture_error_tells_device_and_reports_gone(self):
        class Broken(FakeHost):
            def capture(self, id, view, maxw):
                raise RuntimeError("Quartz said no")

        async def go():
            gone = []
            r = Rig(Broken([WIN]), on_gone=lambda: gone.append(1))
            await r.stream.open(5, 1024)
            await asyncio.sleep(0.2)
            self.assertEqual(r.json, [{"type": "win_closed",
                                       "text": "La finestra non è più disponibile"}])
            self.assertIsNone(r.stream.win_id)
            self.assertEqual(gone, [1])
            await r.stream.close()
        asyncio.run(go())

    def test_capture_error_with_socket_gone_is_quiet(self):
        class Broken(FakeHost):
            def capture(self, id, view, maxw):
                raise RuntimeError("Quartz said no")

        async def go():
            gone = []

            async def sj(m):
                raise RuntimeError("socket gone")

            async def sb(b):
                pass

            s = WindowStream(Broken([WIN]), sb, sj, max_fps=1000, idle_poll=0.01,
                             on_gone=lambda: gone.append(1))
            await s.open(5, 1024)
            await asyncio.sleep(0.2)
            self.assertIsNone(s.win_id)
            self.assertEqual(gone, [1])
            await s.close()
        asyncio.run(go())

    def test_window_gone_reports_gone(self):
        async def go():
            gone = []
            r = Rig(FakeHost([]), on_gone=lambda: gone.append(1))
            await r.stream.open(5, 1024)
            await asyncio.sleep(0.2)
            self.assertEqual(gone, [1])
            await r.stream.close("Finestre spente dal computer")
            self.assertEqual(gone, [1])  # a close asked for is not a window gone
        asyncio.run(go())

    def test_send_failure_reports_gone(self):
        async def go():
            gone = []

            async def sb(b):
                raise RuntimeError("socket gone")

            async def sj(m):
                pass

            s = WindowStream(FakeHost([WIN]), sb, sj, max_fps=1000, idle_poll=0.01,
                             on_gone=lambda: gone.append(1))
            await s.open(5, 1024)
            await asyncio.sleep(0.1)
            self.assertEqual(gone, [1])
            await s.close()
        asyncio.run(go())

    def test_still_window_backs_off_up_to_max_idle(self):
        async def go():
            h = FakeHost([WIN])
            r = Rig(h, idle_poll=0.01, max_idle=0.25)
            await r.stream.open(5, 1024)
            await asyncio.sleep(0.05)
            r.stream.ack(1)
            await asyncio.sleep(0.8)
            # without back-off: ~80 captures; with it 0.01, 0.02, 0.04 ... then every 0.25 s
            self.assertLessEqual(len(h.captures), 12)
            self.assertGreaterEqual(len(h.captures), 4)
            await r.stream.close()
        asyncio.run(go())

    def test_poke_view_size_and_open_reset_the_back_off(self):
        async def go():
            h = FakeHost([WIN])
            r = Rig(h, idle_poll=0.01, max_idle=0.25)

            async def sb(b):  # the device acks at once
                r.bytes.append(b)
                r.stream.ack(n_of(b))

            r.stream._send_bytes = sb
            await r.stream.open(5, 1024)
            resets = (r.stream.poke, lambda: r.stream.set_size(800),
                      lambda: r.stream.set_view(View(0, 0, 0.5, 0.5), 3),
                      lambda: asyncio.ensure_future(r.stream.open(5, 1024)))
            for reset in resets:
                await asyncio.sleep(0.7)  # still window: backed off to 0.25 s
                before = len(h.captures)
                reset()
                await asyncio.sleep(0.12)
                # back to the base poll: 0, 0.01, 0.02, 0.04 -> at least 4 captures
                self.assertGreaterEqual(len(h.captures) - before, 4, resets.index(reset))
            await r.stream.close()
        asyncio.run(go())

if __name__ == "__main__":
    unittest.main()
