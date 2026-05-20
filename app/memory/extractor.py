"""Conservative MVP rules-based memory extractor.

This module intentionally captures only clear user-stated memory with
deterministic rules. A future LLMStructuredMemoryExtractor can replace or
augment this module when the real LLM layer is introduced.
"""

import re
from typing import Protocol

from pydantic import BaseModel, Field


DIETARY_RESTRICTION_PATTERNS = {
    "vegetarian": re.compile(r"\bvegetarian\b", re.IGNORECASE),
    "vegan": re.compile(r"\bvegan\b", re.IGNORECASE),
    "gluten-free": re.compile(r"\bgluten[- ]free\b", re.IGNORECASE),
    "dairy-free": re.compile(r"\bdairy[- ]free\b", re.IGNORECASE),
    "halal": re.compile(r"\bhalal\b", re.IGNORECASE),
    "kosher": re.compile(r"\bkosher\b", re.IGNORECASE),
    "pescatarian": re.compile(r"\bpescatarian\b", re.IGNORECASE),
    "low sodium": re.compile(r"\blow sodium\b", re.IGNORECASE),
}
SKILL_LEVEL_PATTERNS = {
    "beginner": re.compile(r"\b(?:i'm|i am)\s+a?\s*beginner\b|\b(?:i'm|i am)\s+new to cooking\b", re.IGNORECASE),
    "intermediate": re.compile(r"\b(?:i'm|i am)\s+intermediate\b", re.IGNORECASE),
    "advanced": re.compile(r"\b(?:i'm|i am)\s+advanced\b", re.IGNORECASE),
}
ALLERGY_PATTERNS = [
    (re.compile(r"\b(?:i'm|i am)\s+allergic to\s+([^.!,;]+)", re.IGNORECASE), "stated_by_user", 1.0),
    (re.compile(r"\ballergic to\s+([^.!,;]+)", re.IGNORECASE), "stated_by_user", 1.0),
    (
        re.compile(r"\bi can't eat\s+([^.!,;]+?)\s+because\s+(?:i'm|i am)\s+allergic\b", re.IGNORECASE),
        "stated_by_user",
        1.0,
    ),
    (
        re.compile(r"\bi cannot eat\s+([^.!,;]+?)\s+because of an allergy\b", re.IGNORECASE),
        "stated_by_user",
        1.0,
    ),
    (
        re.compile(
            r"\bi might(?: also)? have\s+(?:a\s+)?([a-z][a-z\s-]+?)\s+allergy\b",
            re.IGNORECASE,
        ),
        "stated_by_user_uncertain",
        0.6,
    ),
    (
        re.compile(r"\bi may have\s+(?:a\s+)?([a-z][a-z\s-]+?)\s+allergy\b", re.IGNORECASE),
        "stated_by_user_uncertain",
        0.6,
    ),
    (
        re.compile(r"\bi think i have\s+(?:a\s+)?([a-z][a-z\s-]+?)\s+allergy\b", re.IGNORECASE),
        "stated_by_user_uncertain",
        0.6,
    ),
]
PREFERENCE_PATTERNS = [
    (re.compile(r"\bi don't like\s+([^.!,;]+)", re.IGNORECASE), "does not like"),
    (re.compile(r"\bi dislike\s+([^.!,;]+)", re.IGNORECASE), "does not like"),
    (re.compile(r"\bi hate\s+([^.!,;]+)", re.IGNORECASE), "does not like"),
    (re.compile(r"\bi prefer\s+([^.!,;]+)", re.IGNORECASE), "prefers"),
    (re.compile(r"\bi like\s+([^.!,;]+)", re.IGNORECASE), "likes"),
    (re.compile(r"\bi avoid\s+([^.!,;]+)", re.IGNORECASE), "avoids"),
]
EQUIPMENT_PATTERNS = [
    re.compile(r"\bi have one oven\b", re.IGNORECASE),
    re.compile(r"\bi have two burners\b", re.IGNORECASE),
    re.compile(r"\bi only have\s+([^.!?]+)", re.IGNORECASE),
    re.compile(r"\bi don't have\s+([^.!?]+)", re.IGNORECASE),
]
REPETITION_MARKERS = [
    "last time",
    "several times",
    "many times",
    "often",
    "usually",
    "always",
    "again",
    "keep",
    "tend to",
]
MISTAKE_KEYWORDS = [
    "overcook",
    "overcooked",
    "overcooking",
    "burn",
    "burned",
    "burning",
    "undercook",
    "undercooked",
    "dry",
    "too salty",
    "sauce broke",
    "split sauce",
    "broken sauce",
    "forgot",
    "messed up",
]
PAST_MEAL_PATTERNS = [
    re.compile(r"\blast time i made\b", re.IGNORECASE),
    re.compile(r"\bwhen i cooked\b", re.IGNORECASE),
    re.compile(r"\bthe last meal\b", re.IGNORECASE),
]
FOOD_WORDS = ["steak", "chicken", "pasta", "rice", "sauce", "garlic", "fish", "vegetables"]


