from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field, root_validator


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


ClientMessage = HelloMessage | TouchMessage | ButtonsMessage | ScrollMessage | PongMessage
ServerMessage = ConfigMessage | PingMessage
