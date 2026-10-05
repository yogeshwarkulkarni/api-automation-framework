"""Orders: contract (schema/model/keys/types) and cross-field data integrity."""
from __future__ import annotations

import pytest

from models.orders.order import OrderEnvelope
from utils import validators as v
from utils.payload_mutator import get_value
from utils.testdata import load_testdata

pytestmark = [pytest.mark.orders]
DATA = load_testdata("orders")


@pytest.mark.contract
def test_body_matches_json_schema(order_response, order_schema):
    """ORD-004: body validates against the JSON schema (2020-12, additionalProperties=false)."""
    v.assert_schema(order_response.json(), order_schema)


@pytest.mark.contract
def test_body_parses_into_strict_model(order_response):
    """ORD-005: body parses into the strict pydantic OrderEnvelope."""
    v.assert_model_parses(OrderEnvelope, order_response.json())


def _object_at(payload, path):
    return payload if path == "$" else get_value(payload, path)


@pytest.mark.contract
@pytest.mark.parametrize("path, keys", DATA["object_keys"].items(), ids=list(DATA["object_keys"]))
def test_required_keys_present(order_payload, path, keys):
    """ORD-006: required keys are present at every object level."""
    v.assert_keys(_object_at(order_payload, path), keys, path)


@pytest.mark.contract
@pytest.mark.parametrize("path, keys", DATA["object_keys"].items(), ids=list(DATA["object_keys"]))
def test_no_unexpected_keys(order_payload, path, keys):
    """ORD-007: no unexpected keys at any object level."""
    v.assert_keys(_object_at(order_payload, path), keys, path, exact=True)


@pytest.mark.contract
@pytest.mark.parametrize("path, json_type", DATA["field_types"].items(), ids=list(DATA["field_types"]))
def test_field_type(order_payload, path, json_type):
    """ORD-008: each field has the correct JSON type."""
    v.assert_json_type(get_value(order_payload, path), json_type, path)


@pytest.mark.functional
@pytest.mark.integrity
def test_option_names_unique(order):
    """ORD-019: option names are unique."""
    v.assert_unique([o.name for o in order.vehicle.options], "order.vehicle.options[*].name")


@pytest.mark.functional
@pytest.mark.integrity
def test_total_positive(order):
    """ORD-020: total is a positive integer."""
    v.assert_positive_int(order.total, "order.total")


@pytest.mark.functional
@pytest.mark.integrity
def test_total_covers_options(order):
    """ORD-021: total >= sum of option prices."""
    options_sum = sum(o.price for o in order.vehicle.options)
    v.assert_gte(order.total, options_sum, "order.total", "sum of option prices")


@pytest.mark.functional
@pytest.mark.integrity
@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason="F-3: total (113034) != sum of options (16500) and no base price/tax/fee fields are exposed",
)
def test_total_fully_itemised(order):
    """ORD-022: total equals the sum of all line items present in the payload."""
    v.assert_equal(order.total, sum(o.price for o in order.vehicle.options), "order.total vs sum(line items)")


@pytest.mark.functional
@pytest.mark.integrity
def test_id_year_consistent_with_vehicle_year(order):
    """ORD-023: year embedded in order.id matches vehicle.year (soft check, ambiguity A4)."""
    id_year = int(order.id.split("-")[2])
    v.soft_check(
        id_year == order.vehicle.year,
        f"order.id year {id_year} differs from vehicle.year {order.vehicle.year} (may be order year)",
    )


@pytest.mark.functional
@pytest.mark.integrity
@pytest.mark.parametrize("path, value", DATA["golden_values"].items(), ids=list(DATA["golden_values"]))
def test_golden_value(order_payload, path, value):
    """ORD-024: field equals the golden value from testdata."""
    v.assert_equal(get_value(order_payload, path), value, path)


@pytest.mark.contract
@pytest.mark.integrity
def test_model_round_trip_equals_raw_json(order_response):
    """ORD-025: model_dump of the parsed model equals the raw JSON (no coercion or loss)."""
    v.assert_equal(order_response.model.model_dump(by_alias=True), order_response.json(), "model round-trip")
