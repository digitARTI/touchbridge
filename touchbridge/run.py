import uvicorn

from touchbridge.app.config import parse_args
from touchbridge.app.discovery import ascii_qr, pairing_url, get_local_ip, show
from touchbridge.app.main import create_app


def main():
    settings = parse_args()
    app = create_app(settings)

    ip = get_local_ip()
    url = pairing_url(ip, settings.port, settings.token if settings.require_token else None)
    print("Apri sul dispositivo:", url)
    if settings.require_token:
        print("Codice:", settings.token)
    print(f"Pannello su questo computer: http://127.0.0.1:{settings.port}/admin")
    qr_ascii = ascii_qr(url)
    if qr_ascii:
        show(qr_ascii)
    uvicorn.run(app, host=settings.bind, port=settings.port, log_level="debug" if settings.debug else "info",
                ws_max_size=2_000_000)  # room for the notes, not for filling the memory


if __name__ == "__main__":
    main()
