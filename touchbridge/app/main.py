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
from pydantic import ValidationError

from .actions import MacActions, get_actions
from .calibration import CalibrationState
from .config import Settings, generate_token
from .dashboard import DashboardStore
from .devices import DeviceStore
from .discovery import ascii_qr, pairing_url
from .hostwidgets import HostWidgets
from . import momentum as inertia
from .input.base import get_backend
from .input.windows_touch import make_touch_pointer
from .protocol import (
    ButtonsMessage,
    ConfigMessage,
    HelloMessage,
    Mode,
    PingMessage,
    PongMessage,
    ScreenMode,
    ScrollEndMessage,
    ScrollMessage,
    ScrollStopMessage,
    TouchMessage,
    WinAck,
    WinInput,
    WinList,
    WinOpen,
    WinSize,
    WinTabs,
    WinView,
)
from .session import SessionManager
from .settings_store import SettingsStore
from .tablet import TabletMode
from .windowview import get_window_host
from .windowview.base import SCREEN_ID, View
from .windowview.inputs import WindowInput
from .windowview.stream import GONE, WindowStream, pack_thumb
from .windowview.watch import TabWatcher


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


LOST_CONTROL = "Un altro dispositivo ha il controllo"
HOST_ERROR = "Errore del computer, riprova"
SWITCHED_OFF = "Finestre spente dal computer"  # client.js turns it into its own hint
WINDOW_MESSAGES = ("win_list", "win_open", "win_view", "win_size", "win_ack", "win_input", "win_close",
                   "win_tabs")


