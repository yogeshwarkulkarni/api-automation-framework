"""Orders: negative cases — bad refs, unsupported methods, malformed JSON, mutated payloads.

Mutation cases are generated from the JSON schema, so new fields are covered automatically.
"""
from __future__ import annotations

import pytest
import responses

from core.api_response import InvalidJsonError
from core.registry import get_registry
from models.orders.order import OrderEnvelope
from utils import payload_mutator as pm
from utils import validators as v
from utils.testdata import load_testdata

pytestmark = [pytest.mark.orders, pytest.mark.negative]
DATA = load_testdata("orders")
SCHEMA = v.load_schema(get_registry().api("orders").endpoint("get_order").schema_path)
REQUIRED_PATHS = pm.required_paths(SCHEMA)
ALL_PATHS = [path for path, _, _ in pm.schema_paths(SCHEMA)]
OBJECT_PATHS = pm.object_paths(SCHEMA)


@pytest.mark.parametrize("order_ref", DATA["invalid_order_refs"])
def test_unknown_order_ref_returns_404(order_service, order_ref):
    """ORD-026: unknown order ref returns 404."""
    v.assert_status(order_service.get_order(order_ref), 404)


@pytest.mark.parametrize("method", DATA["unsupported_methods"])
def test_unsupported_method_rejected(order_service, method):
    """ORD-027: unsupported method is rejected with a 4xx and no order body."""
    response = order_service.send_order_request(method, payload={"order": {"id": "TSLA-ORD-2025-1"}})
    v.assert_client_error(response)
    assert '"order"' not in response.text, (
        f"{method}: expected no order data in the rejection body, got {response.text[:200]!r}"
    )


@pytest.mark.xfail(strict=True, raises=AssertionError, reason="F-2: unsupported methods return 403 Forbidden (HTML) instead of 405")
def test_unsupported_method_returns_405(order_service):
    """ORD-028: unsupported method returns 405 Method Not Allowed."""
    v.assert_status(order_service.send_order_request("POST", payload={}), 405)


@pytest.mark.parametrize("body", DATA["malformed_bodies"].values(), ids=list(DATA["malformed_bodies"]))
def test_malformed_json_raises_clear_error(order_service, body):
    """ORD-029: malformed JSON (mocked) surfaces as InvalidJsonError for .json() and .model."""
    with responses.RequestsMock() as mock:
        mock.add(responses.GET, order_service.order_url(), body=body, status=200, content_type="application/json")
        response = order_service.get_order()
    v.assert_status(response, 200)
    with pytest.raises(InvalidJsonError):
        response.json()
    with pytest.raises(InvalidJsonError):
        _ = response.model


@pytest.mark.parametrize("path", REQUIRED_PATHS)
def test_missing_field_fails_validation(order_payload, path):
    """ORD-030: removing a required field fails schema and model validation."""
    mutated = pm.remove_field(order_payload, path)
    v.assert_schema_rejects(mutated, SCHEMA, f"missing {path}")
    v.assert_model_rejects(OrderEnvelope, mutated, f"missing {path}")


@pytest.mark.parametrize("path", ALL_PATHS)
def test_wrong_type_fails_validation(order_payload, path):
    """ORD-031: changing a field's type fails schema and model validation."""
    mutated = pm.change_type(order_payload, path)
    v.assert_schema_rejects(mutated, SCHEMA, f"wrong type at {path}")
    v.assert_model_rejects(OrderEnvelope, mutated, f"wrong type at {path}")


@pytest.mark.parametrize("path", ALL_PATHS)
def test_null_value_fails_validation(order_payload, path):
    """ORD-032: null in a non-nullable field fails schema and model validation."""
    mutated = pm.nullify(order_payload, path)
    v.assert_schema_rejects(mutated, SCHEMA, f"null at {path}")
    v.assert_model_rejects(OrderEnvelope, mutated, f"null at {path}")


@pytest.mark.parametrize("path", OBJECT_PATHS, ids=[p or "$" for p in OBJECT_PATHS])
def test_unexpected_key_fails_validation(order_payload, path):
    """ORD-033: an unexpected key in any object fails schema and model validation."""
    mutated = pm.add_field(order_payload, path)
    v.assert_schema_rejects(mutated, SCHEMA, f"extra key at {path or '$'}")
    v.assert_model_rejects(OrderEnvelope, mutated, f"extra key at {path or '$'}")


@pytest.mark.parametrize("path, value", DATA["invalid_values"].values(), ids=list(DATA["invalid_values"]))
def test_business_invalid_value_fails_schema(order_payload, path, value):
    """ORD-034: a business-invalid value fails schema validation."""
    v.assert_schema_rejects(pm.set_field(order_payload, path, value), SCHEMA, f"{path}={value!r}")
