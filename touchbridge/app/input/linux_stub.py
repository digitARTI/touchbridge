from typing import Optional

from .base import InputBackend


class LinuxBackend(InputBackend):
    def __init__(self):
        print("Linux backend stub: integrate xdotool/uinput here")

    def move_relative(self, dx: float, dy: float):
        pass

    def move_absolute(self, x: float, y: float):
        pass

    def mouse_down(self, button: str = "left"):
        pass

    def mouse_up(self, button: str = "left"):
        pass

    def click(self, button: str = "left", clicks: Optional[int] = None):
        pass

    def scroll(self, dx: float, dy: float):
        pass
