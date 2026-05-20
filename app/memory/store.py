import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TypeVar

from pydantic import BaseModel

from app.config import settings
from app.memory.schemas import LongTermUserMemory, ShortTermSessionMemory, UserProfileMemory


MemoryModel = TypeVar("MemoryModel", bound=BaseModel)


class MemoryStore:
    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or settings.data_dir
        self.sessions_dir = self.base_dir / "sessions"
        self.user_memory_dir = self.base_dir / "memory" / "users"
        self.profile_memory_dir = self.base_dir / "memory" / "profiles"
        self._ensure_directories()

    def load_or_create_profile(self, user_id: str) -> UserProfileMemory:
        return self._load_or_create(self._profile_path(user_id), UserProfileMemory)

    def save_profile(self, user_id: str, profile: UserProfileMemory) -> None:
        self._atomic_write(self._profile_path(user_id), profile)

    def load_or_create_long_term(self, user_id: str) -> LongTermUserMemory:
        return self._load_or_create(self._long_term_path(user_id), LongTermUserMemory)

    def save_long_term(self, user_id: str, memory: LongTermUserMemory) -> None:
        self._atomic_write(self._long_term_path(user_id), memory)

    def load_or_create_session(self, user_id: str) -> ShortTermSessionMemory:
        return self._load_or_create(self._session_path(user_id), ShortTermSessionMemory)

    def save_session(self, user_id: str, session_memory: ShortTermSessionMemory) -> None:
        self._atomic_write(self._session_path(user_id), session_memory)

    def _ensure_directories(self) -> None:
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self.user_memory_dir.mkdir(parents=True, exist_ok=True)
        self.profile_memory_dir.mkdir(parents=True, exist_ok=True)

    def _session_path(self, user_id: str) -> Path:
        return self.sessions_dir / f"{user_id}.json"

    def _long_term_path(self, user_id: str) -> Path:
        return self.user_memory_dir / f"{user_id}_long_term.json"

    def _profile_path(self, user_id: str) -> Path:
        return self.profile_memory_dir / f"{user_id}_profile.json"

    def _load_or_create(self, path: Path, model_class: type[MemoryModel]) -> MemoryModel:
        if not path.exists():
            return self._hydrate_user_id(model_class(), path)

        data = json.loads(path.read_text(encoding="utf-8"))
        model = model_class.model_validate(data)
        return self._hydrate_user_id(model, path)

    def _atomic_write(self, path: Path, model: BaseModel) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        serialized = json.dumps(model.model_dump(mode="json"), indent=2)

        with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as temp_file:
            temp_file.write(serialized)
            temp_path = Path(temp_file.name)

        temp_path.replace(path)

    def _hydrate_user_id(self, model: MemoryModel, path: Path) -> MemoryModel:
        user_id = self._extract_user_id_from_path(path)

        if hasattr(model, "user_id"):
            model.user_id = user_id

        if isinstance(model, UserProfileMemory):
            for source_entry in model.memory_sources:
                source_entry.user_id = user_id

        return model

    def _extract_user_id_from_path(self, path: Path) -> str:
        file_name = path.name
        if file_name.endswith("_profile.json"):
            return file_name[: -len("_profile.json")]
        if file_name.endswith("_long_term.json"):
            return file_name[: -len("_long_term.json")]
        if file_name.endswith(".json"):
            return file_name[: -len(".json")]
        return ""
