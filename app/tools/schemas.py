from typing import Any

from pydantic import BaseModel, Field


class ToolResult(BaseModel):
    success: bool
    tool_name: str
    data: dict[str, Any] = Field(default_factory=dict)
    activity_messages: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None


def success_result(
    tool_name: str,
    data: dict[str, Any],
    activity_messages: list[str] | None = None,
    warnings: list[str] | None = None,
) -> ToolResult:
    return ToolResult(
        success=True,
        tool_name=tool_name,
        data=data,
        activity_messages=activity_messages or [],
        warnings=warnings or [],
        error=None,
    )


def failure_result(
    tool_name: str,
    error: str,
    data: dict[str, Any] | None = None,
    activity_messages: list[str] | None = None,
    warnings: list[str] | None = None,
) -> ToolResult:
    return ToolResult(
        success=False,
        tool_name=tool_name,
        data=data or {},
        activity_messages=activity_messages or [],
        warnings=warnings or [],
        error=error,
    )
