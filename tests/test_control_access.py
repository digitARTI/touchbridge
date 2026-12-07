"""Only paired devices may hold control or calibrate; admin actions stay on the Mac."""
import time
import unittest

from tests.test_token_exposure import TOKEN, client_from, lan, local
from touchbridge.app.input import base

PAIRS = [{"u": u, "v": v, "tx": u, "ty": v} for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))]
SCROLL = {"type": "scroll", "dx": 1, "dy": 2}


class RecordingBackend(base.NoOpBackend):
    def __init__(self):
        self.scrolls = []

    def scroll(self, dx, dy):
        self.scrolls.append((dx, dy))


def wait_for(condition):
    deadline = time.time() + 2
    while not condition() and time.time() < deadline:
        time.sleep(0.01)
    return condition()


class ControlSlotTest(unittest.TestCase):
    def test_unpaired_client_does_not_become_active(self):
        with lan().websocket_connect("/ws") as ws:
            self.assertFalse(ws.receive_json()["active"])

    def test_paired_client_gets_control_after_an_intruder(self):
        backend = RecordingBackend()
        client = client_from("192.168.1.50", backend=backend)
        with client as c, c.websocket_connect("/ws") as intruder:
            intruder.receive_json()
            with c.websocket_connect(f"/ws?token={TOKEN}") as ipad:
                self.assertTrue(ipad.receive_json()["active"])
                ipad.send_json(SCROLL)
                self.assertTrue(wait_for(lambda: backend.scrolls))

    def test_typing_the_token_gives_control(self):
        with lan() as c, c.websocket_connect("/ws") as ws:
            client_id = ws.receive_json()["client_id"]
            c.post("/api/pair", json={"client_id": client_id, "token": TOKEN})
            self.assertTrue(ws.receive_json()["active"])

    def test_control_is_not_handed_to_an_unpaired_client(self):
        client = local()
        with client as c, c.websocket_connect("/ws") as intruder:
            intruder.receive_json()
            with c.websocket_connect(f"/ws?token={TOKEN}") as ipad:
                ipad.receive_json()
            self.assertTrue(wait_for(lambda: len(c.get("/api/status").json()["clients"]) == 1))
            self.assertIsNone(c.get("/api/status").json()["active"])

    def test_admin_cannot_grant_control_to_an_unpaired_client(self):
        with local() as c, c.websocket_connect("/ws") as ws:
            client_id = ws.receive_json()["client_id"]
            res = c.post("/api/active", json={"client_id": client_id})
            self.assertEqual(res.status_code, 404)

    def test_promoted_client_is_told(self):
        with lan() as c, c.websocket_connect(f"/ws?token={TOKEN}") as second_holder:
            with c.websocket_connect(f"/ws?token={TOKEN}") as waiting:
                second_holder.receive_json()
                self.assertFalse(waiting.receive_json()["active"])
                second_holder.close()
                self.assertTrue(waiting.receive_json()["active"])

    def test_admin_switch_is_told_to_both_clients(self):
        with local() as c, c.websocket_connect(f"/ws?token={TOKEN}") as first:
            with c.websocket_connect(f"/ws?token={TOKEN}") as second:
                first.receive_json()
                client_id = second.receive_json()["client_id"]
                c.post("/api/active", json={"client_id": client_id})
                self.assertFalse(first.receive_json()["active"])
                self.assertTrue(second.receive_json()["active"])

    def test_open_mode_still_gives_control_without_token(self):
        with lan(require_token=False).websocket_connect("/ws") as ws:
            self.assertTrue(ws.receive_json()["active"])


    def test_pairing_code_is_not_case_sensitive(self):
        with lan().websocket_connect(f"/ws?token={TOKEN.lower()}") as ws:
            self.assertTrue(ws.receive_json()["paired"])


class ProtectedEndpointsTest(unittest.TestCase):
    def test_lan_cannot_change_the_active_client(self):
        with lan() as c, c.websocket_connect(f"/ws?token={TOKEN}") as ws:
            client_id = ws.receive_json()["client_id"]
            res = c.post("/api/active", json={"client_id": client_id})
            self.assertEqual(res.status_code, 403)

    def test_lan_cannot_reset_calibration(self):
        self.assertEqual(lan().post("/api/calibration/reset").status_code, 403)

    def test_mac_can_reset_calibration(self):
        self.assertEqual(local().post("/api/calibration/reset").json(), {"ok": True})

    def test_calibration_needs_a_paired_client(self):
        with lan() as c, c.websocket_connect("/ws") as ws:
            client_id = ws.receive_json()["client_id"]
            self.assertEqual(c.post("/api/calibration", json={"pairs": PAIRS}).status_code, 403)
            res = c.post("/api/calibration", json={"client_id": client_id, "pairs": PAIRS})
            self.assertEqual(res.status_code, 403)

    def test_paired_client_can_calibrate(self):
        with lan() as c, c.websocket_connect(f"/ws?token={TOKEN}") as ws:
            client_id = ws.receive_json()["client_id"]
            res = c.post("/api/calibration", json={"client_id": client_id, "pairs": PAIRS})
            self.assertEqual(res.json(), {"ok": True})


if __name__ == "__main__":
    unittest.main()
