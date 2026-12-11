import sys
from abc import ABC, abstractmethod
from typing import Optional


class InputBackend(ABC):
    @abstractmethod
    def move_relative(self, dx: float, dy: float):
        ...

    @abstractmethod
    def move_absolute(self, x: float, y: float):
        ...

    @abstractmethod
    def mouse_down(self, button: str = "left"):
        ...

    @abstractmethod
    def mouse_up(self, button: str = "left"):
        ...

    @abstractmethod
    def click(self, button: str = "left", clicks: Optional[int] = None):
        """clicks: 1 or 2 to say which click of a double click this is; None lets the backend guess."""
        ...

    @abstractmethod
    def scroll(self, dx: float, dy: float):
        ...

    def scroll_phase(self, dx: float, dy: float, phase: str):
        """A scroll with the trackpad's phase: began, changed, ended, momentum_begin, momentum
        or momentum_end. Only the Mac knows phases: everywhere else it is a plain scroll."""
        self.scroll(dx, dy)


class NoOpBackend(InputBackend):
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


BACKEND_CACHE: Optional[InputBackend] = None


def get_backend() -> InputBackend:
    global BACKEND_CACHE
    if BACKEND_CACHE:
        return BACKEND_CACHE

    if sys.platform == "darwin":
        try:
            from .macos_quartz import MacOSBackend

            BACKEND_CACHE = MacOSBackend()
            return BACKEND_CACHE
        except Exception as exc:  # pragma: no cover
            print(f"[input] macOS backend unavailable: {exc}")

    elif sys.platform.startswith("win"):
        try:
            from .windows import WindowsBackend

            BACKEND_CACHE = WindowsBackend()
            return BACKEND_CACHE
        except Exception as exc:  # pragma: no cover
            print(f"[input] Windows backend unavailable: {exc}")
    else:
        try:
            from .linux_stub import LinuxBackend

            BACKEND_CACHE = LinuxBackend()
            return BACKEND_CACHE
        except Exception as exc:  # pragma: no cover
            print(f"[input] Linux backend unavailable: {exc}")

    BACKEND_CACHE = NoOpBackend()
    return BACKEND_CACHE
