import sys

from .base import UnsupportedHost, WindowHost


def get_window_host() -> WindowHost:
    if sys.platform == "darwin":
        try:
            from .mac import MacWindowHost
            return MacWindowHost()
        except ImportError:
            pass
    if sys.platform == "win32":
        try:
            from .winscreen import WindowsScreenHost
            return WindowsScreenHost()
        except ImportError:  # Pillow is missing
            pass
    return UnsupportedHost()
