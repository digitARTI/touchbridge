"""Pairing a waiting device with a button on the computer's admin page."""
import unittest

from tests.test_token_exposure import TOKEN, lan, local

PAIR = "/api/clients/pair"


class AdminPairTest(unittest.TestCase):
    def test_the_computer_can_pair_a_waiting_device_which_can_then_be_remembered(self):
        with local() as c, c.websocket_connect("/ws") as ws:
            config = ws.receive_json()
            self.assertFalse(config["paired"])
            self.assertEqual(c.post(PAIR, json={"client_id": config["client_id"]}).json(), {"ok": True})
            after = ws.receive_json()
            self.assertTrue(after["paired"])
            self.assertTrue(after["active"])
            self.assertNotIn(TOKEN, str(after))
            ws.send_json({"type": "remember"})
            self.assertEqual(ws.receive_json()["type"], "remember")

    def test_a_device_on_the_network_cannot_pair_itself(self):
        for settings in ({}, {"admin_local_only": False}):
            with lan(**settings) as c, c.websocket_connect("/ws") as ws:
                client_id = ws.receive_json()["client_id"]
                self.assertEqual(c.post(PAIR, json={"client_id": client_id}).status_code, 403)

    def test_a_website_open_on_the_computer_cannot_press_the_button(self):
        with local() as c, c.websocket_connect("/ws") as ws:
            client_id = ws.receive_json()["client_id"]
            for origin in ("https://evil.example", "null", "http://192.168.1.50:8000"):
                res = c.post(PAIR, content='{"client_id": "%s"}' % client_id, headers={"origin": origin})
                self.assertEqual(res.status_code, 403, origin)
            res = c.post(PAIR, json={"client_id": client_id}, headers={"origin": "http://127.0.0.1:8000"})
            self.assertEqual(res.status_code, 200)

    def test_an_unknown_device_is_said(self):
        with local() as c:
            self.assertEqual(c.post(PAIR, json={"client_id": "nobody"}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
