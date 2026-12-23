"""App settings, read from environment variables or backend/.env."""

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    allowed_origins: list[str] = ["http://localhost:5173"]

    # SecretStr prints as "**********", so the token can't leak into logs.
    github_token: SecretStr = SecretStr("")

    # Each analyzed repo costs 3 GitHub requests.
    max_repos_with_token: int = 10
    max_repos_without_token: int = 5


settings = Settings()
