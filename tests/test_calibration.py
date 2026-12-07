"""Calibration maps what the device touched onto the Mac screen, whatever the device size."""
import unittest

from tests.test_control_access import RecordingBackend, wait_for
from tests.test_token_exposure import TOKEN, client_from


class ScreenRecorder(RecordingBackend):
    def __init__(self):
        super().__init__()
        self.moves = []

    def move_absolute(self, x, y):
        self.moves.append((x, y))


class CalibrationTest(unittest.TestCase):
    def test_targets_are_converted_to_mac_screen_coordinates(self):
        backend = ScreenRecorder()
        targets = ((0.08, 0.08), (0.92, 0.08), (0.92, 0.92), (0.08, 0.92))
        # The finger lands 0.05 right of and below each target.
        pairs = [{"u": tx + 0.05, "v": ty + 0.05, "tx": tx, "ty": ty} for tx, ty in targets]
        with client_from("192.168.1.50", backend=backend) as c:
            with c.websocket_connect(f"/ws?token={TOKEN}") as ws:
                client_id = ws.receive_json()["client_id"]
                res = c.post("/api/calibration", json={"client_id": client_id, "pairs": pairs})
                self.assertEqual(res.json(), {"ok": True})
                ws.send_json({"type": "touch", "mode": "touchscreen", "x": 0.55, "y": 0.55})
                self.assertTrue(wait_for(lambda: backend.moves))

        from touchbridge.app.main import detect_host_screen

        screen = detect_host_screen()
        x, y = backend.moves[0]
        self.assertAlmostEqual(x, screen.width / 2, delta=1)
        self.assertAlmostEqual(y, screen.height / 2, delta=1)


if __name__ == "__main__":
    unittest.main()
