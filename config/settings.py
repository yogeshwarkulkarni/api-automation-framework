"""Typed, environment-aware settings.

Resolution order for the active environment:
    explicit argument (pytest --env)  >  ENV shell variable  >  ENV in .env  >  "qa"

Base URLs come from config/environments.yaml and can be overridden per API with
``<BASE_URL_KEY>_BASE_URL`` environment variables (e.g. ORDERS_BASE_URL).
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, PositiveFloat, PositiveInt

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"
ENVIRONMENTS_FILE = CONFIG_DIR / "environments.yaml"
DEFAULT_ENV = "qa"

load_dotenv(PROJECT_ROOT / ".env", override=False)


class PerfSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    max_response_time_ms: PositiveInt
    max_payload_bytes: PositiveInt
    idempotency_calls: int = Field(ge=2)


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    env: str
    timeout_seconds: PositiveFloat
    retries: int = Field(ge=0)
    backoff_factor: float = Field(ge=0)
    verify_ssl: bool = True
    log_level: str = "INFO"
    perf: PerfSettings
    base_urls: dict[str, str]

    def base_url(self, key: str) -> str:
        override = os.getenv(f"{key.upper()}_BASE_URL")
        if override:
            return override.rstrip("/")
        try:
            return self.base_urls[key].rstrip("/")
        except KeyError:
            raise KeyError(
                f"No base URL for '{key}' in env '{self.env}'. "
                f"Add it under base_urls.{key}.{self.env} in {ENVIRONMENTS_FILE.name}"
            ) from None


def active_env(explicit: str | None = None) -> str:
    return (explicit or os.getenv("ENV") or DEFAULT_ENV).strip().lower()


@lru_cache(maxsize=None)
def get_settings(env: str | None = None) -> Settings:
    env = active_env(env)
    raw = yaml.safe_load(ENVIRONMENTS_FILE.read_text(encoding="utf-8")) or {}
    environments = raw.get("environments", {})
    if env not in environments:
        raise ValueError(f"Unknown ENV '{env}'. Known: {sorted(environments)}")

    base_urls = {}
    for key, per_env in (raw.get("base_urls") or {}).items():
        if env in (per_env or {}):
            base_urls[key] = per_env[env]

    return Settings(
        env=env,
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        base_urls=base_urls,
        **environments[env],
    )
