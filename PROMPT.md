# Prompt: Scalable API Test Automation Framework (from scratch)

Paste this into Claude Code from an empty folder.

```text
ROLE
You are a senior SDET. Build a production-quality, SCALABLE API test automation
framework from scratch in this empty directory, then design and implement the
test suite for the first API. More APIs will be added later, so the main design
goal is this: adding a new API must need only new files, never edits to core
framework code.
Work autonomously, but follow the phases in order, and don't skip any verification step.

FIRST TARGET API ("orders")
GET https://raw.githubusercontent.com/yogeshwarkulkarni/mock-api-json/refs/heads/main/sample.json
- Read-only static JSON, no auth. It returns one "order" object:
  order.id, order.customer{name,email}, order.vehicle{model,variant,year,
  specs{range_miles,horsepower}, options[{name,price}]}, order.total
- Fetch the real response first and base everything on it. Do not invent fields.

TECH STACK (don't substitute)
- Python 3.11+, pytest, requests, pydantic v2, jsonschema, pytest-html,
  pytest-xdist (parallel runs), responses (HTTP mocking), python-dotenv, PyYAML
- requirements.txt pinned; use a .venv; no global installs

DESIGN PATTERN: Service Object Model (the API version of Page Object Model)
- One service class per API/resource. It holds the endpoint paths and exposes
  business-named methods (e.g. OrderService.get_order()).
- Services return a typed response wrapper (raw response + parsed pydantic
  model + elapsed time). Services contain NO assertions.
- Tests and fixtures call ONLY service methods. They never call api_client
  directly and never contain URLs.
- Assertions live in reusable validators and in tests.

FRAMEWORK ARCHITECTURE (domain-based: one folder per API under each layer)
project/
  config/
    settings.py          -> loads ENV (dev/qa/prod) from .env; exposes typed settings
    environments.yaml    -> per-env base URLs, timeouts, perf thresholds
    api_registry.yaml    -> one entry per API: name, base_url key, endpoints
                            (method, path, schema file, expected status), auth type
  core/
    api_client.py        -> generic HTTP client: one session, all HTTP methods,
                            retries, timeout, request/response logging
    auth.py              -> pluggable auth strategies: NoAuth, BearerToken,
                            ApiKey, Basic (selected via the registry)
    base_service.py      -> BaseService: wraps api_client, builds URLs from
                            the registry, returns the ApiResponse wrapper
    api_response.py      -> ApiResponse: status, headers, json, elapsed, model
    registry.py          -> reads api_registry.yaml; exposes the list of all endpoints
  services/orders/order_service.py
  models/orders/order.py              -> pydantic models (strict types)
  schemas/orders/order_schema.json    -> JSON Schema 2020-12, additionalProperties=false
  testdata/orders/expected_values.json
  utils/
    validators.py        -> generic: assert_status, assert_schema,
                            assert_response_time, assert_content_type, etc.
    payload_mutator.py   -> generic helpers that remove a field, change its type,
                            or nullify it at a JSON path (used for negative tests)
    logger.py
  tests/
    conftest.py          -> global fixtures (settings, api_client, auth)
    common/
      test_registry_contract.py -> AUTO-PARAMETRIZED over every endpoint in
                            api_registry.yaml: smoke (status, content-type,
                            non-empty body) + schema validation + response time.
                            A newly registered API gets these tests for free.
    orders/
      conftest.py        -> orders fixtures (order_service, order_response)
      test_functional.py
      test_data_integrity.py
      test_negative.py
      test_non_functional.py
  scripts/
    new_api.py           -> scaffolding CLI, e.g.:
                            python scripts/new_api.py --name payments --method GET
                              --base-url https://... --path /payments/1
                            It fetches a sample response and generates the service,
                            pydantic model, JSON schema (inferred from the sample),
                            testdata stub, tests/<name>/ folder with a starter
                            test, and the registry entry.
  pytest.ini             -> markers per layer (smoke, contract, functional,
                            negative, perf) AND per API (orders, ...);
                            html report output; xdist-ready
  .github/workflows/api-tests.yml -> CI: install, run in parallel, upload the report
  README.md

RULES
- No raw URLs, hardcoded expected values, or sleeps in tests.
- No duplicated assertion logic. If two APIs need the same check, it goes into
  utils/validators.py.
- Tests must be independent and parallel-safe (pytest -n auto must pass).
- Code that is specific to one API must not appear in core/, utils/, or
  tests/common/.

PHASE 1 – ANALYSE (output before writing code)
Fetch the endpoint. Report: status, headers, the full field tree with types,
and any business rules you can infer. Then list the ambiguities. One example:
total (113034) ≠ sum of option prices (16500), and no base price is exposed.
Say how you'll treat each ambiguity, e.g. use a soft check or an xfail with a
reason. Don't hide it.

PHASE 2 – TEST DESIGN (output a table before implementing)
Columns: ID | API | Category | Title | Preconditions | Steps | Expected | Priority | Marker
Use IDs prefixed by API, e.g. ORD-001.
Cover at least:
- Smoke: 200 OK, JSON content-type, non-empty body
- Contract: JSON schema validation; pydantic parse; required keys present;
  no unexpected keys; correct types
- Functional/data: id format ^TSLA-ORD-\d{4}-\d+$; valid email; name
  non-empty; year in a sensible range (2012..current+1); model in allowed list;
  range_miles and horsepower are positive ints; options non-empty; each option
  has a non-empty name and price > 0; unique option names; total > 0 and
  total >= sum(option prices)
- Negative: invalid path -> 404; wrong method (POST) handled; malformed JSON
  simulated with `responses`; missing field / wrong type / null cases created
  with payload_mutator, asserting that schema validation FAILS (parametrized)
- Non-functional: response time < threshold from config; payload size sanity;
  repeated calls return an identical body (idempotency)
Use @pytest.mark.parametrize wherever cases differ only by data.

PHASE 3 – IMPLEMENT
Build the core framework first, then the orders API on top of it. Each test
gets a docstring that names its test-case ID. Assertion messages must say what
was expected and what was actually received.

PHASE 4 – PROVE SCALABILITY (mandatory)
Use scripts/new_api.py to add a SECOND API as a demo, e.g. GET
https://jsonplaceholder.typicode.com/users/1 (name it "users"). Then show that:
- no file in core/, utils/, or tests/common/ changed (show the git diff --stat),
- the registry contract tests automatically picked up the new API,
- the scaffolded starter tests pass.

PHASE 5 – VERIFY (mandatory)
1. Create the venv, install requirements, run:
   pytest -n auto -v --html=reports/report.html
   Also show that runs filtered by marker work: pytest -m orders, and pytest -m smoke
2. If tests fail, decide whether the cause is a framework bug or a real API
   finding. Fix framework bugs. For API findings, keep the test and mark it
   xfail(strict=True, reason=...). Never weaken an assertion just to get green.
3. Run once more. Then report: pass/fail/xfail counts per API, the report path,
   and the list of API findings.

PHASE 6 – DOCUMENT
README must include: architecture diagram (ASCII), layer responsibilities,
setup, running (all, by API, by layer, by env, in parallel), and
"Adding a new API" covering two paths: scaffold-script and manual
step-by-step, with the users API as the worked example.

DELIVERABLES
Git-initialised working repo, docs/test_cases.md (test case table), green or
explained run, README, CI workflow. Finish with a short summary. Don't just
print the file list.
```

