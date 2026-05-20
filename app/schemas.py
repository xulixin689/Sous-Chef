from typing import Literal, Union

from pydantic import BaseModel


class UserMessage(BaseModel):
    type: Literal["user_message"]
    text: str


class MemoryInspectorMessage(BaseModel):
    type: Literal["memory_inspector"]


class DebugRetrieveMessage(BaseModel):
    type: Literal["debug_retrieve"]
    corpus: Literal["recipes", "techniques"]
    query: str


ClientMessage = Union[UserMessage, MemoryInspectorMessage, DebugRetrieveMessage]
