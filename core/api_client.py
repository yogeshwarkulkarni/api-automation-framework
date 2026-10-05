"""Generic HTTP client: one pooled session, every HTTP method, retries, timeout, logging.

Knows nothing about any specific API. Services build URLs; the client sends them.
"""
from __future__ import annotations

import time
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from requests.auth import AuthBase
from urllib3.util.retry import Retry

from utils.logger import get_logger

_SENSITIVE_HEADERS = {"authorization", "x-api-key", "cookie", "proxy-authorization"}
_BODY_LOG_LIMIT = 2000
RETRY_STATUSES = (429, 502, 503, 504)


class ApiClient:
    def __init__(
        self,
        timeout_seconds: float = 10,
        retries: int = 2,
        backoff_factor: float = 0.3,
        verify_ssl: bool = True,
        default_headers: dict[str, str] | None = None,
    ):
        self.timeout = timeout_seconds
        self.verify = verify_ssl
        self.log = get_logger("api_client")
        self.session = requests.Session()
        self.session.headers.update({"Accept": "application/json", **(default_headers or {})})
        retry = Retry(
            total=retries,
            backoff_factor=backoff_factor,
            status_forcelist=RETRY_STATUSES,
            allowed_methods=frozenset({"GET", "HEAD", "OPTIONS", "PUT", "DELETE"}),
            raise_on_status=False,
            respect_retry_after_header=True,
        )
        adapter = HTTPAdapter(max_retries=retry)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

    def request(
        self,
        method: str,
        url: str,
        *,
        auth: AuthBase | None = None,
        timeout: float | None = None,
        **kwargs: Any,
    ) -> tuple[requests.Response, float]:
        """Send a request and return (response, wall-clock elapsed ms incl. body download)."""
        method = method.upper()
        self._log_request(method, url, kwargs)
        started = time.perf_counter()
        response = self.session.request(
            method, url, auth=auth, timeout=timeout or self.timeout, verify=self.verify, **kwargs
        )
        _ = response.content  # force body download so elapsed covers the full transfer
        elapsed_ms = (time.perf_counter() - started) * 1000
        self._log_response(response, elapsed_ms)
        return response, elapsed_ms

    def get(self, url: str, **kwargs: Any):
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any):
        return self.request("POST", url, **kwargs)

    def put(self, url: str, **kwargs: Any):
        return self.request("PUT", url, **kwargs)

    def patch(self, url: str, **kwargs: Any):
        return self.request("PATCH", url, **kwargs)

    def delete(self, url: str, **kwargs: Any):
        return self.request("DELETE", url, **kwargs)

    def head(self, url: str, **kwargs: Any):
        return self.request("HEAD", url, **kwargs)

    def options(self, url: str, **kwargs: Any):
        return self.request("OPTIONS", url, **kwargs)

    def close(self) -> None:
        self.session.close()

    def _log_request(self, method: str, url: str, kwargs: dict[str, Any]) -> None:
        headers = {
            k: ("***" if k.lower() in _SENSITIVE_HEADERS else v) for k, v in (kwargs.get("headers") or {}).items()
        }
        self.log.info("--> %s %s params=%s headers=%s", method, url, kwargs.get("params"), headers)
        if "json" in kwargs or "data" in kwargs:
            self.log.debug("--> body: %s", str(kwargs.get("json", kwargs.get("data")))[:_BODY_LOG_LIMIT])

    def _log_response(self, response: requests.Response, elapsed_ms: float) -> None:
        self.log.info(
            "<-- %s %s (%.0f ms, %d bytes, %s)",
            response.status_code,
            response.reason,
            elapsed_ms,
            len(response.content),
            response.headers.get("Content-Type"),
        )
        self.log.debug("<-- body: %s", response.text[:_BODY_LOG_LIMIT])
