#!/usr/bin/env python
"""Scaffold a new API into the framework. Creates only new files plus appended config entries.

    python scripts/new_api.py --name users --method GET \
        --base-url https://jsonplaceholder.typicode.com --path /users/1

Generates:
    services/<name>/<singular>_service.py    service object with a business-named method
    models/<name>/<model>.py                 strict pydantic models inferred from the sample
    schemas/<name>/<model>_schema.json       JSON Schema 2020-12 inferred from the sample
    testdata/<name>/expected_values.json     testdata stub (top-level keys, sample path)
    tests/<name>/conftest.py + test_<name>_starter.py
Appends:
    config/api_registry.yaml                 registry entry (auto-enables tests/common)
    config/environments.yaml                 base URL for every environment
    docs/test_cases.md                       starter test-case rows
"""
from __future__ import annotations

import argparse
import json
import keyword
import re
import sys
from pathlib import Path
from typing import Any

import requests
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.settings import ENVIRONMENTS_FILE  # noqa: E402
from core.registry import REGISTRY_FILE, load_registry  # noqa: E402

PY_TYPES = {"string": "str", "integer": "int", "number": "float", "boolean": "bool", "null": "None"}


# --- naming helpers ------------------------------------------------------------------------
def pascal(text: str) -> str:
    return "".join(part.capitalize() for part in re.split(r"[^0-9a-zA-Z]+|(?<=[a-z])(?=[A-Z])", text) if part) or "Item"


def snake(text: str) -> str:
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", text)
    text = re.sub(r"[^0-9a-zA-Z]+", "_", text).strip("_").lower() or "field"
    return f"f_{text}" if text[0].isdigit() else text


def singular(name: str) -> str:
    if name.endswith("ies"):
        return name[:-3] + "y"
    if name.endswith("s") and not name.endswith("ss"):
        return name[:-1]
    return name


def default_prefix(name: str) -> str:
    letters = name[0] + "".join(c for c in name[1:] if c.isalpha() and c.lower() not in "aeiou")
    return letters[:3].upper()


# --- schema inference ----------------------------------------------------------------------
def json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    return "object"


