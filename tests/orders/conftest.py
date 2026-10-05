"""Orders fixtures. Tests get data only through OrderService."""
from __future__ import annotations

import copy

import pytest

from core.api_response import ApiResponse
from services.orders.order_service import OrderService
from utils import validators as v
from utils.testdata import load_testdata


@pytest.fixture(scope="session")
def expected() -> dict:
    return load_testdata("orders")


@pytest.fixture(scope="session")
def order_service(service_factory) -> OrderService:
    return service_factory(OrderService)


@pytest.fixture(scope="session")
def order_response(order_service: OrderService) -> ApiResponse:
    """One happy-path call per worker, shared by read-only tests."""
    return order_service.get_order()


@pytest.fixture(scope="session")
def order_schema(order_service: OrderService) -> dict:
    return v.load_schema(order_service.endpoint("get_order").schema_path)


@pytest.fixture
def order_payload(order_response: ApiResponse) -> dict:
    """A private deep copy of the live body, safe to mutate."""
    return copy.deepcopy(order_response.json())


@pytest.fixture
def order(order_response: ApiResponse):
    """The parsed OrderEnvelope.order model."""
    return order_response.model.order
