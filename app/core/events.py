from typing import Any


def token_event(text: str) -> dict[str, Any]:
    return {"type": "token", "text": text}


def activity_event(message: str) -> dict[str, Any]:
    return {"type": "activity", "message": message}


def plan_update_event(rows: list[dict[str, str]]) -> dict[str, Any]:
    return {"type": "plan_update", "rows": rows}


def memory_summary_event(summary: str) -> dict[str, str]:
    return {"type": "memory_summary", "summary": summary}


def rag_results_event(corpus: str, results: list[dict[str, Any]]) -> dict[str, Any]:
    return {"type": "rag_results", "corpus": corpus, "results": results}


def tool_result_event(result: dict[str, Any]) -> dict[str, Any]:
    return {"type": "tool_result", "result": result}


def done_event() -> dict[str, str]:
    return {"type": "done"}


def error_event(message: str) -> dict[str, str]:
    return {"type": "error", "message": message}
