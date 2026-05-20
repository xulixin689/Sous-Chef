from pathlib import Path

from app.config import settings
from app.rag.schemas import Document


SUPPORTED_SUFFIXES = {".md", ".txt"}


def load_all_corpus_documents(base_dir: Path | None = None) -> dict[str, list[Document]]:
    corpora_root = base_dir or settings.data_dir / "corpora"
    return {
        "recipes": load_corpus_documents(corpora_root / "recipes", "recipes"),
        "techniques": load_corpus_documents(corpora_root / "techniques", "techniques"),
    }


def load_corpus_documents(directory: Path, corpus: str) -> list[Document]:
    if not directory.exists():
        print(f"[RAG] Warning: corpus directory does not exist: {directory}")
        return []

    paths = sorted(path for path in directory.iterdir() if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES)
    if not paths:
        print(f"[RAG] Warning: no {corpus} documents found in {directory}")
        return []

    documents: list[Document] = []
    for path in paths:
        raw_text = path.read_text(encoding="utf-8").strip()
        title = _infer_title(raw_text, path)
        documents.append(
            Document(
                corpus=corpus,
                doc_id=path.stem,
                title=title,
                source_path=f"{corpus}/{path.name}",
                raw_text=raw_text,
            )
        )
    return documents


def _infer_title(raw_text: str, path: Path) -> str:
    for line in raw_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return path.stem.replace("_", " ").replace("-", " ").title()
