"""The Dashboard is kept on the computer, so a device that forgot it gets it back."""
import json
import tempfile
import unittest
from pathlib import Path

from tests.test_token_exposure import TOKEN, lan
from touchbridge.app.dashboard import DashboardStore


def get(ws):
    ws.send_json({"type": "dashboard_get"})
    return ws.receive_json()


class StoreTest(unittest.TestCase):
    def path(self):
        return Path(tempfile.mkdtemp()) / "sub" / "dashboard.json"

    def test_what_is_saved_survives_a_restart(self):
        path = self.path()
        DashboardStore(path).put({"tbw.chosen": ["cpu"], "tbw.notes.text": "latte"})
        self.assertEqual(DashboardStore(path).all(), {"tbw.chosen": ["cpu"], "tbw.notes.text": "latte"})
        DashboardStore(path).put({"tbw.notes.text": None})
        self.assertEqual(DashboardStore(path).all(), {"tbw.chosen": ["cpu"]})

    def test_only_widget_settings_of_a_sensible_size_are_kept(self):
        store = DashboardStore()
        store.put({"deviceKey": "x", "tbw." + "a" * 100: 1, "tbw.big": "x" * 200_000, "tbw.ok": 1})
        store.put("not a dictionary")
        self.assertEqual(store.all(), {"tbw.ok": 1})
        store.put({f"tbw.k{n}": n for n in range(1000)})
        self.assertLessEqual(len(store.all()), 300)

    def test_a_long_note_with_accents_is_kept(self):
        store = DashboardStore()
        store.put({"tbw.notes.text": "è\n" * 20_000})
        self.assertEqual(len(store.all()["tbw.notes.text"]), 40_000)

    def test_a_damaged_file_is_ignored(self):
        path = self.path()
        path.parent.mkdir()
        path.write_text("{nope", encoding="utf-8")
        self.assertEqual(DashboardStore(path).all(), {})


class SyncTest(unittest.TestCase):
    def test_a_paired_device_saves_and_gets_it_back_after_a_restart(self):
        path = Path(tempfile.mkdtemp()) / "dashboard.json"
        with lan(dashboard_file=path) as c, c.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            ws.send_json({"type": "dashboard_set", "values": {"tbw.chosen": ["clock"]}})
            self.assertEqual(get(ws), {"type": "dashboard", "saved": {"tbw.chosen": ["clock"]}})
        with lan(dashboard_file=path) as c, c.websocket_connect(f"/ws?token={TOKEN}") as ws:
            ws.receive_json()
            self.assertEqual(get(ws)["saved"], {"tbw.chosen": ["clock"]})

    def test_the_other_paired_devices_are_told_what_changed(self):
        with lan() as c, c.websocket_connect(f"/ws?token={TOKEN}") as first:
            first.receive_json()
            with c.websocket_connect(f"/ws?token={TOKEN}") as second, c.websocket_connect("/ws") as stranger:
                second.receive_json()
                stranger.receive_json()
                first.send_json({"type": "dashboard_set", "values": {"tbw.chosen": ["cpu"], "other": 1}})
                self.assertEqual(second.receive_json(),
                                 {"type": "dashboard_changed", "values": {"tbw.chosen": ["cpu"]}})
                stranger.send_json({"type": "auth", "key": "no"})
                self.assertEqual(stranger.receive_json()["type"], "auth")  # nothing came before it

    def test_an_unpaired_device_neither_reads_nor_writes(self):
        path = Path(tempfile.mkdtemp()) / "dashboard.json"
        path.write_text(json.dumps({"tbw.notes.text": "privato"}), encoding="utf-8")
        with lan(dashboard_file=path) as c, c.websocket_connect("/ws") as ws:
            ws.receive_json()
            ws.send_json({"type": "dashboard_set", "values": {"tbw.notes.text": "altro"}})
            ws.send_json({"type": "dashboard_get"})
            ws.send_json({"type": "auth", "key": "no"})
            self.assertEqual(ws.receive_json()["type"], "auth")  # nothing came before it
        self.assertEqual(DashboardStore(path).all(), {"tbw.notes.text": "privato"})


if __name__ == "__main__":
    unittest.main()
