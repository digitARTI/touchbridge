import unittest

from touchbridge.app.settings_store import SettingsStore
from touchbridge.app.tablet import TabletMode


class FakeApi:
    def __init__(self, value=0, fail=False):
        self.value = value
        self.fail = fail
        self.sets = []

    def tablet_mode(self):
        if self.fail:
            raise OSError("registry")
        return self.value

    def set_tablet_mode(self, on):
        if self.fail:
            raise OSError("registry")
        self.sets.append(on)
        self.value = 1 if on else 0

    def is_windows_10(self):
        return True


class TabletModeTest(unittest.TestCase):
    def make(self, api, store=None, **kw):
        return TabletMode(store or SettingsStore(), api=api, enabled=kw.pop("enabled", True), **kw)

    def test_enter_turns_on_and_leave_turns_off(self):
        api, store = FakeApi(0), SettingsStore()
        tablet = self.make(api, store)
        tablet.enter()
        self.assertEqual(api.sets, [True])
        self.assertIs(store.get("tablet_set_by_us"), True)
        tablet.leave()
        self.assertEqual(api.sets, [True, False])
        self.assertFalse(store.get("tablet_set_by_us"))

    def test_already_on_is_left_alone(self):
        api, store = FakeApi(1), SettingsStore()
        tablet = self.make(api, store)
        tablet.enter()
        tablet.leave()
        self.assertEqual(api.sets, [])
        self.assertFalse(store.get("tablet_set_by_us"))

    def test_turned_off_by_hand_is_not_touched(self):
        api, store = FakeApi(0), SettingsStore()
        tablet = self.make(api, store)
        tablet.enter()
        api.value = 0  # the user switched it off
        tablet.leave()
        self.assertEqual(api.sets, [True])
        self.assertFalse(store.get("tablet_set_by_us"))

    def test_leave_after_a_crash_restores(self):
        api, store = FakeApi(1), SettingsStore()
        store.set("tablet_set_by_us", True)
        self.make(api, store).leave()
        self.assertEqual(api.sets, [False])
        self.assertFalse(store.get("tablet_set_by_us"))

    def test_enter_twice_does_not_set_twice(self):
        api = FakeApi(0)
        tablet = self.make(api)
        tablet.enter()
        tablet.enter()
        self.assertEqual(api.sets, [True])

    def test_windows_11_does_nothing(self):
        api, store = FakeApi(0), SettingsStore()
        self.make(api, store, enabled=False).enter()
        self.assertEqual(api.sets, [])
        self.assertIsNone(store.get("tablet_set_by_us"))

    def test_registry_errors_are_swallowed(self):
        logs = []
        api, store = FakeApi(0, fail=True), SettingsStore()
        tablet = self.make(api, store, log=logs.append)
        tablet.enter()
        self.assertIsNone(store.get("tablet_set_by_us"))
        store.set("tablet_set_by_us", True)
        tablet.leave()
        self.assertFalse(store.get("tablet_set_by_us"))
        self.assertTrue(logs and all(entry == "[tablet] failed" for entry in logs))

    def test_failed_turn_on_does_not_store_the_key(self):
        class Failing(FakeApi):
            def set_tablet_mode(self, on):
                raise OSError("denied")
        store = SettingsStore()
        self.make(Failing(0), store).enter()
        self.assertIsNone(store.get("tablet_set_by_us"))

    def test_failed_turn_off_still_clears_the_key(self):
        class Failing(FakeApi):
            def set_tablet_mode(self, on):
                raise OSError("denied")
        store = SettingsStore()
        store.set("tablet_set_by_us", True)
        self.make(Failing(1), store).leave()
        self.assertFalse(store.get("tablet_set_by_us"))


if __name__ == "__main__":
    unittest.main()
