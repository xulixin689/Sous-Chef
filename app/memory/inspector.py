from app.memory.store import MemoryStore


def inspect_memory(user_id: str, store: MemoryStore | None = None) -> str:
    active_store = store or MemoryStore()
    profile = active_store.load_or_create_profile(user_id)
    long_term = active_store.load_or_create_long_term(user_id)
    session = active_store.load_or_create_session(user_id)

    lines = [
        f"Memory for user: {profile.user_id or user_id}",
        "",
        "User Profile",
        f"- Allergies: {_format_inline_list(profile.allergies)}",
        f"- Dietary restrictions: {_format_inline_list(profile.dietary_restrictions)}",
        f"- Equipment: {_format_inline_list(profile.equipment)}",
        f"- Skill level: {profile.skill_level or 'N/A'}",
        *_format_block_list("Stable preferences", profile.stable_preferences),
        "",
        "Long-Term Cooking Memory",
        f"- Past meals: {_format_inline_list(long_term.past_meals)}",
        f"- Outcomes: {_format_inline_list(long_term.outcomes)}",
        *_format_block_list("Repeated mistakes", long_term.repeated_mistakes),
        *_format_block_list("Prior cooking issues", long_term.prior_cooking_issues),
        "",
        "Current Session",
        f"- Recent turns: {len(session.recent_turns)}",
        f"- Active dishes: {_format_inline_list(session.current_dishes)}",
        f"- Active timers: {_format_inline_list(session.active_timers)}",
        f"- Equipment state: {_format_equipment_state(session.equipment_state)}",
    ]
    return "\n".join(lines)


def _format_inline_list(values: list[str]) -> str:
    if not values:
        return "N/A"
    return ", ".join(values)


def _format_block_list(title: str, values: list[str]) -> list[str]:
    if not values:
        return [f"- {title}: N/A"]

    return [f"- {title}:"] + [f"  - {_sentence_case(value)}" for value in values]


def _format_equipment_state(value: str) -> str:
    if not value or value == "not yet set":
        return "N/A"
    return value


def _sentence_case(value: str) -> str:
    if not value:
        return value
    return value[0].upper() + value[1:]
