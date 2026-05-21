from typing import Literal, Union

from pydantic import BaseModel


class UserMessage(BaseModel):
    type: Literal["user_message"]
    text: str


class MemoryInspectorMessage(BaseModel):
    type: Literal["memory_inspector"]


class DebugRetrieveMessage(BaseModel):
    type: Literal["debug_retrieve"]
    corpus: Literal["recipes", "techniques"]
    query: str


class DebugStartTimerMessage(BaseModel):
    type: Literal["debug_start_timer"]
    name: str
    duration_seconds: int
    dish_id: str | None = None
    step_id: str | None = None
    step_label: str | None = None


class DebugQueryTimersMessage(BaseModel):
    type: Literal["debug_query_timers"]


class DebugCancelTimerMessage(BaseModel):
    type: Literal["debug_cancel_timer"]
    timer_id: str


class DebugSetOvenMessage(BaseModel):
    type: Literal["debug_set_oven"]
    status: Literal["free", "preheating", "occupied", "unknown"]
    temp_f: int | None = None
    dish_id: str | None = None
    step_id: str | None = None
    step_label: str | None = None


class DebugFreeOvenMessage(BaseModel):
    type: Literal["debug_free_oven"]


class DebugOccupyBurnerMessage(BaseModel):
    type: Literal["debug_occupy_burner"]
    burner_id: int
    dish_id: str | None = None
    step_id: str | None = None
    step_label: str | None = None


class DebugFreeBurnerMessage(BaseModel):
    type: Literal["debug_free_burner"]
    burner_id: int


class DebugSetBurnerCountMessage(BaseModel):
    type: Literal["debug_set_burner_count"]
    count: int


class DebugQueryEquipmentMessage(BaseModel):
    type: Literal["debug_query_equipment"]


ClientMessage = Union[
    UserMessage,
    MemoryInspectorMessage,
    DebugRetrieveMessage,
    DebugStartTimerMessage,
    DebugQueryTimersMessage,
    DebugCancelTimerMessage,
    DebugSetOvenMessage,
    DebugFreeOvenMessage,
    DebugOccupyBurnerMessage,
    DebugFreeBurnerMessage,
    DebugSetBurnerCountMessage,
    DebugQueryEquipmentMessage,
]
