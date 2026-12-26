from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Environment settings. The defaults match docker-compose, so .env is optional."""

    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    database_url: str = (
        "postgresql+psycopg2://tradepulse:tradepulse@localhost:5433/tradepulse"
    )
    lake_root: str = "data/lake"
    pg_jdbc_jar: str = ""  # only Spark needs it


settings = Settings()
