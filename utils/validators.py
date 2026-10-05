"""Reusable, API-agnostic assertions.

Every assertion message states what was EXPECTED and what was ACTUALLY received.
Field-level helpers take a ``field`` label so failures name the JSON path involved.
"""
from __future__ import annotations

import json
import re
import warnings
from collections import Counter
from collections.abc import Collection, Iterable, Sequence
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker
from pydantic import BaseModel, ValidationError

from core.api_response import ApiResponse

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}$")
_JSON_TYPES: dict[str, tuple[type, ...]] = {
    "object": (dict,),
    "array": (list,),
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "null": (type(None),),
}


class SoftAssertionWarning(UserWarning):
    """Raised by ``soft_check`` for observations that are suspicious but not provably wrong."""


def _where(response: ApiResponse) -> str:
    return f"{response.method} {response.url}"


# --- HTTP-level ----------------------------------------------------------------------------
def assert_status(response: ApiResponse, expected: int) -> None:
    assert response.status_code == expected, (
        f"{_where(response)}: expected status {expected}, got {response.status_code}. "
        f"Body (first 300 chars): {response.text[:300]!r}"
    )


def assert_status_in(response: ApiResponse, allowed: Collection[int] | range, label: str = "") -> None:
    assert response.status_code in allowed, (
        f"{_where(response)}: expected status in {label or allowed}, got {response.status_code}"
    )


def assert_client_error(response: ApiResponse) -> None:
    assert_status_in(response, range(400, 500), label="4xx client error")


def assert_content_type(response: ApiResponse, expected: str) -> None:
    actual = response.content_type
    assert actual == expected.lower(), (
        f"{_where(response)}: expected Content-Type '{expected}', "
        f"got '{response.headers.get('Content-Type')}'"
    )


def assert_header(response: ApiResponse, name: str, expected: str | None = None) -> None:
    actual = response.headers.get(name)
    assert actual is not None, f"{_where(response)}: expected header '{name}' to be present; it was missing"
    if expected is not None:
        assert actual.lower() == expected.lower(), (
            f"{_where(response)}: expected header '{name}: {expected}', got '{name}: {actual}'"
        )


def assert_non_empty_body(response: ApiResponse) -> None:
    assert response.size_bytes > 0, f"{_where(response)}: expected a non-empty body, got 0 bytes"


def assert_json_body(response: ApiResponse, expected_type: type = dict) -> Any:
    """Assert the body parses as JSON of the given top-level type; return the parsed body."""
    try:
        body = response.json()
    except ValueError as exc:
        raise AssertionError(f"Expected a JSON body, got invalid JSON: {exc}") from exc
    assert isinstance(body, expected_type), (
        f"{_where(response)}: expected top-level JSON {expected_type.__name__}, got {type(body).__name__}"
    )
    if isinstance(body, (dict, list)):
        assert body, f"{_where(response)}: expected a non-empty JSON {expected_type.__name__}, got {body!r}"
    return body


def assert_response_time(response: ApiResponse, max_ms: float) -> None:
    assert response.elapsed_ms < max_ms, (
        f"{_where(response)}: expected response time < {max_ms} ms, got {response.elapsed_ms:.0f} ms"
    )


def assert_payload_size(response: ApiResponse, max_bytes: int, min_bytes: int = 1) -> None:
    size = response.size_bytes
    assert min_bytes <= size <= max_bytes, (
        f"{_where(response)}: expected payload size between {min_bytes} and {max_bytes} bytes, got {size}"
    )
    declared = response.headers.get("Content-Length")
    encoded = response.headers.get("Content-Encoding")
    if declared is not None and not encoded:
        assert int(declared) == size, (
            f"{_where(response)}: expected body size to equal Content-Length {declared}, got {size} bytes"
        )


def assert_identical(values: Sequence[Any], label: str) -> None:
    """All values equal (e.g. bodies or ETags of repeated calls)."""
    assert values, f"expected at least one {label} to compare, got none"
    distinct = list(dict.fromkeys(json.dumps(v, sort_keys=True, default=str) for v in values))
    assert len(distinct) == 1, (
        f"expected all {len(values)} {label} values to be identical, got {len(distinct)} distinct: "
        f"{[d[:120] for d in distinct]}"
    )


