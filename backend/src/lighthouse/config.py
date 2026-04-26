"""Environment-driven settings via pydantic-settings.

`.env` at the repo root or process env both work. Secrets are never logged.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


_REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(_REPO_ROOT / ".env", _REPO_ROOT.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    openai_api_key: SecretStr = Field(default=SecretStr(""))
    om_sandbox_token: SecretStr = Field(default=SecretStr(""))

    om_base_url: str = Field(default="https://sandbox.open-metadata.org/api/v1", alias="LIGHTHOUSE_OM_BASE_URL")
    om_ui_base_url: str = Field(default="https://sandbox.open-metadata.org", alias="LIGHTHOUSE_OM_UI_BASE_URL")
    backend_port: int = Field(default=8000, alias="LIGHTHOUSE_BACKEND_PORT")
    frontend_port: int = Field(default=3000, alias="LIGHTHOUSE_FRONTEND_PORT")
    cache_dir: str = Field(default=".cache/om", alias="LIGHTHOUSE_CACHE_DIR")
    cache_ttl_seconds: int = Field(default=3600, alias="LIGHTHOUSE_CACHE_TTL_SECONDS")
    log_level: str = Field(default="info", alias="LIGHTHOUSE_LOG_LEVEL")

    openai_model_cheap: str = Field(default="gpt-4o-mini")
    openai_model_smart: str = Field(default="gpt-4o")

    @property
    def has_om_token(self) -> bool:
        return bool(self.om_sandbox_token.get_secret_value())

    @property
    def has_openai_key(self) -> bool:
        return bool(self.openai_api_key.get_secret_value())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