def merge_schemas(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    if a == b:
        return a
    if a.get("type") == b.get("type") == "object":
        props = dict(a["properties"])
        for key, sub in b["properties"].items():
            props[key] = merge_schemas(props[key], sub) if key in props else sub
        return {**a, "properties": props, "required": [k for k in a["required"] if k in b["required"]]}
    if a.get("type") == b.get("type") == "array":
        return {**a, "items": merge_schemas(a.get("items", {}), b.get("items", {}))}
    types = sorted(set(_as_list(a.get("type"))) | set(_as_list(b.get("type"))))
    if set(types) == {"integer", "number"}:
        return {"type": "number"}
    return {"type": types}


def _as_list(t: Any) -> list[str]:
    return t if isinstance(t, list) else [t] if t else []


def infer_schema(value: Any) -> dict[str, Any]:
    t = json_type(value)
    if t == "object":
        return {
            "type": "object",
            "additionalProperties": False,
            "required": list(value),
            "properties": {k: infer_schema(v) for k, v in value.items()},
        }
    if t == "array":
        schema: dict[str, Any] = {"type": "array"}
        if value:
            items = infer_schema(value[0])
            for item in value[1:]:
                items = merge_schemas(items, infer_schema(item))
            schema["items"] = items
        return schema
    return {"type": t}


# --- pydantic model generation -------------------------------------------------------------
class ModelWriter:
    def __init__(self) -> None:
        self.classes: list[str] = []
        self.used_names: set[str] = set()
        self.needs_field = False

    def _unique(self, name: str) -> str:
        candidate, i = name, 2
        while candidate in self.used_names:
            candidate, i = f"{name}{i}", i + 1
        self.used_names.add(candidate)
        return candidate

    def annotation(self, schema: dict[str, Any], hint: str) -> str:
        types = _as_list(schema.get("type"))
        nullable = "null" in types
        types = [t for t in types if t != "null"]
        if not types:
            ann = "None"
        elif len(types) > 1:
            ann = " | ".join(PY_TYPES.get(t, "Any") for t in types)
        elif types[0] == "object":
            ann = self.write_class(schema, pascal(hint))
        elif types[0] == "array":
            ann = f"list[{self.annotation(schema['items'], singular(hint)) if 'items' in schema else 'Any'}]"
        else:
            ann = PY_TYPES[types[0]]
        return f"{ann} | None" if nullable and ann != "None" else ann

    def write_class(self, schema: dict[str, Any], name: str) -> str:
        name = self._unique(name)
        lines = [f"class {name}(StrictModel):"]
        required = set(schema.get("required", []))
        for key, sub in schema.get("properties", {}).items():
            ann = self.annotation(sub, key)
            attr = snake(key) if not key.isidentifier() else key
            if keyword.iskeyword(attr) or attr.startswith(("model_", "_")):
                attr = f"{attr.lstrip('_')}_"
            default = "" if key in required else " = None"
            if key not in required and "None" not in ann:
                ann = f"{ann} | None"
            if attr != key:
                self.needs_field = True
                default = f" = Field({'None, ' if key not in required else ''}alias={key!r})"
            lines.append(f"    {attr}: {ann}{default}")
        if len(lines) == 1:
            lines.append("    pass")
        self.classes.append("\n".join(lines))
        return name

    def render(self, api: str) -> str:
        imports = "from typing import Any\n\n"
        if self.needs_field:
            imports += "from pydantic import Field\n\n"
        return (
            f'"""Pydantic models for the {api} API (generated by scripts/new_api.py from a live sample).\n\n'
            'Review and tighten types; business rules belong in validators/tests.\n"""\n'
            f"from __future__ import annotations\n\n{imports}from core.base_model import StrictModel\n\n\n"
            + "\n\n\n".join(self.classes)
            + "\n"
        )


# --- file rendering ------------------------------------------------------------------------
def render_service(api: str, cls: str, endpoint: str, model_module: str, root_model: str, method: str, path: str) -> str:
    return f'''"""Service object for the {api} API (generated by scripts/new_api.py). No assertions here."""
from __future__ import annotations

from core.api_response import ApiResponse
from core.base_service import BaseService
from models.{api}.{model_module} import {root_model}


class {cls}(BaseService):
    api_name = "{api}"
    models = {{"{endpoint}": {root_model}}}

    def {endpoint}(self, **path_params) -> ApiResponse[{root_model}]:
        """{method} {path} — path params default to the registry values."""
        return self.call("{endpoint}", path_params=path_params or None)
'''


def render_conftest(api: str, cls: str, endpoint: str, model_module: str) -> str:
    return f'''"""{api} fixtures (generated by scripts/new_api.py)."""
from __future__ import annotations

import pytest

from services.{api}.{model_module}_service import {cls}
from utils import validators as v
from utils.testdata import load_testdata


@pytest.fixture(scope="session")
def {api}_expected() -> dict:
    return load_testdata("{api}")


@pytest.fixture(scope="session")
def {api}_service(service_factory) -> {cls}:
    return service_factory({cls})


@pytest.fixture(scope="session")
def {api}_response({api}_service: {cls}):
    return {api}_service.{endpoint}()


@pytest.fixture(scope="session")
def {api}_schema({api}_service: {cls}) -> dict:
    return v.load_schema({api}_service.endpoint("{endpoint}").schema_path)
'''


def render_starter_test(api: str, prefix: str, endpoint: str, root_model: str, model_module: str, top_type: str) -> str:
    return f'''"""{api}: starter tests (generated by scripts/new_api.py). Extend with functional/negative cases."""
from __future__ import annotations

import pytest

from models.{api}.{model_module} import {root_model}
from utils import validators as v

pytestmark = [pytest.mark.{api}]


@pytest.mark.smoke
def test_{endpoint}_returns_expected_status({api}_response, {api}_service):
    """{prefix}-001: {endpoint} returns the registered expected status."""
    v.assert_status({api}_response, {api}_service.endpoint("{endpoint}").expected_status)


@pytest.mark.contract
def test_{endpoint}_body_parses_into_model({api}_response):
    """{prefix}-002: body parses into the strict pydantic {root_model}."""
    v.assert_model_parses({root_model}, {api}_response.json())


@pytest.mark.contract
def test_{endpoint}_body_matches_schema({api}_response, {api}_schema):
    """{prefix}-003: body validates against the JSON schema."""
    v.assert_schema({api}_response.json(), {api}_schema)


@pytest.mark.contract
def test_{endpoint}_top_level_shape({api}_response, {api}_expected):
    """{prefix}-004: top-level keys match testdata (no missing or unexpected keys)."""
    body = v.assert_json_body({api}_response, {top_type})
    if isinstance(body, dict):
        v.assert_keys(body, {api}_expected["top_level_keys"], "$", exact=True)
'''


def registry_block(args: argparse.Namespace, endpoint: str, schema_rel: str, content_type: str) -> str:
    entry = {
        "name": args.name,
        "description": f"Scaffolded from {args.method} {args.base_url}{args.path}",
        "base_url_key": args.name,
        "auth": {"type": args.auth},
        "endpoints": [
            {
                "name": endpoint,
                "method": args.method,
                "path": args.path,
                "schema": schema_rel,
                "expected_status": args.expected_status,
                "expected_content_type": content_type,
            }
        ],
    }
    dumped = yaml.safe_dump([entry], sort_keys=False, default_flow_style=False)
    return "\n".join(f"  {line}" if line else line for line in dumped.splitlines()) + "\n"


def append(path: Path, text: str) -> None:
    current = path.read_text(encoding="utf-8")
    sep = "" if current.endswith("\n") else "\n"
    path.write_text(current + sep + text, encoding="utf-8")


def write_new(path: Path, content: str, force: bool) -> None:
    if path.exists() and not force:
        raise SystemExit(f"Refusing to overwrite {path.relative_to(ROOT)} (use --force)")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    print(f"  created  {path.relative_to(ROOT)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--name", required=True, help="API name (lowercase identifier), e.g. payments")
    parser.add_argument("--method", default="GET", type=str.upper)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--path", required=True, help="Endpoint path, e.g. /payments/1")
    parser.add_argument("--endpoint-name", help="Business name; default <method>_<singular name>, e.g. get_user")
    parser.add_argument("--prefix", help="Test-case ID prefix; default derived from name (users -> USR)")
    parser.add_argument("--auth", default="none", choices=["none", "bearer", "api_key", "basic"])
    parser.add_argument("--expected-status", type=int, default=200)
    parser.add_argument("--force", action="store_true", help="Overwrite generated files if they exist")
    args = parser.parse_args(argv)

    api = args.name
    if not re.fullmatch(r"[a-z][a-z0-9_]*", api):
        parser.error("--name must be a lowercase identifier")
    if api in load_registry().api_names():
        parser.error(f"API '{api}' is already registered in {REGISTRY_FILE.name}")
    base_url = args.base_url.rstrip("/")
    path = "/" + args.path.lstrip("/")
    args.base_url, args.path = base_url, path

    endpoint = args.endpoint_name or f"{args.method.lower()}_{singular(api)}"
    prefix = args.prefix or default_prefix(api)
    model_module = singular(api)
    service_cls = f"{pascal(singular(api))}Service"

    print(f"Fetching sample: {args.method} {base_url}{path}")
    response = requests.request(args.method, f"{base_url}{path}", timeout=15, headers={"Accept": "application/json"})
    if response.status_code != args.expected_status:
        raise SystemExit(f"Expected status {args.expected_status}, got {response.status_code}")
    try:
        sample = response.json()
    except ValueError:
        raise SystemExit("Sample response is not JSON; cannot infer schema/model") from None
    content_type = response.headers.get("Content-Type", "application/json").split(";")[0].strip().lower()

    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": f"{api} {endpoint} response (inferred from sample)",
        **infer_schema(sample),
    }
    writer = ModelWriter()
    root_model = pascal(singular(api)) if isinstance(sample, dict) else f"{pascal(singular(api))}List"
    if isinstance(sample, dict):
        writer.write_class(schema, root_model)
        model_src = writer.render(api)
    else:
        # Top-level array (or scalar): wrap the inferred annotation in a RootModel.
        writer.classes.append(f"class {root_model}(RootModel[{writer.annotation(schema, singular(api))}]):\n    pass")
        model_src = writer.render(api).replace(
            "from core.base_model", "from pydantic import RootModel\n\nfrom core.base_model"
        )

    schema_rel = f"{api}/{model_module}_schema.json"
    top_type = "dict" if isinstance(sample, dict) else "list"
    testdata = {
        "_note": "Stub generated by scripts/new_api.py. Add expected values here, never in tests.",
        "path": path,
        "top_level_keys": list(sample) if isinstance(sample, dict) else [],
    }

    print("Generating files:")
    for pkg in (ROOT / "services" / api, ROOT / "models" / api, ROOT / "tests" / api):
        write_new(pkg / "__init__.py", "", args.force)
    write_new(ROOT / "services" / api / f"{model_module}_service.py",
              render_service(api, service_cls, endpoint, model_module, root_model, args.method, path), args.force)
    write_new(ROOT / "models" / api / f"{model_module}.py", model_src, args.force)
    write_new(ROOT / "schemas" / schema_rel, json.dumps(schema, indent=2) + "\n", args.force)
    write_new(ROOT / "testdata" / api / "expected_values.json", json.dumps(testdata, indent=2) + "\n", args.force)
    write_new(ROOT / "tests" / api / "conftest.py", render_conftest(api, service_cls, endpoint, model_module), args.force)
    write_new(ROOT / "tests" / api / f"test_{api}_starter.py",
              render_starter_test(api, prefix, endpoint, root_model, model_module, top_type), args.force)

    print("Appending config:")
    append(REGISTRY_FILE, registry_block(args, endpoint, schema_rel, content_type))
    print(f"  appended {REGISTRY_FILE.relative_to(ROOT)}")
    envs = yaml.safe_load(ENVIRONMENTS_FILE.read_text(encoding="utf-8"))["environments"]
    append(ENVIRONMENTS_FILE, f"  {api}:\n" + "".join(f"    {env}: {base_url}\n" for env in envs))
    print(f"  appended {ENVIRONMENTS_FILE.relative_to(ROOT)}")
    docs = ROOT / "docs" / "test_cases.md"
    if docs.exists():
        append(docs, (
            f"\n## {prefix} — {api} API (`{args.method} {path}`) — scaffolded starter set\n\n"
            "| ID | API | Category | Title | Preconditions | Steps | Expected | Priority | Marker |\n"
            "|----|-----|----------|-------|---------------|-------|----------|----------|--------|\n"
            f"| {prefix}-001 | {api} | Smoke | {endpoint} returns {args.expected_status} | API reachable | Call service | Status {args.expected_status} | P1 | smoke |\n"
            f"| {prefix}-002 | {api} | Contract | Body parses into strict {root_model} | — | Parse | No ValidationError | P1 | contract |\n"
            f"| {prefix}-003 | {api} | Contract | Body matches inferred JSON schema | — | Validate | 0 errors | P1 | contract |\n"
            f"| {prefix}-004 | {api} | Contract | Top-level keys match testdata | — | Compare keys | Exact match | P2 | contract |\n"
            f"\n(Plus REG-001..006 automatically via `tests/common/test_registry_contract.py`.)\n"
        ))
        print(f"  appended {docs.relative_to(ROOT)}")

    # Sanity: the edited config must still load.
    load_registry()
    print(f"\nDone. Run: pytest -m {api}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
