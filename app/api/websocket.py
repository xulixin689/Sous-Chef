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
    token_event,
)
from app.core.session_manager import session_manager
from app.memory import MemorySourceEntry, extract_memory_updates, inspect_memory
from app.memory.schemas import LongTermUserMemory, UserProfileMemory
from app.rag.retriever import LexicalRetriever
from app.schemas import ClientMessage, DebugRetrieveMessage, UserMessage


router = APIRouter()
client_message_adapter = TypeAdapter(ClientMessage)
rag_retriever = LexicalRetriever()


def _split_for_streaming(text: str) -> list[str]:
    words = text.split()
    return [f"{word} " if index < len(words) - 1 else word for index, word in enumerate(words)]


def set_rag_retriever(retriever: LexicalRetriever) -> None:
    global rag_retriever
    rag_retriever = retriever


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
                rag_retriever.reload()
                results = rag_retriever.retrieve(message.corpus, message.query, top_k=5)
                await websocket.send_json(
                    activity_event(
                        f"[RAG] Retrieved {len(results)} chunks from {message.corpus} for query: {message.query}"
                    )
                )
                await websocket.send_json(
                    rag_results_event(
                        message.corpus,
                        [result.model_dump(mode="json") for result in results],
                    )
                )
                continue

            if not isinstance(message, UserMessage):
                await websocket.send_json(error_event("Unsupported message type"))
                continue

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
