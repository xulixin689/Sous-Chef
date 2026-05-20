from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from app.config import settings
from app.rag.chunker import chunk_documents
from app.rag.corpus_loader import load_all_corpus_documents
from app.rag.schemas import Chunk, RetrievedChunk

# Future retrieval upgrades:
# - Hybrid retrieval: combine lexical TF-IDF/BM25 with dense embeddings.
# - Reranking: rerank top candidates with a cross-encoder or LLM-based scorer.
# - Query rewrite/decomposition: split cooking questions into targeted sub-queries.
# - Structured metadata extraction: pull timing/equipment/ingredient fields during ingestion.


class LexicalRetriever:
    def __init__(
        self,
        base_dir: Path | None = None,
        chunk_size: int = 900,
        overlap: int = 150,
    ) -> None:
        self.base_dir = base_dir or settings.data_dir / "corpora"
        self.chunk_size = chunk_size
        self.overlap = overlap
        self.documents_by_corpus: dict[str, list] = {"recipes": [], "techniques": []}
        self.chunks_by_corpus: dict[str, list[Chunk]] = {"recipes": [], "techniques": []}
        self.vectorizers: dict[str, TfidfVectorizer | None] = {"recipes": None, "techniques": None}
        self.matrices: dict[str, object | None] = {"recipes": None, "techniques": None}
        self.reload()

    def reload(self) -> None:
        self.documents_by_corpus = load_all_corpus_documents(self.base_dir)
        self.chunks_by_corpus = {
            corpus: chunk_documents(documents, chunk_size=self.chunk_size, overlap=self.overlap)
            for corpus, documents in self.documents_by_corpus.items()
        }

        for corpus, chunks in self.chunks_by_corpus.items():
            if not chunks:
                self.vectorizers[corpus] = None
                self.matrices[corpus] = None
                continue

            # Transparent MVP retrieval baseline: lexical TF-IDF over chunk text only.
            # Future upgrades can add hybrid retrieval, reranking, query rewriting,
            # and structured metadata at ingestion time without changing the UI contract.
            vectorizer = TfidfVectorizer(stop_words="english")
            matrix = vectorizer.fit_transform(chunk.text for chunk in chunks)
            self.vectorizers[corpus] = vectorizer
            self.matrices[corpus] = matrix

    def retrieve_recipes(self, query: str, top_k: int = 5) -> list[RetrievedChunk]:
        return self.retrieve("recipes", query, top_k=top_k)

    def retrieve_techniques(self, query: str, top_k: int = 5) -> list[RetrievedChunk]:
        return self.retrieve("techniques", query, top_k=top_k)

    def retrieve(self, corpus: str, query: str, top_k: int = 5) -> list[RetrievedChunk]:
        if corpus not in self.chunks_by_corpus or not query.strip():
            return []

        vectorizer = self.vectorizers.get(corpus)
        matrix = self.matrices.get(corpus)
        chunks = self.chunks_by_corpus.get(corpus, [])
        if not vectorizer or matrix is None or not chunks:
            return []

        query_vector = vectorizer.transform([query])
        similarity_scores = linear_kernel(query_vector, matrix).flatten()
        ranked_indices = similarity_scores.argsort()[::-1]

        results: list[RetrievedChunk] = []
        for index in ranked_indices:
            score = float(similarity_scores[index])
            if score <= 0:
                continue

            chunk = chunks[int(index)]
            results.append(
                RetrievedChunk(
                    **chunk.model_dump(),
                    score=score,
                    citation=f"{chunk.title} ({chunk.source_path}, chunk {chunk.chunk_index})",
                )
            )
            if len(results) >= top_k:
                break

        return results

    def stats(self) -> dict[str, dict[str, int]]:
        return {
            corpus: {
                "documents": len(self.documents_by_corpus.get(corpus, [])),
                "chunks": len(self.chunks_by_corpus.get(corpus, [])),
            }
            for corpus in ("recipes", "techniques")
        }
