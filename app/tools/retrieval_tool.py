from app.rag.retriever import LexicalRetriever
from app.tools.schemas import ToolResult, success_result


retriever = LexicalRetriever()


def set_retriever(new_retriever: LexicalRetriever) -> None:
    global retriever
    retriever = new_retriever


def retrieve_recipes(query: str, top_k: int = 5) -> ToolResult:
    retriever.reload()
    results = retriever.retrieve_recipes(query, top_k=top_k)
    return success_result(
        "retrieval.retrieve_recipes",
        {"results": [_serialize_result(result) for result in results]},
        activity_messages=[f"[RAG] Retrieved {len(results)} recipe chunks for query: {query}"],
    )


def retrieve_techniques(query: str, top_k: int = 5) -> ToolResult:
    retriever.reload()
    results = retriever.retrieve_techniques(query, top_k=top_k)
    return success_result(
        "retrieval.retrieve_techniques",
        {"results": [_serialize_result(result) for result in results]},
        activity_messages=[f"[RAG] Retrieved {len(results)} technique chunks for query: {query}"],
    )


def _serialize_result(result) -> dict:
    return {
        "title": result.title,
        "citation": result.citation,
        "score": result.score,
        "snippet": result.text[:220],
        "doc_id": result.doc_id,
        "chunk_id": result.chunk_id,
        "source_path": result.source_path,
    }


retrieve_recipes_tool = retrieve_recipes
retrieve_techniques_tool = retrieve_techniques
