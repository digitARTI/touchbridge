import argparse
import secrets
import string
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


def generate_token(length: int = 6) -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


@dataclass
class Settings:
    bind: str = "0.0.0.0"
    port: int = 8000
    token: str = generate_token()
    fixed_token: bool = False  # chosen with --token: never replaced
    insecure_open: bool = False
    debug: bool = False
    admin_local_only: bool = True
    require_token: bool = True
    pairing_code_length: int = 6
    devices_file: Optional[Path] = None  # where remembered devices are saved
    dashboard_file: Optional[Path] = None  # where the Dashboard is saved
    settings_file: Optional[Path] = None  # where switches such as Finestre are saved

    def pairing_required(self) -> bool:
        return self.require_token and not self.insecure_open


def parse_args(argv: Optional[list] = None) -> Settings:
    parser = argparse.ArgumentParser(description="Touchbridge LAN touch controller")
    parser.add_argument("--bind", default="0.0.0.0", help="Bind address (default 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8000, help="HTTP/WebSocket port")
    parser.add_argument("--token", default=None, help="Fixed pairing token (optional)")
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    parser.add_argument("--insecure-open", action="store_true", help="Disable token requirement (not recommended)")
    parser.add_argument("--admin-open", action="store_true", help="Allow /admin from LAN (default local-only)")
    parser.add_argument("--pair-length", type=int, default=6, help="Pairing token length when auto-generated")

    args = parser.parse_args(argv)
    if args.pair_length < 6:
        parser.error("--pair-length must be at least 6")
    if args.token is not None and len(args.token) < 6:
        parser.error("--token must have at least 6 characters")

    token = args.token or generate_token(args.pair_length)

    return Settings(
        bind=args.bind,
        port=args.port,
        token=token,
        fixed_token=args.token is not None,
        insecure_open=args.insecure_open,
        debug=args.debug,
        admin_local_only=not args.admin_open,
        require_token=not args.insecure_open,
        pairing_code_length=args.pair_length,
        devices_file=Path.home() / ".touchbridge" / "devices.json",
        dashboard_file=Path.home() / ".touchbridge" / "dashboard.json",
        settings_file=Path.home() / ".touchbridge" / "settings.json",
    )
