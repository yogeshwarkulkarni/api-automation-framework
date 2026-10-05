"""Generic contract tests, auto-parametrized over EVERY endpoint in config/api_registry.yaml.

A newly registered API gets these tests with zero code changes. Each test is tagged
with the API's marker (e.g. -m orders) and the layer marker (smoke/contract/perf).
Registry ``known_issues`` turn a check into xfail(strict=True) for that endpoint only.
"""
from __future__ import annotations

import pytest

from core.api_response import ApiResponse
from core.registry import EndpointSpec, get_registry
from utils import validators as v

pytestmark = pytest.mark.registry

ENDPOINTS = get_registry().all_endpoints()


def endpoint_params(check: str) -> list:
    params = []
    for ep in ENDPOINTS:
        marks = [getattr(pytest.mark, ep.api)]
        reason = ep.known_issue(check)
        if reason:
            marks.append(pytest.mark.xfail(strict=True, raises=AssertionError, reason=reason))
        params.append(pytest.param(ep, id=ep.id, marks=marks))
    return params


@pytest.fixture(scope="session")
def _response_cache() -> dict[str, ApiResponse]:
    return {}


@pytest.fixture
def call_endpoint(service_factory, _response_cache):
    """One real call per endpoint per worker; checks below share it."""

    def call(ep: EndpointSpec) -> ApiResponse:
        if ep.id not in _response_cache:
            _response_cache[ep.id] = service_factory(ep.api).call(ep.name)
        return _response_cache[ep.id]

    return call


@pytest.mark.smoke
@pytest.mark.parametrize("endpoint", endpoint_params("status"))
def test_endpoint_returns_expected_status(endpoint: EndpointSpec, call_endpoint):
    """REG-001: endpoint returns its registered expected_status."""
    v.assert_status(call_endpoint(endpoint), endpoint.expected_status)


@pytest.mark.smoke
@pytest.mark.parametrize("endpoint", endpoint_params("content_type"))
def test_endpoint_returns_expected_content_type(endpoint: EndpointSpec, call_endpoint):
    """REG-002: endpoint returns its registered expected_content_type."""
    v.assert_content_type(call_endpoint(endpoint), endpoint.expected_content_type)


@pytest.mark.smoke
@pytest.mark.parametrize("endpoint", endpoint_params("non_empty_body"))
def test_endpoint_returns_non_empty_body(endpoint: EndpointSpec, call_endpoint):
    """REG-003: endpoint returns a non-empty body."""
    v.assert_non_empty_body(call_endpoint(endpoint))


@pytest.mark.contract
@pytest.mark.parametrize("endpoint", endpoint_params("schema"))
def test_registered_schema_is_valid(endpoint: EndpointSpec):
    """REG-004: the registered schema file exists and is a valid Draft 2020-12 schema."""
    assert endpoint.schema_path is not None, f"{endpoint.id}: expected a 'schema' entry in the registry, got none"
    assert endpoint.schema_path.is_file(), f"{endpoint.id}: expected schema file at {endpoint.schema_path}, not found"
    v.assert_valid_schema_document(v.load_schema(endpoint.schema_path), str(endpoint.schema_path))


@pytest.mark.contract
@pytest.mark.parametrize("endpoint", endpoint_params("schema"))
def test_endpoint_body_matches_schema(endpoint: EndpointSpec, call_endpoint):
    """REG-005: response body validates against the registered JSON schema."""
    if endpoint.schema_path is None:
        pytest.fail(f"{endpoint.id}: expected a 'schema' entry in the registry, got none")
    response = call_endpoint(endpoint)
    v.assert_schema(v.assert_json_body(response, object), v.load_schema(endpoint.schema_path))


@pytest.mark.perf
@pytest.mark.parametrize("endpoint", endpoint_params("response_time"))
def test_endpoint_responds_within_threshold(endpoint: EndpointSpec, call_endpoint, settings):
    """REG-006: response time is below the env threshold (or the endpoint's registry override)."""
    threshold = endpoint.max_response_time_ms or settings.perf.max_response_time_ms
    v.assert_response_time(call_endpoint(endpoint), threshold)
