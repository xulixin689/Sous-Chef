from app.core.session_manager import session_manager
from app.memory.inspector import inspect_memory as generate_memory_summary
from app.tools.schemas import ToolResult, success_result


def read_profile(user_id: str) -> ToolResult:
    profile = session_manager.store.load_or_create_profile(user_id)
    return success_result(
        "memory.read_profile",
        {"profile": profile.model_dump(mode="json")},
        activity_messages=["[Memory] Read user profile"],
    )


def read_long_term(user_id: str) -> ToolResult:
    long_term = session_manager.store.load_or_create_long_term(user_id)
    return success_result(
        "memory.read_long_term",
        {"long_term": long_term.model_dump(mode="json")},
        activity_messages=["[Memory] Read long-term cooking memory"],
    )


def read_session(user_id: str) -> ToolResult:
    session = session_manager.get_session(user_id)
    return success_result(
        "memory.read_session",
        {"session": session.model_dump(mode="json")},
        activity_messages=["[Memory] Read session memory"],
    )


def write_profile_update(user_id: str, update: dict) -> ToolResult:
    profile = session_manager.store.load_or_create_profile(user_id)
    for key, value in update.items():
        setattr(profile, key, value)
    session_manager.store.save_profile(user_id, profile)
    return success_result(
        "memory.write_profile_update",
        {"profile": profile.model_dump(mode="json")},
        activity_messages=[f"[Memory] Wrote profile update: {', '.join(update.keys())}"],
    )


def write_long_term_update(user_id: str, update: dict) -> ToolResult:
    long_term = session_manager.store.load_or_create_long_term(user_id)
    for key, value in update.items():
        setattr(long_term, key, value)
    session_manager.store.save_long_term(user_id, long_term)
    return success_result(
        "memory.write_long_term_update",
        {"long_term": long_term.model_dump(mode="json")},
        activity_messages=[f"[Memory] Wrote long-term update: {', '.join(update.keys())}"],
    )


def write_session_update(user_id: str, update: dict) -> ToolResult:
    session = session_manager.get_session(user_id)
    for key, value in update.items():
        setattr(session, key, value)
    session_manager.save_session(user_id)
    return success_result(
        "memory.write_session_update",
        {"session": session.model_dump(mode="json")},
        activity_messages=[f"[Memory] Wrote session update: {', '.join(update.keys())}"],
    )


def inspect_memory(user_id: str) -> ToolResult:
    summary = generate_memory_summary(user_id, session_manager.store)
    return success_result(
        "memory.inspect",
        {"summary": summary},
        activity_messages=["[Memory] Generated memory inspector summary"],
    )


inspect_memory_tool = inspect_memory
