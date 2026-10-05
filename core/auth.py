"""Pluggable authentication strategies, selected by ``auth.type`` in api_registry.yaml.

Registry config holds environment-variable NAMES, never secret values:

    auth: {type: bearer, token_env: PAYMENTS_TOKEN}
    auth: {type: api_key, key_env: MAPS_KEY, header: X-API-Key}       # or in: query, param: key
    auth: {type: basic, username_env: SVC_USER, password_env: SVC_PASS}

New strategies register themselves with ``@register_auth("<type>")`` without touching
any other module.
"""
from __future__ import annotations

import os
from typing import Any, Callable

import requests
from requests.auth import AuthBase, HTTPBasicAuth


class AuthConfigError(ValueError):
    pass


_STRATEGIES: dict[str, Callable[[dict[str, Any]], AuthBase]] = {}


def register_auth(auth_type: str):
    def decorator(factory: Callable[[dict[str, Any]], AuthBase]):
        _STRATEGIES[auth_type] = factory
        return factory

    return decorator


def _secret(config: dict[str, Any], key: str) -> str:
    env_name = config.get(key)
    if not env_name:
        raise AuthConfigError(f"auth config is missing '{key}' (name of the env var holding the secret)")
    value = os.getenv(env_name)
    if not value:
        raise AuthConfigError(f"environment variable '{env_name}' (auth.{key}) is not set")
    return value


class NoAuth(AuthBase):
    def __call__(self, request: requests.PreparedRequest) -> requests.PreparedRequest:
        return request


class BearerToken(AuthBase):
    def __init__(self, token: str):
        self.token = token

    def __call__(self, request: requests.PreparedRequest) -> requests.PreparedRequest:
        request.headers["Authorization"] = f"Bearer {self.token}"
        return request


class ApiKey(AuthBase):
    def __init__(self, key: str, header: str | None = "X-API-Key", query_param: str | None = None):
        self.key, self.header, self.query_param = key, header, query_param

    def __call__(self, request: requests.PreparedRequest) -> requests.PreparedRequest:
        if self.query_param:
            request.prepare_url(request.url, {self.query_param: self.key})
        else:
            request.headers[self.header] = self.key
        return request


class Basic(HTTPBasicAuth):
    pass


@register_auth("none")
def _none(_: dict[str, Any]) -> AuthBase:
    return NoAuth()


@register_auth("bearer")
def _bearer(config: dict[str, Any]) -> AuthBase:
    return BearerToken(_secret(config, "token_env"))


@register_auth("api_key")
def _api_key(config: dict[str, Any]) -> AuthBase:
    key = _secret(config, "key_env")
    if config.get("in", "header") == "query":
        return ApiKey(key, header=None, query_param=config.get("param", "api_key"))
    return ApiKey(key, header=config.get("header", "X-API-Key"))


@register_auth("basic")
def _basic(config: dict[str, Any]) -> AuthBase:
    return Basic(_secret(config, "username_env"), _secret(config, "password_env"))


def build_auth(config: dict[str, Any] | None) -> AuthBase:
    config = config or {"type": "none"}
    auth_type = config.get("type", "none")
    try:
        factory = _STRATEGIES[auth_type]
    except KeyError:
        raise AuthConfigError(f"Unknown auth type '{auth_type}'. Registered: {sorted(_STRATEGIES)}") from None
    return factory(config)
