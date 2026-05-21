import time

from app.core.session_manager import session_manager
from app.memory.schemas import SessionBurnerState
from app.tools.schemas import ToolResult, failure_result, success_result


def query_equipment(user_id: str) -> ToolResult:
    session = session_manager.get_session(user_id)
    _sync_equipment_placeholder(user_id)
    session_manager.save_session(user_id)
    return success_result(
        "equipment.query",
        {"equipment": session.equipment.model_dump(mode="json")},
    )


def set_oven(
    user_id: str,
    status: str,
    temp_f: int | None = None,
    dish_id: str | None = None,
    step_id: str | None = None,
    step_label: str | None = None,
) -> ToolResult:
    session = session_manager.get_session(user_id)
    oven = session.equipment.oven
    oven.status = status
    oven.temp_f = temp_f
    oven.dish_id = dish_id
    oven.step_id = step_id
    oven.step_label = step_label
    oven.since_epoch = time.time()
    _sync_equipment_placeholder(user_id)
    session_manager.save_session(user_id)

    if status == "preheating":
        activity = f"[Equipment] Oven set to preheating at {temp_f}F"
    elif status == "occupied":
        activity = f"[Equipment] Oven occupied by {dish_id or 'unassigned'} / {step_id or 'unassigned'}"
    else:
        activity = f"[Equipment] Oven set to {status}"

    return success_result(
        "equipment.set_oven",
        {"oven": oven.model_dump(mode="json")},
        activity_messages=[activity],
    )


def free_oven(user_id: str) -> ToolResult:
    session = session_manager.get_session(user_id)
    oven = session.equipment.oven
    if oven.status == "free":
        return success_result(
            "equipment.free_oven",
            {"oven": oven.model_dump(mode="json")},
            activity_messages=["[Equipment] Oven was already free; no state change."],
            warnings=["Oven was already free."],
        )

    oven.status = "free"
    oven.temp_f = None
    oven.dish_id = None
    oven.step_id = None
    oven.step_label = None
    oven.since_epoch = time.time()
    _sync_equipment_placeholder(user_id)
    session_manager.save_session(user_id)
    return success_result(
        "equipment.free_oven",
        {"oven": oven.model_dump(mode="json")},
        activity_messages=["[Equipment] Oven freed"],
    )


def occupy_burner(
    user_id: str,
    burner_id: int,
    dish_id: str | None = None,
    step_id: str | None = None,
    step_label: str | None = None,
) -> ToolResult:
    burner = _find_burner(user_id, burner_id)
    if not burner:
        return failure_result("equipment.occupy_burner", f"Burner {burner_id} not found")

    burner.status = "occupied"
    burner.dish_id = dish_id
    burner.step_id = step_id
    burner.step_label = step_label
    burner.since_epoch = time.time()
    _sync_equipment_placeholder(user_id)
    session_manager.save_session(user_id)
    return success_result(
        "equipment.occupy_burner",
        {"burner": burner.model_dump(mode="json")},
        activity_messages=[f"[Equipment] Burner {burner_id} occupied by {dish_id or 'unassigned'} / {step_id or 'unassigned'}"],
    )


def free_burner(user_id: str, burner_id: int) -> ToolResult:
    burner = _find_burner(user_id, burner_id)
    if not burner:
        return failure_result("equipment.free_burner", f"Burner {burner_id} not found")

    if burner.status == "free":
        return success_result(
            "equipment.free_burner",
            {"burner": burner.model_dump(mode="json")},
            activity_messages=[f"[Equipment] Burner {burner_id} was already free; no state change."],
            warnings=[f"Burner {burner_id} was already free."],
        )

    burner.status = "free"
    burner.dish_id = None
    burner.step_id = None
    burner.step_label = None
    burner.since_epoch = time.time()
    _sync_equipment_placeholder(user_id)
    session_manager.save_session(user_id)
    return success_result(
        "equipment.free_burner",
        {"burner": burner.model_dump(mode="json")},
        activity_messages=[f"[Equipment] Burner {burner_id} freed"],
    )


def set_burner_count(user_id: str, count: int) -> ToolResult:
    if count <= 0:
        return failure_result("equipment.set_burner_count", "count must be positive")

    session = session_manager.get_session(user_id)
    burners = sorted(session.equipment.burners, key=lambda burner: burner.burner_id)
    current_count = len(burners)
    occupied_burners = [burner for burner in burners if burner.status == "occupied"]
    free_burners = [burner for burner in burners if burner.status != "occupied"]
    occupied_count = len(occupied_burners)

    if count < current_count:
        if occupied_count > count:
            warning = (
                f"Cannot set burner count to {count} because {occupied_count} burners are currently occupied. "
                "Free burners first."
            )
            return failure_result(
                "equipment.set_burner_count",
                "Cannot reduce burner count below the number of occupied burners",
                warnings=[warning],
                data={"equipment": session.equipment.model_dump(mode="json")},
            )

        kept_free_burners = sorted(free_burners, key=lambda burner: burner.burner_id)[: count - occupied_count]
        session.equipment.burners = sorted(
            occupied_burners + kept_free_burners,
            key=lambda burner: burner.burner_id,
        )
    elif count > current_count:
        used_ids = {burner.burner_id for burner in burners}
        next_id = 1
        while len(session.equipment.burners) < count:
            if next_id not in used_ids:
                session.equipment.burners.append(SessionBurnerState(burner_id=next_id))
                used_ids.add(next_id)
            next_id += 1
        session.equipment.burners = sorted(session.equipment.burners, key=lambda burner: burner.burner_id)

    _sync_equipment_placeholder(user_id)
    session_manager.save_session(user_id)

    warnings: list[str] = []
    occupied_ids = [burner.burner_id for burner in session.equipment.burners if burner.status == "occupied"]
    if occupied_ids and occupied_ids != list(range(occupied_ids[0], occupied_ids[0] + len(occupied_ids))):
        warnings.append(
            f"Burner count set to {count}; preserved occupied burners {', '.join(str(burner_id) for burner_id in occupied_ids)}."
        )

    return success_result(
        "equipment.set_burner_count",
        {"equipment": session.equipment.model_dump(mode="json")},
        activity_messages=[f"[Equipment] Burner count set to {count}"],
        warnings=warnings,
    )


def _find_burner(user_id: str, burner_id: int) -> SessionBurnerState | None:
    session = session_manager.get_session(user_id)
    return next((burner for burner in session.equipment.burners if burner.burner_id == burner_id), None)


def _sync_equipment_placeholder(user_id: str) -> None:
    session = session_manager.get_session(user_id)
    oven = session.equipment.oven
    occupied_burners = [str(burner.burner_id) for burner in session.equipment.burners if burner.status == "occupied"]

    if oven.status == "free" and not occupied_burners:
        session.equipment_state = "not yet set"
        return

    parts: list[str] = []
    if oven.status != "free":
        if oven.temp_f:
            parts.append(f"oven {oven.status} at {oven.temp_f}F")
        else:
            parts.append(f"oven {oven.status}")
    if occupied_burners:
        parts.append(f"occupied burners: {', '.join(occupied_burners)}")
    session.equipment_state = "; ".join(parts) if parts else "not yet set"
