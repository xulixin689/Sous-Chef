import asyncio
import pathlib
import sys
import tempfile
import unittest

from fastapi import WebSocketDisconnect

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from app.api.websocket import set_rag_retriever, websocket_endpoint
from app.rag.chunker import chunk_document
from app.rag.corpus_loader import load_all_corpus_documents, load_corpus_documents
from app.rag.retriever import LexicalRetriever
from app.rag.schemas import Document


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


class RagTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.corpora_root = pathlib.Path(self.temp_dir.name)
        self.recipes_dir = self.corpora_root / "recipes"
        self.techniques_dir = self.corpora_root / "techniques"
        self.recipes_dir.mkdir(parents=True, exist_ok=True)
        self.techniques_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_loading_documents(self) -> None:
        recipe_path = self.recipes_dir / "recipe_001_roast_chicken.md"
        technique_path = self.techniques_dir / "broken_sauce.txt"
        recipe_path.write_text("# Roast Chicken\nRoast in a hot oven.\n", encoding="utf-8")
        technique_path.write_text("How To Fix Broken Sauce\nWhisk in water slowly.\n", encoding="utf-8")

        recipe_docs = load_corpus_documents(self.recipes_dir, "recipes")
        technique_docs = load_corpus_documents(self.techniques_dir, "techniques")

        self.assertEqual(recipe_docs[0].corpus, "recipes")
        self.assertEqual(recipe_docs[0].doc_id, "recipe_001_roast_chicken")
        self.assertEqual(recipe_docs[0].title, "Roast Chicken")
        self.assertEqual(recipe_docs[0].source_path, "recipes/recipe_001_roast_chicken.md")
        self.assertEqual(technique_docs[0].title, "Broken Sauce")

    def test_chunking_preserves_metadata_and_skips_empty_chunks(self) -> None:
        document = Document(
            corpus="recipes",
            doc_id="recipe_001_roast_chicken",
            title="Roast Chicken",
            source_path="recipes/recipe_001_roast_chicken.md",
            raw_text="Roast chicken " * 120,
        )

        chunks = chunk_document(document, chunk_size=120, overlap=20)

        self.assertTrue(chunks)
        self.assertEqual(chunks[0].corpus, "recipes")
        self.assertEqual(chunks[0].doc_id, "recipe_001_roast_chicken")
        self.assertEqual(chunks[0].title, "Roast Chicken")
        self.assertEqual(chunks[0].chunk_id, "chunk-0")
        self.assertGreaterEqual(chunks[0].char_start, 0)
        self.assertGreater(chunks[0].char_end, chunks[0].char_start)
        self.assertTrue(all(chunk.text.strip() for chunk in chunks))

    def test_recipe_retrieval_ranks_relevant_chunk_first(self) -> None:
        (self.recipes_dir / "recipe_001_roast_chicken.md").write_text(
            "# Roast Chicken\nRoast chicken in the oven at 425F with timing guidance.\n",
            encoding="utf-8",
        )
        (self.recipes_dir / "recipe_002_pasta.md").write_text(
            "# Pasta\nBoil pasta in salted water until tender.\n",
            encoding="utf-8",
        )

        retriever = LexicalRetriever(self.corpora_root)
        results = retriever.retrieve_recipes("roast chicken oven", top_k=2)

        self.assertTrue(results)
        self.assertEqual(results[0].title, "Roast Chicken")
        self.assertGreaterEqual(results[0].score, results[-1].score)
        self.assertIn("recipes/recipe_001_roast_chicken.md", results[0].citation)

    def test_technique_retrieval_returns_broken_sauce_doc(self) -> None:
        (self.techniques_dir / "technique_001_fix_broken_sauce.md").write_text(
            "# Fix Broken Sauce\nIf your sauce split, whisk in warm water slowly.\n",
            encoding="utf-8",
        )

        retriever = LexicalRetriever(self.corpora_root)
        results = retriever.retrieve_techniques("my sauce split", top_k=3)

        self.assertTrue(results)
        self.assertEqual(results[0].title, "Fix Broken Sauce")

    def test_empty_corpus_returns_empty_results(self) -> None:
        retriever = LexicalRetriever(self.corpora_root)

        self.assertEqual(retriever.retrieve_recipes("roast chicken"), [])
        self.assertEqual(retriever.retrieve_techniques("broken sauce"), [])

    def test_websocket_debug_retrieval(self) -> None:
        (self.recipes_dir / "recipe_001_roast_chicken.md").write_text(
            "# Roast Chicken\nOven timing for roast chicken and crisp skin.\n",
            encoding="utf-8",
        )
        set_rag_retriever(LexicalRetriever(self.corpora_root))

        fake_websocket = FakeWebSocket(
            [{"type": "debug_retrieve", "corpus": "recipes", "query": "roast chicken oven timing"}]
        )

        asyncio.run(websocket_endpoint(fake_websocket, "default"))

        activity_events = [event for event in fake_websocket.sent_messages if event["type"] == "activity"]
        rag_events = [event for event in fake_websocket.sent_messages if event["type"] == "rag_results"]

        self.assertEqual(len(activity_events), 1)
        self.assertIn("[RAG] Retrieved 1 chunks from recipes", activity_events[0]["message"])
        self.assertEqual(len(rag_events), 1)
        self.assertEqual(rag_events[0]["corpus"], "recipes")
        self.assertEqual(rag_events[0]["results"][0]["title"], "Roast Chicken")

    def test_load_all_corpus_documents_handles_both_directories(self) -> None:
        (self.recipes_dir / "recipe_001_roast_chicken.md").write_text(
            "# Roast Chicken\nRoast chicken.\n",
            encoding="utf-8",
        )
        corpus_map = load_all_corpus_documents(self.corpora_root)

        self.assertIn("recipes", corpus_map)
        self.assertIn("techniques", corpus_map)
        self.assertEqual(len(corpus_map["recipes"]), 1)
        self.assertEqual(corpus_map["techniques"], [])


if __name__ == "__main__":
    unittest.main()
