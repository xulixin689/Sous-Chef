from app.rag.schemas import Chunk, Document


def chunk_documents(
    documents: list[Document],
    chunk_size: int = 900,
    overlap: int = 150,
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for document in documents:
        chunks.extend(chunk_document(document, chunk_size=chunk_size, overlap=overlap))
    return chunks


def chunk_document(document: Document, chunk_size: int = 900, overlap: int = 150) -> list[Chunk]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be non-negative and smaller than chunk_size")

    text = document.raw_text
    chunks: list[Chunk] = []
    start = 0
    chunk_index = 0

    while start < len(text):
        end = min(len(text), start + chunk_size)
        candidate = text[start:end]
        leading_trim = len(candidate) - len(candidate.lstrip())
        trailing_trim = len(candidate) - len(candidate.rstrip())
        char_start = start + leading_trim
        char_end = end - trailing_trim

        if char_end > char_start:
            chunk_text = text[char_start:char_end]
            if chunk_text.strip():
                chunks.append(
                    Chunk(
                        corpus=document.corpus,
                        doc_id=document.doc_id,
                        title=document.title,
                        chunk_id=f"chunk-{chunk_index}",
                        source_path=document.source_path,
                        chunk_index=chunk_index,
                        text=chunk_text,
                        char_start=char_start,
                        char_end=char_end,
                    )
                )
                chunk_index += 1

        if end >= len(text):
            break
        start = end - overlap

    return chunks