def create_app(settings: Settings, actions: Optional[MacActions] = None,
               widgets: Optional[HostWidgets] = None, window_host=None,
               touch_pointer=None, tablet=None) -> FastAPI:
    actions = actions or get_actions()
    widgets = widgets or HostWidgets()
    # Only built here, never asked to capture: that waits for a device to open a window.
    host = window_host if window_host is not None else get_window_host()
    asking: dict = {}  # session id -> widget questions still being answered
    cleanups: set = set()  # window cleanups of closed sockets, kept until they finish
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
    store = SettingsStore(settings.settings_file)
    mode_state = Mode.touchpad
    sensitivity = 1.6  # bumped up so phone pad spans the host screen more easily
    smoothing = 0.08

    host_screen = detect_host_screen()

    def log_event(msg: str):
        if settings.debug:
            print(msg)

    # Real touches and tablet mode exist only on Windows (tablet mode only on 10): None or idle elsewhere.
    if touch_pointer is None:
        touch_pointer = make_touch_pointer(backend)
    if tablet is None:
        tablet = TabletMode(store, log=log_event)
    tablet.leave()  # tablet mode left on by a crash goes back as it was

    def pointer_for(session):
        """Real touches for a device in screen mode, the mouse otherwise."""
        return touch_pointer if session.screen_on and touch_pointer is not None else backend

    async def release_held(session) -> None:
        """Buttons a device was holding are released where they were pressed. Taken and
        cleared here on the loop, so two releases never overlap nor send an up twice."""
        mouse = pointer_for(session)
        held, session.held = set(session.held), set()
        if held:
            await asyncio.to_thread(lambda: [mouse.mouse_up(button) for button in held])

    def end_fingers(session) -> None:
        """The fingers' scroll ends: its open phase is closed with ended."""
        timer, session.scroll_timer = session.scroll_timer, None
        if timer is not None:
            timer.cancel()
            backend.scroll_phase(0, 0, "ended")

    def scroll_failed(exc: Exception) -> None:
        log_event(f"[scroll] failed: {type(exc).__name__}")

    def stop_momentum(session) -> None:
        if session.momentum is not None:
            session.momentum.stop()

    def safely(stop, session) -> None:
        """A refused ended or momentum_end is only noted: what the caller does next must still happen."""
        try:
            stop(session)
        except Exception as exc:
            scroll_failed(exc)

    def stop_scrolling(session) -> None:
        """Whatever scroll the session has going stops, closed with its phase."""
        for stop in (end_fingers, stop_momentum):
            safely(stop, session)

    async def lift_everything():
        for session in list(session_mgr.sessions.values()):
            stop_scrolling(session)
        if touch_pointer is not None:
            await asyncio.to_thread(touch_pointer.release)
        await asyncio.to_thread(tablet.leave)

    app.add_event_handler("shutdown", lift_everything)  # on_event("shutdown") without its warning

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

    def windows_on() -> bool:
        # With --insecure-open anyone on the network could see the screen: Finestre stays off.
        return False if settings.insecure_open else bool(store.get("windows_enabled", False))

    async def close_window(session, reason: Optional[str] = None) -> None:
        """Stop the stream and the input of a session; the input releases a held button."""
        stream, win_input, task = session.stream, session.win_input, session.win_task
        session.stream = session.win_input = session.win_task = None
        if stream is not None:
            await stream.close(reason)
        await stop_input(win_input, task)

    async def stop_input(win_input, task) -> None:
        if win_input is not None:
            await win_input.close()
        await stop_task(task)  # normally already ended by close()

    def window_gone(session) -> None:
        """The stream stopped by itself (window gone, capture failed): the device may
        never say more, so the input stops now and a held button is released."""
        win_input, task = session.win_input, session.win_task
        session.win_input = session.win_task = None
        if win_input is None and task is None:
            return
        cleanup = asyncio.create_task(stop_input(win_input, task))
        cleanups.add(cleanup)
        cleanup.add_done_callback(cleanups.discard)

    async def stop_task(task) -> None:
        while task is not None and not task.done():  # a cancel can be swallowed: ask again
            task.cancel()
            await asyncio.wait({task}, timeout=0.1)

    async def stop_thumbs(session) -> None:
        task, session.thumbs_task = session.thumbs_task, None
        await stop_task(task)

    async def stop_watcher(session) -> None:
        watcher, task = session.watcher, session.watch_task
        session.watcher = session.watch_task = None
        if watcher is not None:
            await watcher.close()
        await stop_task(task)

    async def end_windows(session, reason: Optional[str] = None, keep_screen: bool = False) -> None:
        """Everything Finestre does for a session stops: thumbnails, watcher, stream, input,
        and the screen mode too unless asked to keep it."""
        await stop_thumbs(session)
        await stop_watcher(session)
        await close_window(session, reason)
        if not keep_screen:
            await leave_screen(session)

    async def let_go(session) -> None:
        """A device leaves: its scroll ends and its buttons are released, then everything it had stops."""
        stop_scrolling(session)
        try:
            await release_held(session)
        except Exception as exc:  # nobody is left to tell: note it and stop the rest anyway
            log_event(f"[mouse] release failed: {type(exc).__name__}")
        finally:  # a failed release must not leave the capture running
            await end_windows(session)

    async def leave_screen(session) -> None:
        """Out of the screen mode: the screen stream stops, a finger is lifted, and tablet mode
        goes back once no device is in screen mode any more."""
        if session.stream is not None and session.stream.win_id == SCREEN_ID:
            await close_window(session)
        if not session.screen_on:
            return
        await release_held(session)  # where they were pressed: before the switch
        session.screen_on = False
        if touch_pointer is not None:
            await asyncio.to_thread(touch_pointer.release)
        if not any(s.screen_on for s in session_mgr.sessions.values()):
            await asyncio.to_thread(tablet.leave)

    async def send_thumbs(ids, width: int, send_bytes) -> None:
        """One thumbnail per window, in the order of the list; a gone window is skipped."""
        try:
            for win_id in ids:
                try:
                    thumb = await asyncio.to_thread(host.thumbnail, win_id, width)
                except Exception as exc:  # e.g. the window closed mid call: skip only that one
                    log_event(f"[window] thumb failed: {type(exc).__name__}")
                    continue
                if thumb is not None:
                    await send_bytes(pack_thumb(win_id, thumb.width, thumb.height, thumb.jpeg))
        except Exception as exc:  # the socket went away
            log_event(f"[window] thumbs failed: {type(exc).__name__}")

    async def stop_all_windows(reason: str) -> None:
        for session in list(session_mgr.sessions.values()):
            # Real touches and tablet mode stay: the Touchscreen goes on without the picture.
            await end_windows(session, reason, keep_screen=True)

    @app.get("/api/windows", dependencies=[Depends(require_admin)])
    async def api_windows():
        return {"enabled": windows_on(), "locked": settings.insecure_open,
                "permitted": host.permitted(), "supported": host.supported(), "screen": host.has_screen()}

    @app.post("/api/windows", dependencies=[Depends(require_local)])
    async def api_windows_set(payload: dict):
        """Only the person at the computer decides whether devices may see its windows."""
        if settings.insecure_open:
            raise HTTPException(status_code=409, detail="locked while --insecure-open is on")
        enabled = payload.get("enabled") is True
        store.set("windows_enabled", enabled)
        if enabled and not host.permitted():
            host.request_permission()
        if not enabled:
            await stop_all_windows(SWITCHED_OFF)
        return {"ok": True, "enabled": enabled}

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
            stop_scrolling(session)
            await release_held(session)
            await end_windows(session)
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
                    stop_scrolling(other)
                    await release_held(other)
                    await end_windows(other, LOST_CONTROL)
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
            # In its own task: this handler may itself be cancelled while it cleans up,
            # and the capture must stop and a held finger be lifted all the same.
            closing = asyncio.create_task(let_go(session))
            cleanups.add(closing)
            closing.add_done_callback(cleanups.discard)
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
                    stop_scrolling(stale)
                    await release_held(stale)
                    await end_windows(stale)
                    await send_config(session)
        elif msg_type == "touch":
            touch = TouchMessage(**data)
            if settings.require_token and not session.paired:
                return
            if not session_mgr.is_active(session.id):
                return
            stop_scrolling(session)
            if touch.mode == Mode.touchpad:
                dx = clamp_delta(touch.dx or 0.0)
                dy = clamp_delta(touch.dy or 0.0)
                backend.move_relative(dx * sensitivity, dy * sensitivity)
                log_event(f"[touchpad] sid={session.id[:8]} dx={dx:.2f} dy={dy:.2f}")
            else:
                # Touchscreen absolute mapping; real touches in screen mode
                mouse = pointer_for(session)
                if touch.x is not None and touch.y is not None:
                    ux = min(max(touch.x, 0.0), 1.0)
                    uy = min(max(touch.y, 0.0), 1.0)
                    if calibration.is_ready():
                        abs_x, abs_y = calibration.map_point(ux, uy)
                    else:
                        abs_x = ux * host_screen.width
                        abs_y = uy * host_screen.height
                    mouse.move_absolute(abs_x, abs_y)
                    log_event(f"[touchscreen] sid={session.id[:8]} x={abs_x:.1f} y={abs_y:.1f}")
                if touch.action == "down":
                    mouse.mouse_down("left")
                    session.held.add("left")
                    log_event(f"[mouse] down left sid={session.id[:8]}")
                elif touch.action == "up":
                    mouse.mouse_up("left")
                    session.held.discard("left")
                    log_event(f"[mouse] up left sid={session.id[:8]}")
        elif msg_type == "buttons":
            btn = ButtonsMessage(**data)
            if settings.require_token and not session.paired:
                return
            if not session_mgr.is_active(session.id):
                return
            stop_scrolling(session)
            # Trascina's left button is the touchscreen's own: a real touch in screen mode,
            # so release_held lifts it on the same pointer. Clicks stay on the mouse.
            pressed = pointer_for(session) if btn.button == "left" else backend
            if btn.action == "click":
                backend.click(btn.button)
                session.held.discard(btn.button)
                log_event(f"[click] {btn.button} sid={session.id[:8]}")
            elif btn.action == "down":
                pressed.mouse_down(btn.button)
                session.held.add(btn.button)
                log_event(f"[mouse] down {btn.button} sid={session.id[:8]}")
            elif btn.action == "up":
                pressed.mouse_up(btn.button)
                session.held.discard(btn.button)
                log_event(f"[mouse] up {btn.button} sid={session.id[:8]}")
        elif msg_type == "scroll":
            scroll = ScrollMessage(**data)
            if settings.require_token and not session.paired:
                return
            if not session_mgr.is_active(session.id):
                return
            safely(stop_momentum, session)
            timer, session.scroll_timer = session.scroll_timer, None
            if timer is not None:
                timer.cancel()
            try:
                # The first scroll after a pause begins a trackpad gesture; the rest change it.
                backend.scroll_phase(scroll.dx, scroll.dy, "began" if timer is None else "changed")
            finally:  # even refused, the phase may be open: a pause or letting go still ends it
                session.scroll_timer = asyncio.get_running_loop().call_later(
                    inertia.SCROLL_GAP, stop_scrolling, session)  # fingers lifted with no scroll_end
            log_event(f"[scroll] dx={scroll.dx:.2f} dy={scroll.dy:.2f} sid={session.id[:8]}")
        elif msg_type == "scroll_end":
            end = ScrollEndMessage(**data)
            if settings.require_token and not session.paired:
                return
            if not session_mgr.is_active(session.id):
                return
            safely(end_fingers, session)
            if session.momentum is None:
                session.momentum = inertia.Momentum(backend.scroll_phase, on_error=scroll_failed)
            moving = session.momentum.start(end.vx, end.vy)
            log_event(f"[scroll] end vx={end.vx:.0f} vy={end.vy:.0f} momentum={moving} sid={session.id[:8]}")
        elif msg_type == "scroll_stop":
            ScrollStopMessage(**data)
            if settings.require_token and not session.paired:
                return
            if not session_mgr.is_active(session.id):
                return
            stop_momentum(session)
            log_event(f"[scroll] stop sid={session.id[:8]}")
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
        elif msg_type in WINDOW_MESSAGES:
            if settings.require_token and not session.paired:
                return
            if not session_mgr.is_active(session.id):
                return
            log_event(f"[window] {msg_type}")  # never titles nor typed text
            if msg_type == "win_input":
                stop_scrolling(session)  # a touch in the screen view stops the Mouse page's scroll
            try:
                await handle_window(msg_type, data, session, websocket)
            except ValidationError:
                return
            except Exception as exc:  # Quartz or AX failed: the socket stays up
                log_event(f"[window] {msg_type} failed: {type(exc).__name__}")
                try:
                    await websocket.send_json({"type": "win_error", "text": HOST_ERROR})
                except Exception:
                    pass
        elif msg_type == "screen":
            if settings.require_token and not session.paired:
                return
            if not session_mgr.is_active(session.id):
                return
            stop_scrolling(session)  # the Touchscreen tab or the screen view: the scroll is left behind
            try:
                screen = ScreenMode(**data)
            except ValidationError:
                return
            log_event(f"[screen] {'on' if screen.on else 'off'}")
            if not screen.on:
                await leave_screen(session)
                return
            if not session.screen_on:
                # A button held on the mouse is released there: its up would go to the touches.
                await release_held(session)
            session.screen_on = True
            await asyncio.to_thread(tablet.enter)
            if not any(s.screen_on for s in session_mgr.sessions.values()):
                await asyncio.to_thread(tablet.leave)  # left screen mode while tablet mode came on
            await websocket.send_json({  # "on" false: control went away meanwhile
                "type": "screen", "on": session.screen_on, "enabled": windows_on(),
                "permitted": await asyncio.to_thread(host.permitted),
                "available": host.has_screen(), "touch": touch_pointer is not None})
        elif msg_type == "pong":
            pong = PongMessage(**data)
            rtt = time.time() - pong.t0
            await session_mgr.record_rtt(session.id, rtt)
        else:
            # ignore unknown
            if settings.debug:
                print(f"Unknown message: {data}")

    async def handle_window(msg_type: str, data: dict, session, websocket: WebSocket):
        if not windows_on():
            if msg_type == "win_list":
                await websocket.send_json({"type": "win_list", "windows": [], "enabled": False,
                                           "permitted": await asyncio.to_thread(host.permitted),
                                           "supported": host.supported()})
            return
        if msg_type == "win_list":
            msg = WinList(**data)
            await stop_thumbs(session)  # a new list: the thumbnails of the old one are not wanted
            permitted = await asyncio.to_thread(host.permitted)
            windows = await asyncio.to_thread(host.list) if permitted else []
            await websocket.send_json({
                "type": "win_list",
                "windows": [{"id": w.id, "app": w.app, "title": w.label()} for w in windows],
                "enabled": True, "permitted": permitted, "supported": host.supported()})
            # still allowed after the awaits: control or the switch may have gone meanwhile
            if msg.thumbs > 0 and windows and session_mgr.is_active(session.id) and windows_on():
                session.thumbs_task = asyncio.create_task(
                    send_thumbs([w.id for w in windows], msg.thumbs, websocket.send_bytes))
        elif msg_type == "win_tabs":
            msg = WinTabs(**data)
            if not msg.ids:  # screen off or page left: thumbnails and watcher both stop
                await stop_thumbs(session)
                await stop_watcher(session)
                return
            if session.watch_task is None or session.watch_task.done():  # none yet, or its socket failed
                session.watcher = TabWatcher(host, websocket.send_json, log=log_event)
                session.watch_task = asyncio.create_task(session.watcher.run())
            session.watcher.set_tabs(msg.ids, msg.active)
        elif msg_type == "win_open":
            msg = WinOpen(**data)
            await stop_thumbs(session)
            if msg.id == SCREEN_ID:
                # The main screen: only in screen mode, and never in the list.
                allowed = session.screen_on and host.has_screen()
            else:
                # Only a window the computer lists right now, even after the page was reloaded.
                allowed = msg.id in {w.id for w in await asyncio.to_thread(host.list)}
            if not allowed:
                await websocket.send_json({"type": "win_error", "text": GONE})
                return
            # A new window starts with a fresh input: a button held on the old one is released.
            old_input, old_task = session.win_input, session.win_task
            mouse = pointer_for(session) if msg.id == SCREEN_ID else backend
            session.win_input = WindowInput(host, mouse, websocket.send_json)
            session.win_task = asyncio.create_task(session.win_input.run())
            await stop_input(old_input, old_task)
            if not session_mgr.is_active(session.id) or not windows_on():
                await close_window(session)  # control or the switch went away meanwhile
                return
            if session.stream is None:
                session.stream = WindowStream(host, websocket.send_bytes, websocket.send_json,
                                              on_gone=lambda: window_gone(session), log=log_event)
            await session.stream.open(msg.id, msg.maxw)
        elif msg_type == "win_close":
            await close_window(session)
        elif session.stream is None:
            return  # nothing open: view, size, ack and input have nowhere to go
        elif msg_type == "win_view":
            msg = WinView(**data)
            session.stream.set_view(View(msg.x, msg.y, msg.w, msg.h), msg.s)
        elif msg_type == "win_size":
            session.stream.set_size(WinSize(**data).maxw)
        elif msg_type == "win_ack":
            session.stream.ack(WinAck(**data).n)
        elif msg_type == "win_input":
            msg = WinInput(**data)
            if session.stream.win_id is not None and session.win_input is not None:
                session.win_input.submit(session.stream.win_id, msg)
                session.stream.poke()  # the window will likely change: look again soon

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
