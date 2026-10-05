"""Orders: latency, payload size, idempotency, headers."""
from __future__ import annotations

import pytest

from utils import validators as v

pytestmark = [pytest.mark.orders, pytest.mark.perf]


def test_response_time_within_threshold(order_service, settings):
    """ORD-035: response time is below the env threshold."""
    v.assert_response_time(order_service.get_order(), settings.perf.max_response_time_ms)


def test_payload_size_sane(order_response, settings):
    """ORD-036: payload size within 1..max bytes and equal to Content-Length."""
    v.assert_payload_size(order_response, settings.perf.max_payload_bytes)


def test_repeated_calls_return_identical_body(order_service, settings):
    """ORD-037: repeated calls return an identical body (idempotent GET)."""
    bodies = [order_service.get_order().json() for _ in range(settings.perf.idempotency_calls)]
    v.assert_identical(bodies, "response body")


def test_repeated_calls_return_same_etag(order_service, settings):
    """ORD-038: repeated calls return the same ETag."""
    responses = [order_service.get_order() for _ in range(settings.perf.idempotency_calls)]
    for r in responses:
        v.assert_header(r, "ETag")
    v.assert_identical([r.headers["ETag"] for r in responses], "ETag")


def test_nosniff_header_present(order_response):
    """ORD-039: X-Content-Type-Options: nosniff is present."""
    v.assert_header(order_response, "X-Content-Type-Options", "nosniff")
