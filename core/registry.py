"""Reads config/api_registry.yaml and exposes every registered API / endpoint."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from config.settings import CONFIG_DIR, PROJECT_ROOT

REGISTRY_FILE = CONFIG_DIR / "api_registry.yaml"
SCHEMAS_DIR = PROJECT_ROOT / "schemas"

KnownIssueCheck = Literal["status", "content_type", "non_empty_body", "schema", "response_time"]
HttpMethod = Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]


class EndpointSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    api: str = ""  # filled in from the parent ApiSpec
    name: str
    method: HttpMethod
    path: str
    path_params: dict[str, Any] = Field(default_factory=dict)
    schema_file: str | None = Field(default=None, alias="schema")
    expected_status: int = 200
    expected_content_type: str = "application/json"
    max_response_time_ms: int | None = None
    known_issues: dict[KnownIssueCheck, str] = Field(default_factory=dict)

    @property
    def id(self) -> str:
        return f"{self.api}.{self.name}"

    @property
    def schema_path(self) -> Path | None:
        return SCHEMAS_DIR / self.schema_file if self.schema_file else None

    def known_issue(self, check: KnownIssueCheck) -> str | None:
        return self.known_issues.get(check)


class ApiSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    description: str = ""
    base_url_key: str
    auth: dict[str, Any] = Field(default_factory=lambda: {"type": "none"})
    endpoints: list[EndpointSpec]

    @model_validator(mode="before")
    @classmethod
    def _stamp_api_name(cls, data: dict[str, Any]) -> dict[str, Any]:
        data = dict(data)
        data["endpoints"] = [{**ep, "api": data["name"]} for ep in data.get("endpoints", [])]
        return data

    def endpoint(self, name: str) -> EndpointSpec:
        for ep in self.endpoints:
            if ep.name == name:
                return ep
        raise KeyError(f"API '{self.name}' has no endpoint '{name}'. Known: {[e.name for e in self.endpoints]}")


class Registry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    apis: list[ApiSpec]

    @model_validator(mode="after")
    def _unique_names(self) -> "Registry":
        names = [a.name for a in self.apis]
        dupes = {n for n in names if names.count(n) > 1}
        if dupes:
            raise ValueError(f"Duplicate API names in registry: {sorted(dupes)}")
        return self

    def api(self, name: str) -> ApiSpec:
        for api in self.apis:
            if api.name == name:
                return api
        raise KeyError(f"API '{name}' is not registered in {REGISTRY_FILE.name}. Known: {self.api_names()}")

    def api_names(self) -> list[str]:
        return [a.name for a in self.apis]

    def all_endpoints(self) -> list[EndpointSpec]:
        return [ep for api in self.apis for ep in api.endpoints]


def load_registry(path: Path = REGISTRY_FILE) -> Registry:
    return Registry.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")) or {"apis": []})


@lru_cache(maxsize=1)
def get_registry() -> Registry:
    return load_registry()
