from pathlib import Path

from pydantic import BaseModel


class Settings(BaseModel):
    app_name: str = "Anytime AI Sous-Chef"
    host: str = "127.0.0.1"
    port: int = 8000
    data_dir: Path = Path(__file__).resolve().parent.parent / "data"
    corpora_dir: Path = Path(__file__).resolve().parent.parent / "data" / "corpora"
    static_dir: Path = Path(__file__).resolve().parent.parent / "static"
    recent_turn_limit: int = 10
    fake_response: str = (
        "I received your request. In the next steps, I will plan dishes, "
        "retrieve recipes, update timers, and guide you through cooking."
    )
    stream_delay_seconds: float = 0.05


settings = Settings()
