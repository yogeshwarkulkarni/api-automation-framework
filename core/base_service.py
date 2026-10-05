"""BaseService: the Service Object Model base class.

A concrete service sets ``api_name`` (its key in api_registry.yaml) and exposes
business-named methods that delegate to ``self.call(endpoint_name, ...)``.
Services never assert; they return ``ApiResponse`` objects.
"""
from __future__ import annotations

from typing import Any, ClassVar

from pydantic import BaseModel

from config.settings import Settings
from core.api_client import ApiClient
from core.api_response import ApiResponse
from core.auth import build_auth
from core.registry import ApiSpec, EndpointSpec, Registry, get_registry


class BaseService:
    api_name: ClassVar[str] = ""
    #: endpoint name -> pydantic model used to parse its happy-path response
    models: ClassVar[dict[str, type[BaseModel]]] = {}

    def __init__(
        self,
        client: ApiClient,
        settings: Settings,
        registry: Registry | None = None,
        api_name: str | None = None,
    ):
        self.client = client
        self.settings = settings
        self.registry = registry or get_registry()
        self.spec: ApiSpec = self.registry.api(api_name or self.api_name)
        self.base_url = settings.base_url(self.spec.base_url_key)
        self.auth = build_auth(self.spec.auth)

    # -- URL building -----------------------------------------------------------------
    def endpoint(self, name: str) -> EndpointSpec:
        return self.spec.endpoint(name)

    def endpoint_url(self, endpoint_name: str, **path_params: Any) -> str:
        ep = self.endpoint(endpoint_name)
        params = {**ep.path_params, **path_params}
        try:
            path = ep.path.format(**params)
        except KeyError as missing:
            raise ValueError(f"Endpoint '{ep.id}' needs path param {missing}; got {sorted(params)}") from None
        return f"{self.base_url}/{path.lstrip('/')}"

    # -- Sending ------------------------------------------------------------------------
    def call(
        self,
        endpoint_name: str,
        *,
        method: str | None = None,
        path_params: dict[str, Any] | None = None,
        **request_kwargs: Any,
    ) -> ApiResponse:
        """Call a registered endpoint. ``method`` overrides the registered method (negative tests)."""
        ep = self.endpoint(endpoint_name)
        url = self.endpoint_url(endpoint_name, **(path_params or {}))
        raw, elapsed_ms = self.client.request(method or ep.method, url, auth=self.auth, **request_kwargs)
        return ApiResponse(raw, elapsed_ms, self.models.get(endpoint_name))


class GenericService(BaseService):
    """Service for any registered API, driven purely by the registry (used by tests/common)."""

    def __init__(self, api_name: str, client: ApiClient, settings: Settings, registry: Registry | None = None):
        super().__init__(client, settings, registry, api_name=api_name)
