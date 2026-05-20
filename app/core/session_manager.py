from collections import defaultdict

from fastapi import WebSocket

from app.config import settings
from app.memory.schemas import ShortTermSessionMemory, TurnEntry
from app.memory.store import MemoryStore


class SessionManager:
    def __init__(self, store: MemoryStore | None = None) -> None:
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)
        self._session_cache: dict[str, ShortTermSessionMemory] = {}
        self._store = store or MemoryStore()

    async def connect(self, user_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections[user_id].add(websocket)
        self.get_session(user_id)

    def disconnect(self, user_id: str, websocket: WebSocket) -> None:
        connections = self._connections.get(user_id)
        if not connections:
            return

        connections.discard(websocket)
        if not connections:
            self._connections.pop(user_id, None)

    def count(self, user_id: str) -> int:
        return len(self._connections.get(user_id, set()))

    @property
    def store(self) -> MemoryStore:
        return self._store

    def set_store(self, store: MemoryStore) -> None:
        self._store = store
        self._session_cache = {}

    def clear_cache(self) -> None:
        self._session_cache = {}

    def get_session(self, user_id: str) -> ShortTermSessionMemory:
        if user_id not in self._session_cache:
            self._session_cache[user_id] = self._store.load_or_create_session(user_id)
        self._session_cache[user_id].user_id = user_id
        return self._session_cache[user_id]

    def save_session(self, user_id: str) -> None:
        self._store.save_session(user_id, self.get_session(user_id))

    def append_turn(self, user_id: str, role: str, text: str) -> ShortTermSessionMemory:
        session = self.get_session(user_id)
        session.recent_turns.append(TurnEntry(role=role, text=text))
        session.recent_turns = session.recent_turns[-settings.recent_turn_limit :]
        self.save_session(user_id)
        return session


session_manager = SessionManager()
