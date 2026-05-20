import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.core.session_manager import SessionManager
from app.memory.extractor import extract_memory_updates
from app.memory.inspector import inspect_memory
from app.memory.schemas import (
    LongTermUserMemory,
    MemorySourceEntry,
    ShortTermSessionMemory,
    TurnEntry,
    UserProfileMemory,
)
from app.memory.store import MemoryStore


class MemoryStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = MemoryStore(pathlib.Path(self.temp_dir.name))

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_profile_round_trip(self) -> None:
        profile = UserProfileMemory(
            user_id="alice",
            allergies=["peanuts"],
            equipment=["I have one oven"],
            memory_sources=[
                MemorySourceEntry(
                    user_id="alice",
                    field_name="allergies",
                    value="peanuts",
                    source="stated_by_user",
                    confidence=1.0,
                )
            ],
        )

        self.store.save_profile("alice", profile)
        loaded_profile = self.store.load_or_create_profile("alice")

        self.assertEqual(loaded_profile.allergies, ["peanuts"])
        self.assertEqual(loaded_profile.equipment, ["I have one oven"])
        self.assertEqual(loaded_profile.user_id, "alice")
        self.assertEqual(loaded_profile.memory_sources[0].user_id, "alice")
        self.assertEqual(loaded_profile.memory_sources[0].source, "stated_by_user")

    def test_long_term_round_trip(self) -> None:
        memory = LongTermUserMemory(
            user_id="alice",
            repeated_mistakes=["Last time I burned the onions again."],
        )

        self.store.save_long_term("alice", memory)
        loaded_memory = self.store.load_or_create_long_term("alice")

        self.assertEqual(loaded_memory.user_id, "alice")
        self.assertEqual(
            loaded_memory.repeated_mistakes,
            ["Last time I burned the onions again."],
        )

    def test_session_round_trip(self) -> None:
        session = ShortTermSessionMemory(
            user_id="alice",
            current_dishes=["pasta"],
            recent_turns=[TurnEntry(role="user", text="hello")],
            partial_outputs=["Partial stream"],
            active_timers=["Boil pasta"],
            equipment_state="one oven",
        )

        self.store.save_session("alice", session)
        loaded_session = self.store.load_or_create_session("alice")

        self.assertEqual(loaded_session.user_id, "alice")
        self.assertEqual(loaded_session.current_dishes, ["pasta"])
        self.assertEqual(loaded_session.recent_turns[0].text, "hello")
        self.assertEqual(loaded_session.partial_outputs, ["Partial stream"])

    def test_atomic_write_creates_readable_json(self) -> None:
        session = ShortTermSessionMemory(current_dishes=["salad"])

        self.store.save_session("alice", session)
        session_path = self.store.sessions_dir / "alice.json"
        temp_path = session_path.with_suffix(".json.tmp")

        loaded_json = json.loads(session_path.read_text(encoding="utf-8"))

        self.assertEqual(loaded_json["current_dishes"], ["salad"])
        self.assertFalse(temp_path.exists())

    def test_memory_inspector_returns_readable_summary(self) -> None:
        self.store.save_profile(
            "alice",
            UserProfileMemory(
                user_id="alice",
                allergies=["peanuts"],
                equipment=["I have one oven"],
                stable_preferences=["does not like cooking steak"],
            ),
        )
        self.store.save_long_term(
            "alice",
            LongTermUserMemory(
                user_id="alice",
                repeated_mistakes=["Last time I burned the garlic again."],
            ),
        )
        self.store.save_session(
            "alice",
            ShortTermSessionMemory(
                user_id="alice",
                current_dishes=["stir-fry"],
                active_timers=["Rice timer"],
                recent_turns=[TurnEntry(role="user", text="hello")] * 4,
            ),
        )

        summary = inspect_memory("alice", self.store)

        self.assertIn("Memory for user: alice", summary)
        self.assertIn("User Profile", summary)
        self.assertIn("Long-Term Cooking Memory", summary)
        self.assertIn("Current Session", summary)
        self.assertIn("Allergies: peanuts", summary)
        self.assertIn("Equipment: I have one oven", summary)
        self.assertIn("- Stable preferences:\n  - Does not like cooking steak", summary)
        self.assertIn("- Repeated mistakes:\n  - Last time I burned the garlic again.", summary)
        self.assertIn("Recent turns: 4", summary)
        self.assertIn("Active dishes: stir-fry", summary)

    def test_memory_inspector_uses_na_for_empty_values(self) -> None:
        summary = inspect_memory("new-user", self.store)

        self.assertIn("Allergies: N/A", summary)
        self.assertIn("Dietary restrictions: N/A", summary)
        self.assertIn("Equipment: N/A", summary)
        self.assertIn("Skill level: N/A", summary)
        self.assertIn("Stable preferences: N/A", summary)
        self.assertIn("Past meals: N/A", summary)
        self.assertIn("Outcomes: N/A", summary)
        self.assertIn("Repeated mistakes: N/A", summary)
        self.assertIn("Prior cooking issues: N/A", summary)
        self.assertIn("Active dishes: N/A", summary)
        self.assertIn("Active timers: N/A", summary)
        self.assertIn("Equipment state: N/A", summary)

    def test_recent_turns_are_bounded(self) -> None:
        manager = SessionManager(store=self.store)

        for index in range(12):
            manager.append_turn("alice", "user", f"message {index}")

        session = manager.get_session("alice")

        self.assertEqual(len(session.recent_turns), 10)
        self.assertEqual(session.recent_turns[0].text, "message 2")
        self.assertEqual(session.recent_turns[-1].text, "message 11")

    def test_profile_json_includes_user_id(self) -> None:
        profile = self.store.load_or_create_profile("default")
        self.store.save_profile("default", profile)

        profile_json = json.loads(
            (self.store.profile_memory_dir / "default_profile.json").read_text(encoding="utf-8")
        )

        self.assertEqual(profile_json["user_id"], "default")