class ProfileMemoryUpdates(BaseModel):
    allergies: list[str] = Field(default_factory=list)
    dietary_restrictions: list[str] = Field(default_factory=list)
    stable_preferences: list[str] = Field(default_factory=list)
    equipment: list[str] = Field(default_factory=list)
    skill_level: str | None = None


class ExtractedMemorySource(BaseModel):
    field_name: str
    value: str
    source: str
    confidence: float


class LongTermMemoryUpdates(BaseModel):
    past_meals: list[str] = Field(default_factory=list)
    outcomes: list[str] = Field(default_factory=list)
    repeated_mistakes: list[str] = Field(default_factory=list)
    prior_cooking_issues: list[str] = Field(default_factory=list)


class SessionMemoryUpdates(BaseModel):
    notes: list[str] = Field(default_factory=list)


class MemoryExtractionResult(BaseModel):
    profile_updates: ProfileMemoryUpdates = Field(default_factory=ProfileMemoryUpdates)
    long_term_updates: LongTermMemoryUpdates = Field(default_factory=LongTermMemoryUpdates)
    session_updates: SessionMemoryUpdates = Field(default_factory=SessionMemoryUpdates)
    profile_sources: list[ExtractedMemorySource] = Field(default_factory=list)
    activity_messages: list[str] = Field(default_factory=list)


class MemoryExtractorProtocol(Protocol):
    def extract(self, text: str) -> MemoryExtractionResult:
        ...


class RuleBasedMemoryExtractor:
    """Small extension point for future structured extraction strategies."""

    def extract(self, text: str) -> MemoryExtractionResult:
        # TODO: A future LLM extractor should handle:
        # - uncertain allergy phrasing more flexibly
        # - pronoun resolution such as "I overcooked it" after mentioning lamb
        # - memory summarization across long sessions
        # - conflict resolution between older and newer memories
        # - richer confidence/source tracking with structured provenance
        return _extract_memory_updates(text)


DEFAULT_MEMORY_EXTRACTOR: MemoryExtractorProtocol = RuleBasedMemoryExtractor()


def extract_memory_updates(text: str) -> MemoryExtractionResult:
    return DEFAULT_MEMORY_EXTRACTOR.extract(text)


def _extract_memory_updates(text: str) -> MemoryExtractionResult:
    result = MemoryExtractionResult()
    sentences = _split_sentences(text)
    seen_profile_source_keys: set[tuple[str, str]] = set()

    for allergy_update in _extract_allergies(text):
        _append_unique(result.profile_updates.allergies, allergy_update.value)
        _append_profile_source(result, allergy_update, seen_profile_source_keys)
        result.activity_messages.append(f"[Memory] Learned allergy: {allergy_update.value}")

    for restriction in _extract_dietary_restrictions(text):
        _append_unique(result.profile_updates.dietary_restrictions, restriction)
        _append_profile_source(
            result,
            ExtractedMemorySource(
                field_name="dietary_restrictions",
                value=restriction,
                source="stated_by_user",
                confidence=1.0,
            ),
            seen_profile_source_keys,
        )
        result.activity_messages.append(f"[Memory] Learned dietary restriction: {restriction}")

    for preference in _extract_preferences(text):
        _append_unique(result.profile_updates.stable_preferences, preference)
        _append_profile_source(
            result,
            ExtractedMemorySource(
                field_name="stable_preferences",
                value=preference,
                source="stated_by_user",
                confidence=1.0,
            ),
            seen_profile_source_keys,
        )
        result.activity_messages.append(f"[Memory] Learned stable preference: {preference}")

    for equipment_fact in _extract_equipment(text, sentences):
        _append_unique(result.profile_updates.equipment, equipment_fact)
        _append_profile_source(
            result,
            ExtractedMemorySource(
                field_name="equipment",
                value=equipment_fact,
                source="stated_by_user",
                confidence=1.0,
            ),
            seen_profile_source_keys,
        )
        result.activity_messages.append("[Memory] Saved equipment detail")

    skill_level = _extract_skill_level(text)
    if skill_level:
        result.profile_updates.skill_level = skill_level
        _append_profile_source(
            result,
            ExtractedMemorySource(
                field_name="skill_level",
                value=skill_level,
                source="stated_by_user",
                confidence=1.0,
            ),
            seen_profile_source_keys,
        )
        result.activity_messages.append(f"[Memory] Learned skill level: {skill_level}")

    for index, sentence in enumerate(sentences):
        if _looks_like_repeated_mistake(sentence):
            mistake_summary = _summarize_repeated_mistake(sentence, sentences[: index + 1], text)
            _append_unique(result.long_term_updates.repeated_mistakes, mistake_summary)
            result.activity_messages.append("[Memory] Saved repeated mistake note")
        elif _looks_like_past_meal(sentence):
            _append_unique(result.long_term_updates.past_meals, sentence)
            result.activity_messages.append("[Memory] Saved past meal note")

    result.activity_messages = _dedupe_list(result.activity_messages)
    return result


