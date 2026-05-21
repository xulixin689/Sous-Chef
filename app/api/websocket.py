import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import TypeAdapter, ValidationError

from app.config import settings
from app.core.events import (
    activity_event,
    done_event,
    error_event,
    memory_summary_event,
    rag_results_event,
    tool_result_event,
    token_event,
)
from app.core.session_manager import session_manager
from app.memory import MemorySourceEntry, extract_memory_updates, inspect_memory
from app.memory.schemas import LongTermUserMemory, UserProfileMemory
from app.rag.retriever import LexicalRetriever
from app.schemas import (
    ClientMessage,
    DebugCancelTimerMessage,
    DebugFreeBurnerMessage,
    DebugFreeOvenMessage,
    DebugOccupyBurnerMessage,
    DebugQueryEquipmentMessage,
    DebugQueryTimersMessage,
    DebugRetrieveMessage,
    DebugSetBurnerCountMessage,
    DebugSetOvenMessage,
    DebugStartTimerMessage,
    UserMessage,
)
from app.tools import (
    cancel_timer,
    free_burner,
    free_oven,
    occupy_burner,
    query_equipment,
    query_timers,
    refresh_timers,
    retrieve_recipes_tool,
    retrieve_techniques_tool,
    set_retriever as set_tool_retriever,
    set_burner_count,
    set_oven,
    start_timer,
)
from app.tools.schemas import ToolResult


router = APIRouter()
client_message_adapter = TypeAdapter(ClientMessage)


def _split_for_streaming(text: str) -> list[str]:
    words = text.split()
    return [f"{word} " if index < len(words) - 1 else word for index, word in enumerate(words)]


def set_rag_retriever(retriever: LexicalRetriever) -> None:
    set_tool_retriever(retriever)


@router.websocket("/ws/{user_id}")
async def websocket_endpoint(websocket: WebSocket, user_id: str) -> None:
    await session_manager.connect(user_id, websocket)
    try:
        while True:
            payload = await websocket.receive_json()
            try:
                message = client_message_adapter.validate_python(payload)
            except ValidationError:
                await websocket.send_json(error_event("Invalid message payload"))
                continue

            if message.type == "memory_inspector":
                summary = inspect_memory(user_id, session_manager.store)
                await websocket.send_json(memory_summary_event(summary))
                continue

            if isinstance(message, DebugRetrieveMessage):
                result = (
                    retrieve_recipes_tool(message.query, top_k=5)
                    if message.corpus == "recipes"
                    else retrieve_techniques_tool(message.query, top_k=5)
                )
                await _emit_tool_result(websocket, result)
                await websocket.send_json(rag_results_event(message.corpus, result.data["results"]))
                continue

            if isinstance(message, DebugStartTimerMessage):
                await _emit_tool_result(
                    websocket,
                    start_timer(
                        user_id,
                        message.name,
                        message.duration_seconds,
                        dish_id=message.dish_id,
                        step_id=message.step_id,
                        step_label=message.step_label,
                    ),
                )
                continue

            if isinstance(message, DebugQueryTimersMessage):
                await _emit_tool_result(websocket, query_timers(user_id))
                continue

            if isinstance(message, DebugCancelTimerMessage):
                await _emit_tool_result(websocket, cancel_timer(user_id, message.timer_id))
                continue

            if isinstance(message, DebugSetOvenMessage):
                await _emit_tool_result(
                    websocket,
                    set_oven(
                        user_id,
                        message.status,
                        temp_f=message.temp_f,
                        dish_id=message.dish_id,
                        step_id=message.step_id,
                        step_label=message.step_label,
                    ),
                )
                continue

            if isinstance(message, DebugFreeOvenMessage):
                await _emit_tool_result(websocket, free_oven(user_id))
                continue

            if isinstance(message, DebugOccupyBurnerMessage):
                await _emit_tool_result(
                    websocket,
                    occupy_burner(
                        user_id,
                        message.burner_id,
                        dish_id=message.dish_id,
                        step_id=message.step_id,
                        step_label=message.step_label,
                    ),
                )
                continue

            if isinstance(message, DebugFreeBurnerMessage):
                await _emit_tool_result(websocket, free_burner(user_id, message.burner_id))
                continue

            if isinstance(message, DebugSetBurnerCountMessage):
                await _emit_tool_result(websocket, set_burner_count(user_id, message.count))
                continue

            if isinstance(message, DebugQueryEquipmentMessage):
                await _emit_tool_result(websocket, query_equipment(user_id))
                continue

            if not isinstance(message, UserMessage):
                await websocket.send_json(error_event("Unsupported message type"))
                continue

            timer_refresh_result = refresh_timers(user_id)
            for activity in timer_refresh_result.activity_messages:
                await websocket.send_json(activity_event(activity))

            session_manager.append_turn(user_id, "user", message.text)
            await websocket.send_json(activity_event("[System] Received user message"))
            for activity_message in _apply_rule_based_memory_updates(user_id, message.text):
                await websocket.send_json(activity_event(activity_message))

            for chunk in _split_for_streaming(settings.fake_response):
                await websocket.send_json(token_event(chunk))
                await asyncio.sleep(settings.stream_delay_seconds)

            session_manager.append_turn(user_id, "assistant", settings.fake_response)
            await websocket.send_json(done_event())
    except WebSocketDisconnect:
        session_manager.disconnect(user_id, websocket)


