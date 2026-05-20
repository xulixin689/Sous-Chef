import asyncio
import json
import pathlib
import sys
import tempfile
import unittest

import httpx
from fastapi import WebSocketDisconnect

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.api.websocket import set_rag_retriever, websocket_endpoint
from app.core.session_manager import session_manager
from app.main import app
from app.memory.store import MemoryStore
from app.rag.retriever import LexicalRetriever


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


class WebAppSmokeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.corpora_dir = pathlib.Path(self.temp_dir.name) / "corpora"
        (self.corpora_dir / "recipes").mkdir(parents=True, exist_ok=True)
        (self.corpora_dir / "techniques").mkdir(parents=True, exist_ok=True)
        self.original_store = session_manager.store
        self.original_rag_retriever = LexicalRetriever()
        session_manager.set_store(MemoryStore(pathlib.Path(self.temp_dir.name)))
        set_rag_retriever(LexicalRetriever(self.corpora_dir))

    def tearDown(self) -> None:
        session_manager.set_store(self.original_store)
        session_manager.clear_cache()
        set_rag_retriever(self.original_rag_retriever)
        self.temp_dir.cleanup()

    def test_health_returns_ok(self) -> None:
        async def run_test() -> None:
            transport = httpx.ASGITransport(app=app)
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                response = await client.get("/health")

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"status": "ok"})

        asyncio.run(run_test())

    def test_websocket_streams_activity_tokens_and_done(self) -> None:
        fake_websocket = FakeWebSocket([{"type": "user_message", "text": "hello"}])

        asyncio.run(websocket_endpoint(fake_websocket, "default"))

        activity_events = [event for event in fake_websocket.sent_messages if event["type"] == "activity"]
        token_events = [event for event in fake_websocket.sent_messages if event["type"] == "token"]
        done_events = [event for event in fake_websocket.sent_messages if event["type"] == "done"]

        self.assertTrue(fake_websocket.accepted)
        self.assertTrue(activity_events)
        self.assertEqual(activity_events[0]["message"], "[System] Received user message")
        self.assertGreater(len(token_events), 1)
        self.assertTrue(
            "".join(event["text"] for event in token_events).startswith("I received your request.")
        )
        self.assertEqual(len(done_events), 1)

    def test_websocket_returns_memory_summary(self) -> None:
        fake_websocket = FakeWebSocket([{"type": "memory_inspector"}])

        asyncio.run(websocket_endpoint(fake_websocket, "default"))

        memory_summary_events = [
            event for event in fake_websocket.sent_messages if event["type"] == "memory_summary"
        ]

        self.assertTrue(fake_websocket.accepted)
        self.assertEqual(len(memory_summary_events), 1)
        self.assertIn("Memory for user: default", memory_summary_events[0]["summary"])
        self.assertIn("User Profile", memory_summary_events[0]["summary"])
        self.assertIn("Current Session", memory_summary_events[0]["summary"])

    def test_websocket_user_message_updates_memory_summary(self) -> None:
        fake_websocket = FakeWebSocket(
            [{"type": "user_message", "text": "I'm allergic to fish. Give me a dinner recipe."}]
        )

        asyncio.run(websocket_endpoint(fake_websocket, "default"))

        inspector_socket = FakeWebSocket([{"type": "memory_inspector"}])
        asyncio.run(websocket_endpoint(inspector_socket, "default"))

        memory_summary_events = [
            event for event in inspector_socket.sent_messages if event["type"] == "memory_summary"
        ]

        self.assertEqual(len(memory_summary_events), 1)
        self.assertIn("Allergies: fish", memory_summary_events[0]["summary"])

    def test_websocket_combined_message_persists_preference_and_mistake(self) -> None:
        fake_websocket = FakeWebSocket(
            [{"type": "user_message", "text": "I don't like cooking steak. I overcooked it several times."}]
        )

        asyncio.run(websocket_endpoint(fake_websocket, "default"))

        inspector_socket = FakeWebSocket([{"type": "memory_inspector"}])
        asyncio.run(websocket_endpoint(inspector_socket, "default"))
        summary = next(
            event["summary"]
            for event in inspector_socket.sent_messages
            if event["type"] == "memory_summary"
        )

        self.assertIn("Does not like cooking steak", summary)
        self.assertIn("Repeatedly overcooked steak", summary)

    def test_websocket_does_not_duplicate_allergies(self) -> None:
        first_socket = FakeWebSocket([{"type": "user_message", "text": "I'm allergic to fish"}])
        second_socket = FakeWebSocket([{"type": "user_message", "text": "I'm allergic to fish"}])

        asyncio.run(websocket_endpoint(first_socket, "default"))
        asyncio.run(websocket_endpoint(second_socket, "default"))

        profile_json = json.loads(
            (
                session_manager.store.profile_memory_dir / "default_profile.json"
            ).read_text(encoding="utf-8")
        )

        self.assertEqual(profile_json["allergies"], ["fish"])
        self.assertEqual(len(profile_json["memory_sources"]), 1)

    def test_websocket_uncertain_allergy_uses_lower_confidence(self) -> None:
        fake_websocket = FakeWebSocket([{"type": "user_message", "text": "I might also have gluten allergy"}])

        asyncio.run(websocket_endpoint(fake_websocket, "default"))

        profile_json = json.loads(
            (
                session_manager.store.profile_memory_dir / "default_profile.json"
            ).read_text(encoding="utf-8")
        )

        self.assertEqual(profile_json["allergies"], ["gluten"])
        self.assertEqual(profile_json["memory_sources"][0]["source"], "stated_by_user_uncertain")
        self.assertEqual(profile_json["memory_sources"][0]["confidence"], 0.6)

    def test_inspector_shows_polished_memory_summary(self) -> None:
        messages = [
            {"type": "user_message", "text": "I'm allergic to fish. Give me a dinner recipe."},
            {"type": "user_message", "text": "I don't like cooking steak. I overcooked it several times."},
            {"type": "user_message", "text": "I might also have gluten allergy."},
        ]

        for message in messages:
            asyncio.run(websocket_endpoint(FakeWebSocket([message]), "default"))

        inspector_socket = FakeWebSocket([{"type": "memory_inspector"}])
        asyncio.run(websocket_endpoint(inspector_socket, "default"))
        summary = next(
            event["summary"]
            for event in inspector_socket.sent_messages
            if event["type"] == "memory_summary"
        )

        self.assertIn("Allergies: fish, gluten", summary)
        self.assertIn("Does not like cooking steak", summary)
        self.assertIn("Repeatedly overcooked steak", summary)

    def test_websocket_debug_retrieve_returns_activity_and_results(self) -> None:
        (self.corpora_dir / "recipes" / "recipe_001_roast_chicken.md").write_text(
            "# Roast Chicken\nUse the oven for roast chicken timing and temperature guidance.\n",
            encoding="utf-8",
        )
        set_rag_retriever(LexicalRetriever(self.corpora_dir))

        fake_websocket = FakeWebSocket(
            [{"type": "debug_retrieve", "corpus": "recipes", "query": "roast chicken oven"}]
        )

        asyncio.run(websocket_endpoint(fake_websocket, "default"))

        activity_events = [event for event in fake_websocket.sent_messages if event["type"] == "activity"]
        rag_results_events = [event for event in fake_websocket.sent_messages if event["type"] == "rag_results"]

        self.assertEqual(len(activity_events), 1)
        self.assertIn("[RAG] Retrieved 1 chunks from recipes", activity_events[0]["message"])
        self.assertEqual(len(rag_results_events), 1)
        self.assertEqual(rag_results_events[0]["corpus"], "recipes")
        self.assertEqual(rag_results_events[0]["results"][0]["title"], "Roast Chicken")

    def test_memory_summary_frontend_uses_preformatted_block(self) -> None:
        index_html = pathlib.Path("static/index.html").read_text(encoding="utf-8")

        self.assertIn('<pre id="memory-summary" class="memory-summary">', index_html)


if __name__ == "__main__":
    unittest.main()
