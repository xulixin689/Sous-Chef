from datetime import datetime, timezone

from pydantic import BaseModel, Field


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


class TurnEntry(BaseModel):
    role: str
    text: str


class MemorySourceEntry(BaseModel):
    user_id: str = ""
    field_name: str
    value: str
    source: str
    confidence: float
    timestamp: str = Field(default_factory=utc_timestamp)


class SessionTimer(BaseModel):
    timer_id: str
    name: str
    dish_id: str | None = None
    step_id: str | None = None
    step_label: str | None = None
    duration_seconds: int
    start_time_epoch: float
    status: str
    remaining_seconds: int


class SessionOvenState(BaseModel):
    status: str = "free"
    temp_f: int | None = None
    dish_id: str | None = None
    step_id: str | None = None
    step_label: str | None = None
    since_epoch: float | None = None


class SessionBurnerState(BaseModel):
    burner_id: int
    status: str = "free"
    dish_id: str | None = None
    step_id: str | None = None
    step_label: str | None = None
    since_epoch: float | None = None


def default_burners() -> list[SessionBurnerState]:
    return [SessionBurnerState(burner_id=index) for index in range(1, 5)]


class SessionEquipmentState(BaseModel):
    oven: SessionOvenState = Field(default_factory=SessionOvenState)
    burners: list[SessionBurnerState] = Field(default_factory=default_burners)


class ShortTermSessionMemory(BaseModel):
    user_id: str = ""
    current_dishes: list[str] = Field(default_factory=list)
    plan_state: str = "No active plan yet"
    recent_turns: list[TurnEntry] = Field(default_factory=list)
    partial_outputs: list[str] = Field(default_factory=list)
    active_timers: list[str] = Field(default_factory=list)
    equipment_state: str = "not yet set"
    interrupt_history: list[str] = Field(default_factory=list)
    timers: list[SessionTimer] = Field(default_factory=list)
    equipment: SessionEquipmentState = Field(default_factory=SessionEquipmentState)


class LongTermUserMemory(BaseModel):
    user_id: str = ""
    past_meals: list[str] = Field(default_factory=list)
    outcomes: list[str] = Field(default_factory=list)
    repeated_mistakes: list[str] = Field(default_factory=list)
    prior_cooking_issues: list[str] = Field(default_factory=list)


class UserProfileMemory(BaseModel):
    user_id: str = ""
    dietary_restrictions: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    equipment: list[str] = Field(default_factory=list)
    skill_level: str | None = None
    stable_preferences: list[str] = Field(default_factory=list)
    memory_sources: list[MemorySourceEntry] = Field(default_factory=list)