# --- Contract ------------------------------------------------------------------------------
@lru_cache(maxsize=None)
def load_schema(path: Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _validator(schema: dict[str, Any]) -> Draft202012Validator:
    return Draft202012Validator(schema, format_checker=FormatChecker())


def assert_valid_schema_document(schema: dict[str, Any], source: str = "schema") -> None:
    try:
        Draft202012Validator.check_schema(schema)
    except Exception as exc:  # jsonschema.SchemaError
        raise AssertionError(f"expected {source} to be a valid Draft 2020-12 schema, got: {exc}") from exc


def schema_errors(instance: Any, schema: dict[str, Any]) -> list[str]:
    errors = sorted(_validator(schema).iter_errors(instance), key=lambda e: list(e.absolute_path))
    return [f"{e.json_path}: {e.message}" for e in errors]


def assert_schema(instance: Any, schema: dict[str, Any]) -> None:
    errors = schema_errors(instance, schema)
    assert not errors, f"expected 0 schema violations, got {len(errors)}:\n  " + "\n  ".join(errors)


def assert_schema_rejects(instance: Any, schema: dict[str, Any], case: str = "") -> list[str]:
    errors = schema_errors(instance, schema)
    assert errors, f"expected schema validation to FAIL for {case or 'mutated payload'}, but it passed"
    return errors


def assert_model_parses(model_cls: type[BaseModel], data: Any) -> BaseModel:
    try:
        return model_cls.model_validate(data)
    except ValidationError as exc:
        raise AssertionError(f"expected payload to parse as {model_cls.__name__}, got:\n{exc}") from exc


def assert_model_rejects(model_cls: type[BaseModel], data: Any, case: str = "") -> ValidationError:
    try:
        model_cls.model_validate(data)
    except ValidationError as exc:
        return exc
    raise AssertionError(f"expected {model_cls.__name__} to REJECT {case or 'mutated payload'}, but it parsed")


def assert_keys(actual: dict[str, Any], expected: Iterable[str], field: str, *, exact: bool = False) -> None:
    """Expected keys are present; with exact=True, no other keys are present either."""
    assert isinstance(actual, dict), f"{field}: expected an object, got {type(actual).__name__}"
    expected, actual_keys = set(expected), set(actual)
    missing = sorted(expected - actual_keys)
    assert not missing, f"{field}: expected keys {sorted(expected)}, missing {missing}"
    if exact:
        unexpected = sorted(actual_keys - expected)
        assert not unexpected, f"{field}: expected only keys {sorted(expected)}, got unexpected {unexpected}"


def assert_json_type(value: Any, json_type: str, field: str) -> None:
    py_types = _JSON_TYPES[json_type]
    ok = isinstance(value, py_types) and not (json_type in ("integer", "number") and isinstance(value, bool))
    assert ok, f"{field}: expected JSON type '{json_type}', got {type(value).__name__} ({value!r})"


# --- Field values --------------------------------------------------------------------------
def assert_matches(value: Any, pattern: str, field: str) -> None:
    assert isinstance(value, str) and re.fullmatch(pattern, value), (
        f"{field}: expected a string matching {pattern!r}, got {value!r}"
    )


def assert_valid_email(value: Any, field: str) -> None:
    assert isinstance(value, str) and EMAIL_PATTERN.fullmatch(value), (
        f"{field}: expected a valid email address, got {value!r}"
    )


def assert_non_empty_str(value: Any, field: str) -> None:
    assert isinstance(value, str) and value.strip(), f"{field}: expected a non-blank string, got {value!r}"


def assert_positive_int(value: Any, field: str) -> None:
    assert isinstance(value, int) and not isinstance(value, bool) and value > 0, (
        f"{field}: expected a positive integer, got {value!r} ({type(value).__name__})"
    )


def assert_in_range(value: Any, low: float, high: float, field: str) -> None:
    assert isinstance(value, (int, float)) and low <= value <= high, (
        f"{field}: expected a value in [{low}, {high}], got {value!r}"
    )


def assert_one_of(value: Any, allowed: Collection[Any], field: str) -> None:
    assert value in allowed, f"{field}: expected one of {sorted(allowed)}, got {value!r}"


def assert_non_empty_collection(value: Any, field: str) -> None:
    assert isinstance(value, (list, tuple, dict, set)) and len(value) > 0, (
        f"{field}: expected a non-empty collection, got {value!r}"
    )


def assert_unique(values: Iterable[Any], field: str) -> None:
    dupes = sorted(v for v, n in Counter(values).items() if n > 1)
    assert not dupes, f"{field}: expected unique values, got duplicates {dupes}"


def assert_gte(actual: float, minimum: float, field: str, detail: str = "") -> None:
    assert actual >= minimum, f"{field}: expected >= {minimum}{f' ({detail})' if detail else ''}, got {actual}"


def assert_equal(actual: Any, expected: Any, field: str) -> None:
    assert actual == expected, f"{field}: expected {expected!r}, got {actual!r}"


def soft_check(condition: bool, message: str) -> bool:
    """Record a non-fatal observation (shows in the pytest warnings summary); never fails."""
    if not condition:
        warnings.warn(message, SoftAssertionWarning, stacklevel=2)
    return condition
