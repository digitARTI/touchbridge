from enum import Enum
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, root_validator, validator


class Mode(str, Enum):
    touchpad = "touchpad"
    touchscreen = "touchscreen"


class HelloMessage(BaseModel):
    type: str = Field("hello", const=True)
    device_id: Optional[str] = None
    screen_w: Optional[int] = None
    screen_h: Optional[int] = None
    dpr: Optional[float] = None
    ua: Optional[str] = None


class TouchMessage(BaseModel):
    type: str = Field("touch", const=True)
    mode: Mode
    dx: Optional[float] = None
    dy: Optional[float] = None
    x: Optional[float] = None  # normalized 0-1
    y: Optional[float] = None  # normalized 0-1
    action: str = "move"  # move|down|up
    ts: Optional[float] = None

    @root_validator
    def validate_payload(cls, values):
        dx, dy, x, y = values.get("dx"), values.get("dy"), values.get("x"), values.get("y")
        mode = values.get("mode")
        action = values.get("action")
        if mode == Mode.touchpad and dx is None and dy is None:
            raise ValueError("touchpad mode requires dx/dy")
        if mode == Mode.touchscreen and action != "up" and (x is None or y is None):
            raise ValueError("touchscreen mode requires x/y except on up")
        return values


class ButtonsMessage(BaseModel):
    type: str = Field("buttons", const=True)
    button: str  # left|right|middle|drag
    action: str  # down|up|click|toggle
    ts: Optional[float] = None


class ScrollMessage(BaseModel):
    type: str = Field("scroll", const=True)
    dx: float = 0.0
    dy: float = 0.0
    ts: Optional[float] = None


class ScrollEndMessage(BaseModel):
    """The fingers of a scroll lifted, moving at vx, vy (CSS px/s like scroll's dx, dy, same sign)."""
    type: str = Field("scroll_end", const=True)
    vx: float = 0.0
    vy: float = 0.0
    ts: Optional[float] = None


class ScrollStopMessage(BaseModel):
    """A finger came down: the scroll still going after a flick stops."""
    type: str = Field("scroll_stop", const=True)
    ts: Optional[float] = None


class PingMessage(BaseModel):
    type: str = Field("ping", const=True)
    id: str
    t0: float


class PongMessage(BaseModel):
    type: str = Field("pong", const=True)
    id: str
    t0: float


class ConfigMessage(BaseModel):
    type: str = Field("config", const=True)
    mode: Mode = Mode.touchpad
    sensitivity: float = 1.0
    smoothing: float = 0.1
    token_required: bool = True
    calibration_ready: bool = False
    active: bool = False
    client_id: Optional[str] = None
    paired: bool = False
    apps: dict = {}  # names to write on the app keys
    widgets: bool = True  # tells a newer page that the Dashboard will be answered


WIN_KEYS = ("esc", "tab", "enter", "backspace", "left", "right", "up", "down", "a", "c", "v", "z")
WIN_CMD_KEYS = ("a", "c", "v", "z")
WIN_POINTER_KINDS = ("tap", "down", "drag", "up", "rclick", "scroll")
WIN_MAXW_MIN, WIN_MAXW_MAX = 320, 2048


def _clamp(value, low, high):
    return max(low, min(high, value))


class WinOpen(BaseModel):
    id: int
    maxw: int

    @validator("maxw")
    def clamp_maxw(cls, v):
        return _clamp(v, WIN_MAXW_MIN, WIN_MAXW_MAX)


class ScreenMode(BaseModel):
    on: bool


class WinView(BaseModel):
    x: float
    y: float
    w: float
    h: float
    s: int = Field(..., ge=0, le=65535)

    @root_validator
    def validate_view(cls, values):
        if any(k not in values for k in ("x", "y", "w", "h")):
            return values  # a field already failed
        w, h = values["w"], values["h"]
        if not (1 / 6 <= w <= 1):
            raise ValueError("w must be between 1/6 and 1")
        if abs(w - h) > 1e-3:
            raise ValueError("the view must be square")
        values["x"] = _clamp(values["x"], 0, 1 - w)
        values["y"] = _clamp(values["y"], 0, 1 - h)
        return values


class WinSize(BaseModel):
    maxw: int

    @validator("maxw")
    def clamp_maxw(cls, v):
        return _clamp(v, WIN_MAXW_MIN, WIN_MAXW_MAX)


class WinAck(BaseModel):
    n: int


class WinInput(BaseModel):
    kind: Literal["tap", "down", "drag", "up", "rclick", "scroll", "text", "key"]
    x: Optional[float] = Field(None, ge=0, le=1)
    y: Optional[float] = Field(None, ge=0, le=1)
    clicks: int = Field(1, ge=1, le=2)
    nx: float = Field(0, ge=-1, le=1)
    ny: float = Field(0, ge=-1, le=1)
    text: Optional[str] = Field(None, max_length=1000)
    k: Optional[str] = None
    cmd: bool = False

    @root_validator
    def validate_input(cls, values):
        kind = values.get("kind")
        if kind in WIN_POINTER_KINDS and (values.get("x") is None or values.get("y") is None):
            raise ValueError("this kind requires x and y")
        if kind == "text" and not values.get("text"):
            raise ValueError("text requires text")
        k = values.get("k")
        if kind == "key" and k not in WIN_KEYS:
            raise ValueError("unknown key")
        if values.get("cmd") and k not in WIN_CMD_KEYS:
            raise ValueError("cmd is only allowed with a, c, v, z")
        return values


WIN_MAX_TABS = 6
WIN_THUMBS_MIN, WIN_THUMBS_MAX = 120, 480


class WinTabs(BaseModel):
    ids: List[int]
    active: Optional[int] = None

    @validator("ids")
    def validate_ids(cls, v):
        if len(v) > WIN_MAX_TABS:
            raise ValueError("too many tabs")
        if len(set(v)) != len(v):
            raise ValueError("duplicate ids")
        return v

    @root_validator
    def validate_active(cls, values):
        ids = values.get("ids")
        active = values.get("active")
        if ids is not None and active is not None and active not in ids:
            raise ValueError("active must be one of ids")
        return values


class WinList(BaseModel):
    thumbs: int = 0

    @validator("thumbs")
    def validate_thumbs(cls, v):
        if v != 0 and not WIN_THUMBS_MIN <= v <= WIN_THUMBS_MAX:
            raise ValueError("thumbs must be 0 or 120..480")
        return v


ClientMessage = HelloMessage | TouchMessage | ButtonsMessage | ScrollMessage | ScrollEndMessage | ScrollStopMessage | PongMessage
ServerMessage = ConfigMessage | PingMessage