def _extract_allergies(text: str) -> list[ExtractedMemorySource]:
    values: list[ExtractedMemorySource] = []
    seen_values: dict[str, ExtractedMemorySource] = {}
    for pattern, source, confidence in ALLERGY_PATTERNS:
        for match in pattern.finditer(text):
            raw_values = re.split(r",| and ", match.group(1))
            for raw_value in raw_values:
                cleaned = _clean_phrase(raw_value)
                if not cleaned:
                    continue

                extracted = ExtractedMemorySource(
                    field_name="allergies",
                    value=cleaned,
                    source=source,
                    confidence=confidence,
                )
                existing = seen_values.get(cleaned)
                if not existing or existing.confidence < extracted.confidence:
                    seen_values[cleaned] = extracted

    return list(seen_values.values())


def _extract_dietary_restrictions(text: str) -> list[str]:
    values: list[str] = []
    for label, pattern in DIETARY_RESTRICTION_PATTERNS.items():
        if pattern.search(text):
            _append_unique(values, label)
    return values


def _extract_preferences(text: str) -> list[str]:
    values: list[str] = []
    for pattern, prefix in PREFERENCE_PATTERNS:
        for match in pattern.finditer(text):
            target = _clean_phrase(match.group(1))
            if target:
                _append_unique(values, f"{prefix} {target}")
    return values


def _extract_equipment(text: str, sentences: list[str]) -> list[str]:
    values: list[str] = []
    lowered_text = text.lower()
    for pattern in EQUIPMENT_PATTERNS:
        if pattern.search(lowered_text):
            for sentence in sentences:
                if pattern.search(sentence.lower()):
                    _append_unique(values, sentence)
    return values


def _extract_skill_level(text: str) -> str | None:
    for skill_level, pattern in SKILL_LEVEL_PATTERNS.items():
        if pattern.search(text):
            return skill_level
    return None


def _looks_like_repeated_mistake(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in REPETITION_MARKERS) and any(
        keyword in lowered for keyword in MISTAKE_KEYWORDS
    )


def _looks_like_past_meal(text: str) -> bool:
    return any(pattern.search(text) for pattern in PAST_MEAL_PATTERNS)


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [part.strip() for part in parts if part.strip()]


def _clean_phrase(value: str) -> str:
    return value.strip().rstrip(".!?").lower()


def _append_profile_source(
    result: MemoryExtractionResult,
    source_entry: ExtractedMemorySource,
    seen_keys: set[tuple[str, str]],
) -> None:
    key = (source_entry.field_name, source_entry.value.lower())
    if key in seen_keys:
        return
    seen_keys.add(key)
    result.profile_sources.append(source_entry)


def _summarize_repeated_mistake(sentence: str, context_sentences: list[str], full_text: str) -> str:
    lowered_sentence = sentence.lower()
    food = _find_food_word(lowered_sentence)
    if not food:
        for previous_sentence in reversed(context_sentences[:-1]):
            food = _find_food_word(previous_sentence.lower())
            if food:
                break
    if not food:
        food = _find_food_word(full_text.lower())

    if not food:
        return f"Repeated issue: {sentence}"

    if any(keyword in lowered_sentence for keyword in ["overcook", "overcooked", "overcooking"]):
        return f"Repeatedly overcooked {food}"
    if any(keyword in lowered_sentence for keyword in ["burn", "burned", "burning"]):
        return f"Repeatedly burned {food}"
    if any(keyword in lowered_sentence for keyword in ["undercook", "undercooked"]):
        return f"Repeatedly undercooked {food}"
    if "dry" in lowered_sentence:
        return f"{food.capitalize()} turned out dry before"
    if "too salty" in lowered_sentence:
        return f"{food.capitalize()} was too salty before"
    if any(keyword in lowered_sentence for keyword in ["sauce split", "sauce broke", "broken sauce", "split sauce"]):
        return f"Repeatedly split {food}"

    return f"Repeated issue: {sentence}"


def _find_food_word(text: str) -> str | None:
    for food_word in FOOD_WORDS:
        if re.search(rf"\b{re.escape(food_word)}\b", text):
            return food_word
    return None


def _append_unique(items: list[str], value: str) -> None:
    normalized_items = {item.lower() for item in items}
    if value.lower() not in normalized_items:
        items.append(value)


def _dedupe_list(items: list[str]) -> list[str]:
    deduped: list[str] = []
    for item in items:
        if item not in deduped:
            deduped.append(item)
    return deduped
