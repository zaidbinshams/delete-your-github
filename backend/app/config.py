"""App settings, read from environment variables or backend/.env."""

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_FOLDER = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_FOLDER / ".env", extra="ignore")

    allowed_origins: list[str] = ["http://localhost:5173"]

    # When set, the API only answers requests that carry this secret, so nobody can go
    # around the region check in frontend/functions. Leave it empty while developing.
    proxy_secret: SecretStr = SecretStr("")

    # SecretStr prints as "**********", so the token can't leak into logs.
    github_token: SecretStr = SecretStr("")

    gemini_api_key: SecretStr = SecretStr("")
    # Tried in this order: the main model first, then the fallbacks. All have a free
    # tier. Free models are often busy, so one fallback is not enough.
    gemini_models: list[str] = [
        "gemini-helium",  # Best writing
        "gemini-3.1-flash-lite",  # Most available, but may be retired from May 2027
        "gemini-3.5-flash-lite",  # Its replacement
    ]
    gemini_timeout_seconds: float = 30  # Per model

    # Where results are saved: Turso if set, otherwise a local file.
    turso_database_url: str = ""
    turso_auth_token: SecretStr = SecretStr("")
    local_database: Path = BACKEND_FOLDER / "local.db"

    # Per visitor. Opening a saved review doesn't count.
    new_roasts_per_hour: int = 10

    # Each analyzed repo costs 3 GitHub requests.
    max_repos_with_token: int = 10
    max_repos_without_token: int = 5


settings = Settings()