class MemoryExtractorTests(unittest.TestCase):
    def test_allergy_extraction(self) -> None:
        result = extract_memory_updates("I'm allergic to fish. Give me a dinner recipe.")

        self.assertEqual(result.profile_updates.allergies, ["fish"])
        self.assertEqual(result.profile_sources[0].source, "stated_by_user")
        self.assertEqual(result.profile_sources[0].confidence, 1.0)

    def test_uncertain_allergy_extraction(self) -> None:
        result = extract_memory_updates("I might also have gluten allergy")

        self.assertEqual(result.profile_updates.allergies, ["gluten"])
        self.assertEqual(result.profile_sources[0].source, "stated_by_user_uncertain")
        self.assertEqual(result.profile_sources[0].confidence, 0.6)

    def test_preference_extraction(self) -> None:
        result = extract_memory_updates("I don't like cooking steak.")

        self.assertTrue(any("steak" in value for value in result.profile_updates.stable_preferences))

    def test_repeated_mistake_extraction(self) -> None:
        result = extract_memory_updates("I overcooked it several times.")

        self.assertIn(
            "Repeated issue: I overcooked it several times.",
            result.long_term_updates.repeated_mistakes,
        )

    def test_combined_message_extraction(self) -> None:
        result = extract_memory_updates(
            "I don't like cooking steak. I overcooked it several times."
        )

        self.assertTrue(any("steak" in value for value in result.profile_updates.stable_preferences))
        self.assertIn(
            "Repeatedly overcooked steak",
            result.long_term_updates.repeated_mistakes,
        )

    def test_direct_allergy_and_uncertain_allergy_both_supported(self) -> None:
        direct_result = extract_memory_updates("I'm allergic to fish")
        uncertain_result = extract_memory_updates("I may have a gluten allergy")

        self.assertEqual(direct_result.profile_updates.allergies, ["fish"])
        self.assertEqual(direct_result.profile_sources[0].confidence, 1.0)
        self.assertEqual(uncertain_result.profile_updates.allergies, ["gluten"])
        self.assertEqual(uncertain_result.profile_sources[0].confidence, 0.6)

    def test_repeated_mistake_summary_for_garlic(self) -> None:
        result = extract_memory_updates("I always burn garlic.")

        self.assertIn("Repeatedly burned garlic", result.long_term_updates.repeated_mistakes)

    def test_repeated_mistake_summary_for_dry_chicken(self) -> None:
        result = extract_memory_updates("Last time my chicken was dry.")

        self.assertIn("Chicken turned out dry before", result.long_term_updates.repeated_mistakes)


if __name__ == "__main__":
    unittest.main()
