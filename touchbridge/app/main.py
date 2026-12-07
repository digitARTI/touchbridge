from __future__ import annotations
import asyncio
import io
import ipaddress
import json
import os
import sys
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .actions import MacActions, get_actions
from .calibration import CalibrationState
from .config import Settings, generate_token
from .dashboard import DashboardStore
from .devices import DeviceStore
from .discovery import ascii_qr, pairing_url
from .hostwidgets import HostWidgets
from .input.base import get_backend
from .protocol import (
    ButtonsMessage,
    ConfigMessage,
    HelloMessage,
    Mode,
    PingMessage,
    PongMessage,
    ScrollMessage,
    TouchMessage,
)
from .session import SessionManager


STATIC_DIR = Path(__file__).resolve().parent / "static"


def trusted_host(name: Optional[str]) -> bool:
    """An address or a name of the local network. A public domain pointed at us (DNS rebinding) is not."""
    if not name:
        return False
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        pass
    name = name.rstrip(".").lower()
    return "." not in name or name.endswith((".local", ".lan", ".home", ".home.arpa"))


def same_origin(headers, host: Optional[str]) -> bool:
    """True unless a browser says the request comes from a page of another site."""
    origin = headers.get("origin")
    return origin is None or urlsplit(origin).hostname == host


def create_app(settings: Settings, actions: Optional[MacActions] = None,
               widgets: Optional[HostWidgets] = None) -> FastAPI:
    actions = actions or get_actions()
    widgets = widgets or HostWidgets()
    asking: dict = {}  # session id -> widget questions still being answered
    app = FastAPI(title="Touchbridge", version="0.1.0")

    @app.middleware("http")
    async def revalidate(request: Request, call_next):
        if not trusted_host(request.url.hostname):
            return Response("unknown host name", status_code=403)
        length = request.headers.get("content-length", "0")
        if not length.isdigit() or int(length) > 1_000_000:
            return Response("request too large", status_code=413)
        response = await call_next(request)
        # No other site may show these pages inside its own and steer the clicks.
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
        # Old Safari otherwise keeps serving a stale page after an update.
        response.headers["Cache-Control"] = "no-cache"
        return response

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    session_mgr = SessionManager(settings.token, require_token=settings.require_token)
    calibration = CalibrationState()
    backend = get_backend()
    devices = DeviceStore(settings.devices_file)
    dashboard = DashboardStore(settings.dashboard_file)
    mode_state = Mode.touchpad
    sensitivity = 1.6  # bumped up so phone pad spans the host screen more easily
    smoothing = 0.08

    host_screen = detect_host_screen()

    def log_event(msg: str):
        if settings.debug:
            print(msg)

    def build_config(session) -> dict:
        msg = ConfigMessage(
            mode=mode_state,
            sensitivity=sensitivity,
            smoothing=smoothing,
            token_required=settings.require_token,
            calibration_ready=calibration.is_ready(),
            active=session.active,
            paired=session.paired,
            client_id=session.id,
            apps=actions.apps,
        )
        return json.loads(msg.json())

    async def send_config(session):
        try:
            await session.websocket.send_json(build_config(session))
        except Exception:
            pass  # the socket is going away; its own handler cleans up

    @app.get("/")
    async def root(request: Request):
        return serve_html("index.html")

    def is_local(request: Request) -> bool:
        loopback = ("127.0.0.1", "::1", "localhost")
        # Checking the Host name too stops a website from reaching us through DNS rebinding.
        return request.client is not None and request.client.host in loopback and request.url.hostname in loopback

    def require_same_origin(request: Request):
        # A website elsewhere can make a browser post here; its Origin gives it away.
        if not same_origin(request.headers, request.url.hostname):
            raise HTTPException(status_code=403, detail="allowed only from Touchbridge's own pages")

    def require_admin(request: Request):
        require_same_origin(request)
        if settings.admin_local_only and not is_local(request):
            raise HTTPException(status_code=403, detail="Admin UI allowed only from localhost")

    @app.get("/admin", dependencies=[Depends(require_admin)])
    async def admin():
        return serve_html("admin.html")

    def serve_html(name: str):
        path = STATIC_DIR / name
        if not path.exists():
            raise HTTPException(status_code=404)
        return FileResponse(path)

    @app.get("/qr.png")
    async def qr_png(request: Request):
        # The QR encodes the pairing token, so --admin-open does not apply here.
        if not is_local(request):
            raise HTTPException(status_code=403, detail="QR code allowed only from localhost")
        try:
            import qrcode
        except Exception:
            raise HTTPException(status_code=503, detail="qrcode dependency not installed")
        url = pairing_url(host_screen.ip, settings.port, settings.token if settings.require_token else None)
        img = qrcode.make(url)
        buffer = io.BytesIO()
        img.save(buffer)
        return Response(buffer.getvalue(), media_type="image/png")

    @app.get("/api/status", dependencies=[Depends(require_admin)])
    async def api_status(request: Request):
        status = await session_mgr.status()
        if not is_local(request):
            status["pairing_token"] = None
        status.update({
            "mode": mode_state,
            "sensitivity": sensitivity,
            "smoothing": smoothing,
            "host_display": host_screen.as_dict(),
        })
        return JSONResponse(status)

    def require_local(request: Request):
        # Stricter than require_admin: --admin-open does not apply to pairing and remembered devices.
        if not is_local(request):
            raise HTTPException(status_code=403, detail="allowed only from localhost")
        # A website open in this computer's browser also comes from localhost; its Origin gives it away.
        origin = request.headers.get("origin")
        if origin is not None and urlsplit(origin).hostname not in ("127.0.0.1", "::1", "localhost"):
            raise HTTPException(status_code=403, detail="allowed only from the admin page")

    @app.post("/api/clients/pair", dependencies=[Depends(require_local)])
    async def api_pair_client(payload: dict):
        """The person at the computer lets a waiting device in, without typing the code."""
        session = await session_mgr.admit(str(payload.get("client_id")))
        if not session:
            raise HTTPException(status_code=404, detail="client not found")
        await send_config(session)
        return {"ok": True}

    @app.get("/api/devices", dependencies=[Depends(require_local)])
    async def api_devices():
        return {"devices": devices.list()}

    @app.post("/api/devices/forget", dependencies=[Depends(require_local)])
    async def api_forget(payload: dict):
        device_id = str(payload.get("id"))
        if not devices.forget(device_id):
            raise HTTPException(status_code=404, detail="unknown device")
        if not settings.fixed_token:
            # The forgotten device may still hold the old code in a bookmark.
            settings.token = session_mgr.pairing_token = generate_token(settings.pairing_code_length)
        for session in await session_mgr.unpair(device_id):
            for button in session.held:
                backend.mouse_up(button)
            session.held.clear()
            await session.websocket.send_json({"type": "auth", "ok": False})
            await send_config(session)
        return {"ok": True}

    @app.post("/api/pair", dependencies=[Depends(require_same_origin)])
    async def api_pair(payload: dict):
        sid = payload.get("client_id")
        token = payload.get("token")
        if not sid or not token:
            raise HTTPException(status_code=400, detail="client_id and token required")
        session = await session_mgr.pair(sid, token)
        if not session:
            return {"ok": False}
        await send_config(session)
        return {"ok": True}

    @app.post("/api/active", dependencies=[Depends(require_admin)])
    async def api_active(payload: dict):
        sid = payload.get("client_id")
        if not sid:
            raise HTTPException(status_code=400, detail="client_id required")
        ok = await session_mgr.set_active(sid)
        if ok:
            # Whoever lost control can no longer release a button it was holding.
            for other in list(session_mgr.sessions.values()):
                if other.id != sid:
                    for button in other.held:
                        backend.mouse_up(button)
                    other.held.clear()
        if not ok:
            raise HTTPException(status_code=404, detail="paired client not found")
        for session in list(session_mgr.sessions.values()):
            await send_config(session)
        return {"ok": True}

    @app.post("/api/calibration", dependencies=[Depends(require_same_origin)])
    async def api_calibration(payload: dict):
        if not session_mgr.is_paired(str(payload.get("client_id"))):
            raise HTTPException(status_code=403, detail="paired client required")
        pairs = payload.get("pairs")
        if not pairs:
            raise HTTPException(status_code=400, detail="pairs required")
        calibration.pairs.clear()
        calibration.matrix = None
        for pair in pairs:
            try:
                u = float(pair["u"])
                v = float(pair["v"])
                # Target position as a fraction of the surface; only the host knows its screen size.
                x = float(pair["tx"]) * host_screen.width
                y = float(pair["ty"]) * host_screen.height
            except Exception:
                raise HTTPException(status_code=400, detail="invalid pair format")
            calibration.add_pair((u, v), (x, y))
        return {"ok": calibration.is_ready()}

    @app.post("/api/calibration/reset", dependencies=[Depends(require_admin)])
    async def api_calibration_reset():
        calibration.pairs.clear()
        calibration.matrix = None
        return {"ok": True}

    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket):
        query_token = websocket.query_params.get("token")
        # A browser lets any website open a WebSocket here: only our own page may.
        if not trusted_host(websocket.url.hostname) or not same_origin(websocket.headers, websocket.url.hostname):
            await websocket.close(code=1008)
            return
        client_ip = websocket.client.host if websocket.client else "?"
        if not query_token and session_mgr.crowded(client_ip):
            await websocket.close(code=1013)
            return
        await websocket.accept()
        ua = websocket.headers.get("user-agent")
        session = await session_mgr.add(websocket, client_ip, ua, paired=bool(query_token) and session_mgr.check_code(client_ip, query_token))
        await websocket.send_json(build_config(session))

        ping_task = asyncio.create_task(ping_loop(websocket, session.id, session_mgr))
        try:
            while True:
                data = await websocket.receive_json()
                await session_mgr.mark_seen(session.id)
                await handle_message(data, session, websocket)
        except WebSocketDisconnect:
            pass
        finally:
            ping_task.cancel()
            asking.pop(session.id, None)
            for button in session.held:
                backend.mouse_up(button)
            promoted = await session_mgr.remove(session.id)
            if promoted:
                await send_config(promoted)

    async def handle_message(data: dict, session, websocket: WebSocket):
        msg_type = data.get("type")
        if msg_type == "hello":
            hello = HelloMessage(**data)
            await session_mgr.update_device_info(session.id, hello.screen_w, hello.screen_h, hello.dpr)
            if hello.device_id:
                stale = await session_mgr.take_over(session.id, hello.device_id)
                if stale:
                    for button in stale.held:
                        backend.mouse_up(button)
                    stale.held.clear()
                    await send_config(session)
        elif msg_type == "touch":
            touch = TouchMessage(**data)
            if settings.require_token and not session.paired:
                return
            if not session_mgr.is_active(session.id):
                return
            if touch.mode == Mode.touchpad:
                dx = clamp_delta(touch.dx or 0.0)
                dy = clamp_delta(touch.dy or 0.0)
                backend.move_relative(dx * sensitivity, dy * sensitivity)
                log_event(f"[touchpad] sid={session.id[:8]} dx={dx:.2f} dy={dy:.2f}")
            else:
                # Touchscreen absolute mapping
                if touch.x is not None and touch.y is not None:
                    ux = min(max(touch.x, 0.0), 1.0)
                    uy = min(max(touch.y, 0.0), 1.0)
                    if calibration.is_ready():
                        abs_x, abs_y = calibration.map_point(ux, uy)
                    else:
                        abs_x = ux * host_screen.width
                        abs_y = uy * host_screen.height
                    backend.move_absolute(abs_x, abs_y)
                    log_event(f"[touchscreen] sid={session.id[:8]} x={abs_x:.1f} y={abs_y:.1f}")
                if touch.action == "down":
                    backend.mouse_down("left")
                    session.held.add("left")
                    log_event(f"[mouse] down left sid={session.id[:8]}")
                elif touch.action == "up":
                    backend.mouse_up("left")
                    session.held.discard("left")
                    log_event(f"[mouse] up left sid={session.id[:8]}")
        elif msg_type == "buttons":
            btn = ButtonsMessage(**data)
            if settings.require_token and not session.paired:
                return
            if not session_mgr.is_active(session.id):
                return
            if btn.action == "click":
                backend.click(btn.button)
                session.held.discard(btn.button)
                log_event(f"[click] {btn.button} sid={session.id[:8]}")
            elif btn.action == "down":
                backend.mouse_down(btn.button)
                session.held.add(btn.button)
                log_event(f"[mouse] down {btn.button} sid={session.id[:8]}")
            elif btn.action == "up":
                backend.mouse_up(btn.button)
                session.held.discard(btn.button)
                log_event(f"[mouse] up {btn.button} sid={session.id[:8]}")
        elif msg_type == "scroll":
            scroll = ScrollMessage(**data)
            if settings.require_token and not session.paired:
                return
            if not session_mgr.is_active(session.id):
                return
            backend.scroll(scroll.dx, scroll.dy)
            log_event(f"[scroll] dx={scroll.dx:.2f} dy={scroll.dy:.2f} sid={session.id[:8]}")
        elif msg_type == "remember":
            # Only after proving knowledge of the code, and once per connection.
            if settings.require_token and session.paired and not session.key_id:
                key = devices.add(session.ua or "Dispositivo")
                session.key_id = devices.find(key)
                await websocket.send_json({"type": "remember", "key": key})
        elif msg_type == "auth":
            key_id = devices.find(str(data.get("key")))
            if key_id:
                await session_mgr.pair_remembered(session.id, key_id)
            await websocket.send_json({"type": "auth", "ok": bool(key_id)})
            if key_id:
                await send_config(session)
        elif msg_type == "action":
            if settings.require_token and not session.paired:
                return
            if not session_mgr.is_active(session.id):
                return
            try:
                # System calls and AppleScript take a moment: keep the event loop free.
                state = await asyncio.to_thread(actions.perform, str(data.get("name")))
            except KeyError:
                return
            log_event(f"[action] {data.get('name')} sid={session.id[:8]}")
            await websocket.send_json({"type": "state", **state})
        elif msg_type in ("dashboard_get", "dashboard_set"):
            if settings.require_token and not session.paired:
                return
            if msg_type == "dashboard_set":
                accepted = dashboard.put(data.get("values"))
                for other in list(session_mgr.sessions.values()):
                    if accepted and other.id != session.id and (other.paired or not settings.require_token):
                        try:
                            await other.websocket.send_json({"type": "dashboard_changed", "values": accepted})
                        except Exception:
                            pass  # that device is leaving
            else:
                await websocket.send_json({"type": "dashboard", "saved": dashboard.all()})
        elif msg_type == "widget":
            if settings.require_token and not session.paired:
                return
            req, name = data.get("req"), str(data.get("name"))
            running = asking.setdefault(session.id, set())
            if not session_mgr.is_active(session.id):
                await reply_widget(websocket, req, {"error": "Un altro dispositivo ha il controllo"})
            elif name == "clients":
                await reply_widget(websocket, req, {"data": {"clients": await connected(session.id)}})
            elif len(running) >= 60:
                await reply_widget(websocket, req, {"error": "Troppe richieste insieme"})
            else:
                # In the background: a slow website must not hold back the mouse.
                task = asyncio.create_task(answer_widget(websocket, req, name, data.get("args")))
                running.add(task)
                task.add_done_callback(running.discard)
        elif msg_type == "pong":
            pong = PongMessage(**data)
            rtt = time.time() - pong.t0
            await session_mgr.record_rtt(session.id, rtt)
        else:
            # ignore unknown
            if settings.debug:
                print(f"Unknown message: {data}")

    async def reply_widget(websocket: WebSocket, req, answer: dict):
        try:
            await websocket.send_json({"type": "widget", "req": req, **answer})
        except Exception:
            pass  # the device left while we were working

    async def answer_widget(websocket: WebSocket, req, name: str, args):
        await reply_widget(websocket, req, await asyncio.to_thread(widgets.perform, name, args))
        log_event(f"[widget] {name}")  # the name only: the arguments may be private text

    async def connected(me: str) -> list:
        kinds = ("iPhone", "iPad", "Android", "Windows", "Macintosh")
        return [{"name": next((k for k in kinds if k in (c["ua"] or "")), "Dispositivo"),
                 "active": c["active"], "you": c["id"] == me}
                for c in (await session_mgr.status())["clients"] if c["paired"]]

    def clamp_delta(v: float, limit: float = 100.0) -> float:
        if v > limit:
            return limit
        if v < -limit:
            return -limit
        return v

    async def ping_loop(ws: WebSocket, sid: str, sessions: SessionManager):
        while True:
            await asyncio.sleep(5)
            ping = PingMessage(id=str(time.time()), t0=time.time())
            try:
                await ws.send_json(json.loads(ping.json()))
            except Exception:
                break

    return app


class HostScreen:
    def __init__(self, width: float, height: float, ip: str):
        self.width = width
        self.height = height
        self.ip = ip

    def as_dict(self):
        return {"width": self.width, "height": self.height, "ip": self.ip}


def detect_host_screen() -> HostScreen:
    ip = os.environ.get("TOUCHBRIDGE_IP")
    if not ip:
        from .discovery import get_local_ip

        ip = get_local_ip()

    width = 1920
    height = 1080
    try:
        if sys.platform == "win32":
            from . import win32

            win32.dpi_aware()
            return HostScreen(*win32.screen_size(), ip)
        import Quartz

        main_display = Quartz.CGMainDisplayID()
        width = Quartz.CGDisplayPixelsWide(main_display)
        height = Quartz.CGDisplayPixelsHigh(main_display)
    except Exception:
        pass
    return HostScreen(width, height, ip)