## Why it's built this way

- **Service Object Model.** This is the API version of Page Object Model. Each API gets a service class, so tests read like business steps and endpoint changes are fixed in one place.
- **Domain-based folders.** Each API has its own folder under `services/`, `models/`, `schemas/`, `testdata/` and `tests/`. A new API means new folders, with no edits to existing ones.
- **API registry and auto-parametrized contract tests.** Registering an API in `api_registry.yaml` gives it smoke, schema and performance tests for free.
- **Pluggable auth.** Future APIs that need a Bearer token, API key or Basic auth only need a config entry.
- **Scaffold script.** `scripts/new_api.py` generates the files for a new API from one sample call.
- **Phase 4 makes the agent prove scalability.** It must add a second API without touching the core code, instead of just claiming it can.
- **The phases are gates.** Analysis and design come before any code, so you can review the test case table first.
- **The ambiguity is called out.** `total` ≠ the sum of the option prices, so the agent can't invent a rule or quietly remove the check.
- **"Never weaken an assertion"** stops agents from loosening tests just to make them pass.

## Running it as a multi-agent system

Split the phases into separate agents: Analyst (phase 1), Test Designer (phase 2),
Framework Builder (phase 3), Scalability Prover (phase 4) and Reviewer/Runner
(phases 5–6). Each agent gets the previous agent's output as its input.
