"""Generic JSON mutation helpers for negative tests.

Paths are dotted with list indexes: ``order.vehicle.options[0].price``.
Every mutator returns a deep copy; the input is never modified.

``schema_paths`` walks a JSON Schema so negative cases can be generated for every
field of any API without hand-listing them.
"""
from __future__ import annotations

import copy
import re
from typing import Any, Iterator

_TOKEN = re.compile(r"([^.\[\]]+)|\[(\d+)\]")
_MISSING = object()


def parse_path(path: str) -> list[str | int]:
    tokens: list[str | int] = []
    for key, index in _TOKEN.findall(path):
        tokens.append(int(index) if index else key)
    if not tokens:
        raise ValueError(f"Empty or invalid JSON path: {path!r}")
    return tokens


def get_value(data: Any, path: str) -> Any:
    node = data
    for token in parse_path(path):
        try:
            node = node[token]
        except (KeyError, IndexError, TypeError):
            raise KeyError(f"Path {path!r} not found (failed at {token!r})") from None
    return node


def _parent(data: Any, path: str) -> tuple[Any, str | int]:
    tokens = parse_path(path)
    parent = data
    for token in tokens[:-1]:
        try:
            parent = parent[token]
        except (KeyError, IndexError, TypeError):
            raise KeyError(f"Path {path!r} not found (failed at {token!r})") from None
    return parent, tokens[-1]


def set_field(data: Any, path: str, value: Any) -> Any:
    result = copy.deepcopy(data)
    parent, last = _parent(result, path)
    if isinstance(parent, dict) or (isinstance(parent, list) and isinstance(last, int) and last < len(parent)):
        parent[last] = value
    else:
        raise KeyError(f"Cannot set {path!r}: parent is {type(parent).__name__}")
    return result


def remove_field(data: Any, path: str) -> Any:
    result = copy.deepcopy(data)
    parent, last = _parent(result, path)
    try:
        del parent[last]
    except (KeyError, IndexError, TypeError):
        raise KeyError(f"Path {path!r} not found") from None
    return result


def nullify(data: Any, path: str) -> Any:
    return set_field(data, path, None)


def different_type_value(value: Any) -> Any:
    """A value of a different JSON type than ``value`` (deterministic)."""
    if isinstance(value, bool):
        return "true"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return 12345
    if isinstance(value, list):
        return {"unexpected": "object"}
    if isinstance(value, dict):
        return ["unexpected", "array"]
    return "not-null"


def change_type(data: Any, path: str) -> Any:
    return set_field(data, path, different_type_value(get_value(data, path)))


def add_field(data: Any, path: str | None, key: str = "unexpected_field", value: Any = "x") -> Any:
    """Add ``key`` to the object at ``path`` (``None`` = root object)."""
    result = copy.deepcopy(data)
    target = result if path is None else get_value(result, path)
    if not isinstance(target, dict):
        raise TypeError(f"Cannot add a key at {path!r}: target is {type(target).__name__}")
    target[key] = value
    return result


def schema_paths(schema: dict[str, Any], prefix: str = "") -> Iterator[tuple[str, dict[str, Any], bool]]:
    """Yield (path, sub_schema, required) for every property reachable in ``schema``.

    Arrays are entered through their first element (``[0]``).
    """
    if schema.get("type") == "object" or "properties" in schema:
        required = set(schema.get("required", []))
        for key, sub in schema.get("properties", {}).items():
            path = f"{prefix}.{key}" if prefix else key
            yield path, sub, key in required
            yield from schema_paths(sub, path)
    elif schema.get("type") == "array" and isinstance(schema.get("items"), dict):
        yield from schema_paths(schema["items"], f"{prefix}[0]")


def required_paths(schema: dict[str, Any]) -> list[str]:
    """Paths whose own key and every ancestor key are required."""
    out, optional_prefixes = [], []
    for path, _, required in schema_paths(schema):
        if any(path.startswith((p + ".", p + "[")) for p in optional_prefixes):
            continue
        if required:
            out.append(path)
        else:
            optional_prefixes.append(path)
    return out


def object_paths(schema: dict[str, Any]) -> list[str | None]:
    """``None`` (root) plus the path of every nested object, for unexpected-key tests."""
    paths: list[str | None] = [None] if schema.get("type") == "object" else []
    paths += [p for p, sub, _ in schema_paths(schema) if sub.get("type") == "object"]
    return paths