def _apply_rule_based_memory_updates(user_id: str, text: str) -> list[str]:
    extraction_result = extract_memory_updates(text)
    profile = session_manager.store.load_or_create_profile(user_id)
    long_term = session_manager.store.load_or_create_long_term(user_id)
    profile_changed = _apply_profile_updates(user_id, profile, extraction_result)
    long_term_changed = _apply_long_term_updates(long_term, extraction_result)

    if profile_changed:
        session_manager.store.save_profile(user_id, profile)
    if long_term_changed:
        session_manager.store.save_long_term(user_id, long_term)

    return extraction_result.activity_messages


def _apply_profile_updates(user_id: str, profile: UserProfileMemory, extraction_result) -> bool:
    changed = False
    source_by_key = {
        (entry.field_name, entry.value.lower()): entry for entry in extraction_result.profile_sources
    }

    for allergy in extraction_result.profile_updates.allergies:
        if _append_unique(profile.allergies, allergy):
            source_entry = source_by_key.get(("allergies", allergy.lower()))
            _append_memory_source(
                user_id,
                profile,
                "allergies",
                allergy,
                source_entry.source if source_entry else "stated_by_user",
                source_entry.confidence if source_entry else 1.0,
            )
            changed = True

    for restriction in extraction_result.profile_updates.dietary_restrictions:
        if _append_unique(profile.dietary_restrictions, restriction):
            _append_memory_source(user_id, profile, "dietary_restrictions", restriction, "stated_by_user", 1.0)
            changed = True

    for preference in extraction_result.profile_updates.stable_preferences:
        if _append_unique(profile.stable_preferences, preference):
            _append_memory_source(user_id, profile, "stable_preferences", preference, "stated_by_user", 1.0)
            changed = True

    for equipment_fact in extraction_result.profile_updates.equipment:
        if _append_unique(profile.equipment, equipment_fact):
            _append_memory_source(user_id, profile, "equipment", equipment_fact, "stated_by_user", 1.0)
            changed = True

    skill_level = extraction_result.profile_updates.skill_level
    if skill_level and profile.skill_level != skill_level:
        profile.skill_level = skill_level
        _append_memory_source(user_id, profile, "skill_level", skill_level, "stated_by_user", 1.0)
        changed = True

    return changed


def _apply_long_term_updates(long_term: LongTermUserMemory, extraction_result) -> bool:
    changed = False
    for meal in extraction_result.long_term_updates.past_meals:
        changed = _append_unique(long_term.past_meals, meal) or changed
    for outcome in extraction_result.long_term_updates.outcomes:
        changed = _append_unique(long_term.outcomes, outcome) or changed
    for mistake in extraction_result.long_term_updates.repeated_mistakes:
        changed = _append_unique(long_term.repeated_mistakes, mistake) or changed
    for issue in extraction_result.long_term_updates.prior_cooking_issues:
        changed = _append_unique(long_term.prior_cooking_issues, issue) or changed
    return changed


def _append_memory_source(
    user_id: str,
    profile: UserProfileMemory,
    field_name: str,
    value: str,
    source: str,
    confidence: float,
) -> None:
    for source_entry in profile.memory_sources:
        if source_entry.field_name == field_name and source_entry.value.lower() == value.lower():
            return

    profile.memory_sources.append(
        MemorySourceEntry(
            user_id=user_id,
            field_name=field_name,
            value=value,
            source=source,
            confidence=confidence,
        )
    )


def _append_unique(items: list[str], value: str) -> bool:
    normalized_items = {item.lower() for item in items}
    if value.lower() in normalized_items:
        return False
    items.append(value)
    return True


async def _emit_tool_result(websocket: WebSocket, result: ToolResult) -> None:
    for message in result.activity_messages:
        await websocket.send_json(activity_event(message))
    await websocket.send_json(tool_result_event(result.model_dump(mode="json")))
