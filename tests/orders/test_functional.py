"""Orders: smoke checks and field-level business rules."""
from __future__ import annotations

from datetime import date

import pytest

from utils import validators as v

pytestmark = [pytest.mark.orders]


@pytest.mark.smoke
def test_get_order_returns_200(order_response, order_service):
    """ORD-001: GET order returns 200 OK."""
    v.assert_status(order_response, order_service.endpoint("get_order").expected_status)


@pytest.mark.smoke
@pytest.mark.xfail(strict=True, raises=AssertionError, reason="F-1: served as text/plain; charset=utf-8 instead of application/json")
def test_get_order_returns_json_content_type(order_response, order_service):
    """ORD-002: Content-Type is application/json."""
    v.assert_content_type(order_response, order_service.endpoint("get_order").expected_content_type)


@pytest.mark.smoke
def test_get_order_body_is_non_empty_json_object(order_response):
    """ORD-003: body is non-empty and parses to a JSON object."""
    v.assert_non_empty_body(order_response)
    v.assert_json_body(order_response, dict)


@pytest.mark.functional
def test_order_id_format(order, expected):
    """ORD-009: order.id matches ^TSLA-ORD-\\d{4}-\\d+$."""
    v.assert_matches(order.id, expected["id_pattern"], "order.id")


@pytest.mark.functional
def test_customer_email_is_valid(order):
    """ORD-010: customer email is a valid address."""
    v.assert_valid_email(order.customer.email, "order.customer.email")


@pytest.mark.functional
def test_customer_name_is_non_empty(order):
    """ORD-011: customer name is non-blank."""
    v.assert_non_empty_str(order.customer.name, "order.customer.name")


@pytest.mark.functional
def test_vehicle_year_in_sensible_range(order, expected):
    """ORD-012: vehicle year within 2012..current year + 1."""
    upper = date.today().year + expected["year_max_offset_from_current"]
    v.assert_in_range(order.vehicle.year, expected["year_min"], upper, "order.vehicle.year")


@pytest.mark.functional
def test_vehicle_model_is_allowed(order, expected):
    """ORD-013: vehicle model is in the allowed list."""
    v.assert_one_of(order.vehicle.model, expected["allowed_models"], "order.vehicle.model")


@pytest.mark.functional
def test_vehicle_variant_is_non_empty(order):
    """ORD-014: vehicle variant is non-blank."""
    v.assert_non_empty_str(order.vehicle.variant, "order.vehicle.variant")


@pytest.mark.functional
@pytest.mark.parametrize("spec", ["range_miles", "horsepower"])
def test_vehicle_spec_is_positive_int(order, spec):
    """ORD-015: vehicle spec is a positive integer."""
    v.assert_positive_int(getattr(order.vehicle.specs, spec), f"order.vehicle.specs.{spec}")


@pytest.mark.functional
def test_options_non_empty(order):
    """ORD-016: options list is non-empty."""
    v.assert_non_empty_collection(order.vehicle.options, "order.vehicle.options")


@pytest.mark.functional
def test_every_option_has_name(order):
    """ORD-017: every option has a non-empty name."""
    v.assert_non_empty_collection(order.vehicle.options, "order.vehicle.options")
    for i, option in enumerate(order.vehicle.options):
        v.assert_non_empty_str(option.name, f"order.vehicle.options[{i}].name")


@pytest.mark.functional
def test_every_option_price_positive(order):
    """ORD-018: every option price is a positive integer."""
    v.assert_non_empty_collection(order.vehicle.options, "order.vehicle.options")
    for i, option in enumerate(order.vehicle.options):
        v.assert_positive_int(option.price, f"order.vehicle.options[{i}].price")
