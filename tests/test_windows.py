"""The Windows side, checked against a fake system: nothing here calls Windows."""
import ctypes
import io
import sys
import unittest
from unittest import mock

from touchbridge.app import actions, win32
from touchbridge.app.discovery import show
from touchbridge.app.input import base
from touchbridge.app.input.windows import WindowsBackend
from touchbridge.app.windows_actions import WindowsActions


class FakePointer:
    def __init__(self, rect=(0, 0, 1920, 1080)):
        self.rect, self.position, self.events = rect, (100, 100), []

    def dpi_aware(self):
        pass

    def virtual_screen(self):
        return self.rect

    def cursor(self):
        return self.position

    def mouse(self, flags, x=0, y=0, data=0):
        self.events.append((flags, x, y, data))
        if flags & win32.MOVE:
            left, top, width, height = self.rect
            # How Windows turns the 0..65535 it receives back into a pixel.
            self.position = (left + x * width // 65536, top + y * height // 65536)


class BackendTest(unittest.TestCase):
    def test_the_input_structure_has_the_size_windows_expects(self):
        self.assertEqual(ctypes.sizeof(win32.INPUT), 40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28)

    def test_moving_lands_on_the_exact_pixel_also_on_a_second_screen_to_the_left(self):
        api = FakePointer((-1280, 0, 3200, 1080))
        backend = WindowsBackend(api)
        for target in ((-1280, 0), (-1, 7), (0, 0), (1001, 533), (1919, 1079)):
            backend.move_absolute(*target)
            self.assertEqual(api.position, target)

    def test_moving_stops_at_the_edge(self):
        api = FakePointer()
        WindowsBackend(api).move_absolute(5000, -20)
        self.assertEqual(api.position, (1919, 0))

    def test_slow_finger_movements_add_up(self):
        api = FakePointer()
        backend = WindowsBackend(api)
        for _ in range(5):
            backend.move_relative(0.4, -0.4)
        self.assertEqual(api.position, (102, 98))

    def test_each_button_presses_and_releases(self):
        api = FakePointer()
        backend = WindowsBackend(api)
        for button in ("left", "right", "middle"):
            backend.click(button)
        self.assertEqual([e[0] for e in api.events], [0x2, 0x4, 0x8, 0x10, 0x20, 0x40])

    def test_scroll_goes_the_same_way_as_on_the_mac(self):
        api = FakePointer()
        WindowsBackend(api).scroll(50, 100)
        self.assertEqual([(e[0], e[3]) for e in api.events], [(0x800, -120), (0x1000, -60)])

    def test_input_refused_by_windows_is_dropped(self):
        # Locked PC or an administrator prompt in front: the connection must survive.
        class Refusing(FakePointer):
            def mouse(self, flags, x=0, y=0, data=0):
                raise OSError(5, "SendInput refused")

        backend = WindowsBackend(Refusing())
        backend.move_relative(3, 3)
        backend.move_absolute(10, 10)
        backend.click("left")
        backend.mouse_up("left")
        backend.scroll(50, 100)

    def test_the_server_picks_it_on_windows(self):
        with mock.patch.object(sys, "platform", "win32"), mock.patch.object(win32, "dpi_aware"):
            base.BACKEND_CACHE = None
            try:
                self.assertIsInstance(base.get_backend(), WindowsBackend)
            finally:
                base.BACKEND_CACHE = None


class FakeWindows:
    def __init__(self):
        self.pressed, self.started, self.raised, self.locked = [], [], [], 0
        self.open_windows, self.focused, self.position = ["a", "b", "c"], 0, (0, 3)
        self.muted, self.mic_muted, self.can_raise = False, False, True

    def press(self, *keys):
        self.pressed.append(keys)

    def lock(self):
        self.locked += 1

    def start(self, program):
        self.started.append(program)

    def windows(self):
        return self.open_windows, self.focused

    def raise_window(self, window):
        self.raised.append(window)
        return self.can_raise

    def desktops(self):
        return self.position

    def audio_state(self):
        return self.muted, self.mic_muted, 50

    def toggle_mic(self):
        if self.mic_muted is None:
            raise OSError("no microphone")
        self.mic_muted = not self.mic_muted


class ActionsTest(unittest.TestCase):
    def setUp(self):
        self.pc = FakeWindows()
        self.actions = WindowsActions(self.pc, sleep=lambda _: None)

    def test_it_answers_with_the_sound_state(self):
        self.assertEqual(self.actions.perform("refresh"), {"muted": False, "mic_muted": False, "volume": 50})

    def test_media_and_volume_press_the_keyboard_keys(self):
        for name in ("previous", "play_pause", "next", "volume_up", "volume_down", "mute"):
            self.actions.perform(name)
        self.assertEqual(self.pc.pressed, [(0xB1,), (0xB3,), (0xB0,), (0xAF,), (0xAE,), (0xAD,)])

    def test_lock_screenshot_and_apps(self):
        for name in ("lock", "screenshot", "app_browser", "app_files", "app_notes"):
            self.actions.perform(name)
        self.assertEqual(self.pc.locked, 1)
        self.assertEqual(self.pc.pressed, [(0x5B, 0x2C)])
        self.assertEqual(self.pc.started, ["msedge", "explorer", "notepad"])

    def test_microphone(self):
        self.assertTrue(self.actions.perform("mic")["mic_muted"])
        self.pc.mic_muted = None
        self.assertIn("microfono", self.actions.perform("mic")["error"])

    def test_windows_cycle_and_wrap(self):
        self.actions.perform("window_previous")
        self.actions.perform("window_next")
        self.assertEqual(self.pc.raised, ["c", "b"])

    def test_a_refused_window_change_is_said(self):
        self.pc.can_raise = False
        self.assertIn("error", self.actions.perform("window_next"))

    def test_desktops_wrap_around(self):
        self.pc.position = (2, 3)
        self.actions.perform("desktop_next")
        self.assertEqual(self.pc.pressed, [(0x5B, 0x11, 0x25)] * 2)

    def test_a_single_desktop_says_so(self):
        self.pc.position = (0, 1)
        self.assertIn("una sola scrivania", self.actions.perform("desktop_next")["error"])

    def test_when_windows_does_not_say_where_we_are_one_step_is_made(self):
        self.pc.position = None
        self.actions.perform("desktop_next")
        self.assertEqual(self.pc.pressed, [(0x5B, 0x11, 0x27)])

    def test_unknown_action_does_nothing(self):
        with self.assertRaises(KeyError):
            self.actions.perform("calc")
        self.assertEqual((self.pc.pressed, self.pc.started), ([], []))

    def test_same_app_keys_as_the_mac(self):
        self.assertEqual(set(WindowsActions.apps), set(actions.MacActions.apps))
        with mock.patch.object(sys, "platform", "win32"):
            self.assertIsInstance(actions.get_actions(), WindowsActions)
        with mock.patch.object(sys, "platform", "darwin"):
            self.assertIsInstance(actions.get_actions(), actions.MacActions)


class SystemReadingTest(unittest.TestCase):
    def test_desktop_position_from_the_registry_values(self):
        ids = b"A" * 16 + b"B" * 16 + b"C" * 16
        self.assertEqual(win32.desktop_position(ids, b"B" * 16), (1, 3))
        self.assertIsNone(win32.desktop_position(ids, b"Z" * 16))
        self.assertIsNone(win32.desktop_position(None, None))

    def test_a_console_that_cannot_draw_the_qr_does_not_stop_the_server(self):
        console = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
        show("██  ██", console)
        console.flush()


if __name__ == "__main__":
    unittest.main()
