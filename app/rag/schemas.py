from pydantic import BaseModel


class Document(BaseModel):
    corpus: str
    doc_id: str
    title: str
    source_path: str
    raw_text: str


class Chunk(BaseModel):
    corpus: str
    doc_id: str
    title: str
    chunk_id: str
    source_path: str
    chunk_index: int
    text: str
    char_start: int
    char_end: int


class RetrievedChunk(Chunk):
    score: float
    citation: str
