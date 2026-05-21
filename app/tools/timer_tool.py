import time
import uuid

from app.core.session_manager import session_manager
from app.memory.schemas import SessionTimer
from app.tools.schemas import ToolResult, failure_result, success_result


def start_timer(
    user_id: str,
    name: str,
    duration_seconds: int,
    dish_id: str | None = None,
    step_id: str | None = None,
    step_label: str | None = None,
) -> ToolResult:
    if duration_seconds <= 0:
        return failure_result("timer.start", "duration_seconds must be positive")

    refresh_result = refresh_timers(user_id)
    session = session_manager.get_session(user_id)
    timer = SessionTimer(
        timer_id=uuid.uuid4().hex[:8],
        name=name,
        dish_id=dish_id,
        step_id=step_id,
        step_label=step_label,
        duration_seconds=duration_seconds,
        start_time_epoch=time.time(),
        status="running",
        remaining_seconds=duration_seconds,
    )
    session.timers.append(timer)
    _sync_timer_placeholders(user_id)
    session_manager.save_session(user_id)

    activity = (
        f'[Timer] Started "{name}" for {duration_seconds}s linked to '
        f'{dish_id or "unassigned"} / {step_id or "unassigned"}'
    )
    return success_result(
        "timer.start",
        {"timer": timer.model_dump(mode="json")},
        activity_messages=refresh_result.activity_messages + [activity],
        warnings=refresh_result.warnings,
    )


def query_timers(user_id: str) -> ToolResult:
    refresh_result = refresh_timers(user_id)
    session = session_manager.get_session(user_id)
    return success_result(
        "timer.query",
        {"timers": [timer.model_dump(mode="json") for timer in session.timers]},
        activity_messages=refresh_result.activity_messages,
        warnings=refresh_result.warnings,
    )


def cancel_timer(user_id: str, timer_id: str) -> ToolResult:
    refresh_result = refresh_timers(user_id)
    session = session_manager.get_session(user_id)
    timer = next((item for item in session.timers if item.timer_id == timer_id), None)
    if not timer:
        return failure_result(
            "timer.cancel",
            f"Timer {timer_id} not found",
            activity_messages=refresh_result.activity_messages,
            warnings=refresh_result.warnings,
        )

    timer.status = "cancelled"
    timer.remaining_seconds = max(0, timer.remaining_seconds)
    _sync_timer_placeholders(user_id)
    session_manager.save_session(user_id)
    return success_result(
        "timer.cancel",
        {"timer": timer.model_dump(mode="json")},
        activity_messages=refresh_result.activity_messages + [f'[Timer] Cancelled timer "{timer.name}"'],
        warnings=refresh_result.warnings,
    )


def refresh_timers(user_id: str) -> ToolResult:
    session = session_manager.get_session(user_id)
    now = time.time()
    activity_messages: list[str] = []

    for timer in session.timers:
        if timer.status != "running":
            continue

        elapsed = int(now - timer.start_time_epoch)
        remaining = max(0, timer.duration_seconds - elapsed)
        timer.remaining_seconds = remaining
        if remaining == 0:
            timer.status = "done"
            activity_messages.append(
                f'[Timer] Timer "{timer.name}" is done; waiting for user confirmation before freeing equipment'
            )

    _sync_timer_placeholders(user_id)
    session_manager.save_session(user_id)
    return success_result(
        "timer.refresh",
        {"timers": [timer.model_dump(mode="json") for timer in session.timers]},
        activity_messages=activity_messages,
    )


def _sync_timer_placeholders(user_id: str) -> None:
    session = session_manager.get_session(user_id)
    session.active_timers = [
        f"{timer.name} ({timer.status}, {timer.remaining_seconds}s left)"
        for timer in session.timers
        if timer.status in {"running", "done"}
    ]
