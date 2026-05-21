import asyncio
import pathlib
import sys
import tempfile
import unittest

from fastapi import WebSocketDisconnect

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.api.websocket import set_rag_retriever, websocket_endpoint
from app.core.session_manager import session_manager
from app.memory.store import MemoryStore
from app.rag.retriever import LexicalRetriever
from app.tools.equipment_tool import (
    free_burner,
    free_oven,
    occupy_burner,
    query_equipment,
    set_burner_count,
    set_oven,
)
from app.tools.memory_tool import inspect_memory, read_long_term, read_profile, read_session
from app.tools.retrieval_tool import retrieve_recipes, retrieve_techniques, set_retriever
from app.tools.timer_tool import cancel_timer, query_timers, refresh_timers, start_timer


class FakeWebSocket:
    def __init__(self, incoming_messages: list[dict]) -> None:
        self._incoming_messages = incoming_messages
        self.accepted = False
        self.sent_messages: list[dict] = []

    async def accept(self) -> None:
        self.accepted = True

    async def receive_json(self) -> dict:
        if self._incoming_messages:
            return self._incoming_messages.pop(0)
        raise WebSocketDisconnect()

    async def send_json(self, payload: dict) -> None:
        self.sent_messages.append(payload)


class ToolLayerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base_dir = pathlib.Path(self.temp_dir.name)
        self.corpora_dir = self.base_dir / "corpora"
        (self.corpora_dir / "recipes").mkdir(parents=True, exist_ok=True)
        (self.corpora_dir / "techniques").mkdir(parents=True, exist_ok=True)
        self.original_store = session_manager.store
        session_manager.set_store(MemoryStore(self.base_dir))
        self.retriever = LexicalRetriever(self.corpora_dir)
        set_retriever(self.retriever)
        set_rag_retriever(self.retriever)

    def tearDown(self) -> None:
        session_manager.set_store(self.original_store)
        session_manager.clear_cache()
        self.temp_dir.cleanup()

    def test_start_timer_stores_linked_fields_and_query_returns_running(self) -> None:
        result = start_timer("default", "pasta boiling", 600, dish_id="pasta", step_id="step_007")
        query_result = query_timers("default")

        self.assertTrue(result.success)
        timer = result.data["timer"]
        self.assertEqual(timer["dish_id"], "pasta")
        self.assertEqual(timer["step_id"], "step_007")
        self.assertEqual(query_result.data["timers"][0]["status"], "running")

    def test_short_timer_becomes_done_after_refresh(self) -> None:
        start_result = start_timer("default", "quick timer", 1)
        session = session_manager.get_session("default")
        session.timers[0].start_time_epoch -= 2
        session_manager.save_session("default")

        refresh_result = refresh_timers("default")

        self.assertTrue(refresh_result.success)
        self.assertEqual(refresh_result.data["timers"][0]["status"], "done")
        self.assertTrue(any("waiting for user confirmation" in message for message in refresh_result.activity_messages))
        self.assertEqual(start_result.data["timer"]["timer_id"], session.timers[0].timer_id)

    def test_cancel_timer_sets_status_cancelled(self) -> None:
        start_result = start_timer("default", "cancel me", 100)
        timer_id = start_result.data["timer"]["timer_id"]

        cancel_result = cancel_timer("default", timer_id)

        self.assertTrue(cancel_result.success)
        self.assertEqual(cancel_result.data["timer"]["status"], "cancelled")

    def test_done_and_cancelled_timers_do_not_free_equipment(self) -> None:
        occupy_burner("default", 1, dish_id="pasta", step_id="step_007")
        start_result = start_timer("default", "boil pasta", 1)
        session = session_manager.get_session("default")
        session.timers[0].start_time_epoch -= 2
        session_manager.save_session("default")
        refresh_timers("default")
        equipment_after_done = query_equipment("default")

        start_result_2 = start_timer("default", "second timer", 100)
        cancel_timer("default", start_result_2.data["timer"]["timer_id"])
        equipment_after_cancel = query_equipment("default")

        self.assertEqual(equipment_after_done.data["equipment"]["burners"][0]["status"], "occupied")
        self.assertEqual(equipment_after_cancel.data["equipment"]["burners"][0]["status"], "occupied")
        self.assertEqual(start_result.data["timer"]["name"], "boil pasta")

    def test_default_equipment_is_one_free_oven_and_four_free_burners(self) -> None:
        result = query_equipment("default")

        self.assertTrue(result.success)
        self.assertEqual(result.data["equipment"]["oven"]["status"], "free")
        self.assertEqual(len(result.data["equipment"]["burners"]), 4)
        self.assertTrue(all(burner["status"] == "free" for burner in result.data["equipment"]["burners"]))

    def test_set_and_free_oven(self) -> None:
        set_result = set_oven(
            "default",
            "preheating",
            temp_f=425,
            dish_id="roast_chicken",
            step_id="step_004",
        )
        free_result = free_oven("default")

        self.assertEqual(set_result.data["oven"]["status"], "preheating")
        self.assertEqual(set_result.data["oven"]["temp_f"], 425)
        self.assertEqual(set_result.data["oven"]["dish_id"], "roast_chicken")
        self.assertEqual(free_result.data["oven"]["status"], "free")
        self.assertIsNone(free_result.data["oven"]["dish_id"])

    def test_free_oven_warns_if_already_free(self) -> None:
        result = free_oven("default")

        self.assertTrue(result.success)
        self.assertEqual(result.warnings, ["Oven was already free."])
        self.assertEqual(result.activity_messages, ["[Equipment] Oven was already free; no state change."])

    def test_occupy_and_free_burner(self) -> None:
        occupy_result = occupy_burner("default", 1, dish_id="pasta", step_id="step_007")
        free_result = free_burner("default", 1)

        self.assertEqual(occupy_result.data["burner"]["status"], "occupied")
        self.assertEqual(occupy_result.data["burner"]["dish_id"], "pasta")
        self.assertEqual(free_result.data["burner"]["status"], "free")
        self.assertIsNone(free_result.data["burner"]["dish_id"])

    def test_free_burner_warns_if_already_free(self) -> None:
        result = free_burner("default", 1)

        self.assertTrue(result.success)
        self.assertEqual(result.warnings, ["Burner 1 was already free."])
        self.assertEqual(result.activity_messages, ["[Equipment] Burner 1 was already free; no state change."])

    def test_set_burner_count_to_two(self) -> None:
        result = set_burner_count("default", 2)

        self.assertTrue(result.success)
        self.assertEqual(len(result.data["equipment"]["burners"]), 2)

    def test_reducing_burner_count_fails_if_occupied_count_exceeds_target(self) -> None:
        occupy_burner("default", 1, dish_id="soup", step_id="step_001")
        occupy_burner("default", 2, dish_id="pasta", step_id="step_002")
        occupy_burner("default", 3, dish_id="sauce", step_id="step_003")

        result = set_burner_count("default", 2)

        self.assertFalse(result.success)
        self.assertEqual(
            result.warnings,
            ["Cannot set burner count to 2 because 3 burners are currently occupied. Free burners first."],
        )
        self.assertEqual(len(query_equipment("default").data["equipment"]["burners"]), 4)

    def test_non_contiguous_occupied_burners_are_preserved_when_reducing(self) -> None:
        occupy_burner("default", 1, dish_id="pasta", step_id="step_001")
        occupy_burner("default", 3, dish_id="soup", step_id="step_003")

        result = set_burner_count("default", 2)

        self.assertTrue(result.success)
        burner_ids = [burner["burner_id"] for burner in result.data["equipment"]["burners"]]
        self.assertEqual(burner_ids, [1, 3])
        self.assertEqual(
            result.warnings,
            ["Burner count set to 2; preserved occupied burners 1, 3."],
        )

    def test_reducing_free_burners_keeps_lowest_free_ids(self) -> None:
        result = set_burner_count("default", 2)

        self.assertTrue(result.success)
        burner_ids = [burner["burner_id"] for burner in result.data["equipment"]["burners"]]
        self.assertEqual(burner_ids, [1, 2])

    def test_increasing_burner_count_fills_lowest_missing_ids(self) -> None:
        occupy_burner("default", 3, dish_id="soup", step_id="step_003")
        free_burner("default", 1)
        free_burner("default", 2)
        free_burner("default", 4)
        session = session_manager.get_session("default")
        session.equipment.burners = [burner for burner in session.equipment.burners if burner.burner_id in {1, 3}]
        session_manager.save_session("default")

        result = set_burner_count("default", 4)

        self.assertTrue(result.success)
        burner_ids = [burner["burner_id"] for burner in result.data["equipment"]["burners"]]
        self.assertEqual(burner_ids, [1, 2, 3, 4])

    def test_retrieval_tools_return_structured_results(self) -> None:
        (self.corpora_dir / "recipes" / "recipe_001_roast_chicken.md").write_text(
            "# Roast Chicken\nRoast chicken timing in the oven.\n",
            encoding="utf-8",
        )
        (self.corpora_dir / "techniques" / "technique_001_fix_broken_sauce.md").write_text(
            "# Fix Broken Sauce\nWhisk split sauce with warm water.\n",
            encoding="utf-8",
        )
        fresh_retriever = LexicalRetriever(self.corpora_dir)
        set_retriever(fresh_retriever)
        set_rag_retriever(fresh_retriever)

        recipe_result = retrieve_recipes("roast chicken timing")
        technique_result = retrieve_techniques("broken sauce")

        self.assertTrue(recipe_result.success)
        self.assertEqual(recipe_result.data["results"][0]["title"], "Roast Chicken")
        self.assertIn("citation", recipe_result.data["results"][0])
        self.assertTrue(technique_result.success)
        self.assertEqual(technique_result.data["results"][0]["title"], "Fix Broken Sauce")

    def test_memory_tools_work(self) -> None:
        profile_result = read_profile("default")
        long_term_result = read_long_term("default")
        session_result = read_session("default")
        inspect_result = inspect_memory("default")

        self.assertTrue(profile_result.success)
        self.assertTrue(long_term_result.success)
        self.assertTrue(session_result.success)
        self.assertIsInstance(inspect_result.data["summary"], str)

    def test_websocket_debug_start_timer_returns_activity_and_tool_result(self) -> None:
        fake_websocket = FakeWebSocket(
            [{"type": "debug_start_timer", "name": "pasta boiling", "duration_seconds": 10, "dish_id": "pasta", "step_id": "step_007"}]
        )

        asyncio.run(websocket_endpoint(fake_websocket, "default"))

        activity_events = [event for event in fake_websocket.sent_messages if event["type"] == "activity"]
        tool_events = [event for event in fake_websocket.sent_messages if event["type"] == "tool_result"]

        self.assertTrue(activity_events)
        self.assertEqual(len(tool_events), 1)
        self.assertEqual(tool_events[0]["result"]["tool_name"], "timer.start")

    def test_websocket_debug_query_timers_returns_tool_result(self) -> None:
        start_timer("default", "pasta boiling", 10)
        fake_websocket = FakeWebSocket([{"type": "debug_query_timers"}])

        asyncio.run(websocket_endpoint(fake_websocket, "default"))

        tool_event = next(event for event in fake_websocket.sent_messages if event["type"] == "tool_result")
        self.assertEqual(tool_event["result"]["tool_name"], "timer.query")

    def test_websocket_debug_set_oven_returns_tool_result(self) -> None:
        fake_websocket = FakeWebSocket([{"type": "debug_set_oven", "status": "preheating", "temp_f": 425}])

        asyncio.run(websocket_endpoint(fake_websocket, "default"))

        tool_event = next(event for event in fake_websocket.sent_messages if event["type"] == "tool_result")
        self.assertEqual(tool_event["result"]["tool_name"], "equipment.set_oven")

    def test_websocket_debug_query_equipment_returns_tool_result(self) -> None:
        fake_websocket = FakeWebSocket([{"type": "debug_query_equipment"}])

        asyncio.run(websocket_endpoint(fake_websocket, "default"))

        tool_event = next(event for event in fake_websocket.sent_messages if event["type"] == "tool_result")
        self.assertEqual(tool_event["result"]["tool_name"], "equipment.query")


if __name__ == "__main__":
    unittest.main()
