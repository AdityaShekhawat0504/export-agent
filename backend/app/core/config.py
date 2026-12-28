"""All settings in one place, read from the environment or backend/.env."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/exportdb"
    sql_echo: bool = False

    openai_api_key: str = ""
    openai_model: str = "gpt-6-luna"
    openai_timeout_seconds: float = 45

    sanctions_file: Path = BACKEND_DIR / "data" / "sanctions.json"
    sanctions_max_age_days: int = 7


settings = Settings()
