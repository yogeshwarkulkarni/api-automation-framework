"""Typed response wrapper returned by every service method."""
from __future__ import annotations

import json
from functools import cached_property
from typing import Any, Generic, TypeVar

import requests
from pydantic import BaseModel

M = TypeVar("M", bound=BaseModel)


class InvalidJsonError(ValueError):
    """The response body is not valid JSON."""


class ApiResponse(Generic[M]):
    """Raw response + lazily parsed JSON + lazily parsed pydantic model + elapsed time.

    Parsing is lazy so negative calls (404, 403, malformed bodies) can still be wrapped
    and inspected; accessing ``.json()`` or ``.model`` on a bad body raises.
    """

    def __init__(self, raw: requests.Response, elapsed_ms: float, model_cls: type[M] | None = None):
        self.raw = raw
        self.elapsed_ms = elapsed_ms
        self.model_cls = model_cls

    @property
    def status_code(self) -> int:
        return self.raw.status_code

    @property
    def headers(self) -> requests.structures.CaseInsensitiveDict:
        return self.raw.headers

    @property
    def text(self) -> str:
        return self.raw.text

    @property
    def content(self) -> bytes:
        return self.raw.content

    @property
    def size_bytes(self) -> int:
        return len(self.raw.content)

    @property
    def content_type(self) -> str:
        """Media type without parameters, lower-cased (e.g. 'application/json')."""
        return self.headers.get("Content-Type", "").split(";")[0].strip().lower()

    @property
    def url(self) -> str:
        return self.raw.url

    @property
    def method(self) -> str:
        return self.raw.request.method

    @cached_property
    def _parsed_json(self) -> Any:
        # Parse the body ourselves rather than trusting Content-Type: some servers
        # return valid JSON labelled text/plain, and the contract tests report that separately.
        try:
            return json.loads(self.raw.content.decode(self.raw.encoding or "utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise InvalidJsonError(
                f"{self.method} {self.url} returned a body that is not valid JSON ({exc}); "
                f"first 200 chars: {self.text[:200]!r}"
            ) from exc

    def json(self) -> Any:
        return self._parsed_json

    @cached_property
    def model(self) -> M:
        if self.model_cls is None:
            raise TypeError(f"No model registered for {self.method} {self.url}")
        return self.model_cls.model_validate(self.json())

    def __repr__(self) -> str:
        return f"<ApiResponse {self.method} {self.url} -> {self.status_code} in {self.elapsed_ms:.0f} ms>"
