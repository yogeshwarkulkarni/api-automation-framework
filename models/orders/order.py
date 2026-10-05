"""Pydantic models for the Orders API. Strict types, unknown keys rejected.

Business rules (formats, ranges) are asserted by validators in the tests; the models
encode the structural contract only.
"""
from __future__ import annotations

from core.base_model import StrictModel


class Customer(StrictModel):
    name: str
    email: str


class Specs(StrictModel):
    range_miles: int
    horsepower: int


class Option(StrictModel):
    name: str
    price: int


class Vehicle(StrictModel):
    model: str
    variant: str
    year: int
    specs: Specs
    options: list[Option]


class Order(StrictModel):
    id: str
    customer: Customer
    vehicle: Vehicle
    total: int


class OrderEnvelope(StrictModel):
    order: Order
