"""Service object for the Orders API. No assertions here; tests decide what is correct."""
from __future__ import annotations

from typing import Any

from core.api_response import ApiResponse
from core.base_service import BaseService
from models.orders.order import OrderEnvelope


class OrderService(BaseService):
    api_name = "orders"
    models = {"get_order": OrderEnvelope}

    def get_order(self, order_ref: str | None = None) -> ApiResponse[OrderEnvelope]:
        """Fetch an order. ``order_ref`` defaults to the registry's sample order."""
        path_params = {"order_ref": order_ref} if order_ref else None
        return self.call("get_order", path_params=path_params)

    def send_order_request(self, method: str, payload: dict[str, Any] | None = None) -> ApiResponse:
        """Send an arbitrary method to the order resource (the API is read-only)."""
        return self.call("get_order", method=method, json=payload)

    def order_url(self) -> str:
        """Resolved order URL, for HTTP mocking in negative tests."""
        return self.endpoint_url("get_order")
