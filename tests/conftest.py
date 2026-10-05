"""Global fixtures shared by every API: settings, api_client, registry, service factory."""
from __future__ import annotations

import pytest

from config.settings import Settings, get_settings
from core.api_client import ApiClient
from core.base_service import BaseService, GenericService
from core.registry import Registry, get_registry


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--env",
        action="store",
        default=None,
        help="Environment block from config/environments.yaml (dev|qa|prod). Overrides ENV.",
    )


def pytest_configure(config: pytest.Config) -> None:
    try:
        get_settings(config.getoption("--env"))
    except ValueError as exc:
        raise pytest.UsageError(str(exc)) from None
    # Every registered API gets a marker automatically: `pytest -m users` works for a
    # newly scaffolded API without editing pytest.ini.
    for api_name in get_registry().api_names():
        config.addinivalue_line("markers", f"{api_name}: tests for the {api_name} API (from api_registry.yaml)")


def pytest_report_header(config: pytest.Config) -> list[str]:
    settings = get_settings(config.getoption("--env"))
    return [f"api-env: {settings.env}", f"registered APIs: {', '.join(get_registry().api_names())}"]


@pytest.fixture(scope="session")
def settings(pytestconfig: pytest.Config) -> Settings:
    return get_settings(pytestconfig.getoption("--env"))


@pytest.fixture(scope="session")
def registry() -> Registry:
    return get_registry()


@pytest.fixture(scope="session")
def api_client(settings: Settings):
    # Session scope = one pooled HTTP session per process; each xdist worker gets its own.
    client = ApiClient(
        timeout_seconds=settings.timeout_seconds,
        retries=settings.retries,
        backoff_factor=settings.backoff_factor,
        verify_ssl=settings.verify_ssl,
    )
    yield client
    client.close()


@pytest.fixture(scope="session")
def service_factory(api_client: ApiClient, settings: Settings, registry: Registry):
    """Build any service: ``service_factory(OrderService)`` or ``service_factory("orders")``."""

    def build(service: type[BaseService] | str) -> BaseService:
        if isinstance(service, str):
            return GenericService(service, api_client, settings, registry)
        return service(api_client, settings, registry)

    return build
