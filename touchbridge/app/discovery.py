import socket
import sys
from typing import Optional

try:
    import qrcode
    from qrcode.console_scripts import qr
except Exception:  # pragma: no cover - optional dependency
    qrcode = None


def get_local_ip() -> str:
    """Best-effort LAN IP detection using UDP socket trick."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def pairing_url(ip: str, port: int, token: Optional[str]) -> str:
    base = f"http://{ip}:{port}/"
    if token:
        return f"{base}?token={token}"
    return base


def ascii_qr(data: str) -> Optional[str]:
    if qrcode is None:
        return None
    qr_obj = qrcode.QRCode(border=1, box_size=1)
    qr_obj.add_data(data)
    qr_obj.make(fit=True)
    lines = []
    for row in qr_obj.get_matrix():
        lines.append("".join("██" if cell else "  " for cell in row))
    return "\n" + "\n".join(lines) + "\n"


def show(text: str, stream=None):
    """Print the QR, skipping it where the console cannot draw it (common on Windows)."""
    try:
        print(text, file=stream or sys.stdout)
    except UnicodeEncodeError:
        print("(QR non disponibile in questa finestra: usa l'indirizzo qui sopra)", file=stream or sys.stdout)
