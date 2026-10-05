# API Test Automation Framework

A scalable, domain-based API test framework built on **pytest + requests + pydantic v2 + jsonschema**,
using the **Service Object Model** pattern (the API equivalent of Page Object Model).

**Design goal:** adding a new API needs only new files (plus data entries in two YAML
config files). It never needs edits to `core/`, `utils/` or `tests/common/`.

APIs covered today:

| API | Endpoint | Tests |
|-----|----------|-------|
| `orders` | `GET {base}/{order_ref}` (static Tesla order JSON) | ORD-001..039 + REG-001..006 |
| `users` | `GET {base}/users/1` (jsonplaceholder, scaffolded demo) | USR-001..004 + REG-001..006 |

The full test-case catalogue is in [`docs/test_cases.md`](docs/test_cases.md).

---

## Architecture

```
                         ┌──────────────────────────────────────────────┐
                         │                    tests/                     │
                         │  common/test_registry_contract.py  (generic,  │
                         │     auto-parametrized over the registry)      │
                         │  orders/  users/  ...  (one folder per API)   │
                         └───────────────┬──────────────────┬────────────┘
                    calls service methods│                  │ asserts with
                                         ▼                  ▼
┌───────────────────┐   ┌────────────────────────────┐   ┌──────────────────────────┐
│ testdata/<api>/   │   │ services/<api>/            │   │ utils/validators.py      │
│ expected values,  │   │ OrderService.get_order()   │   │ assert_status, _schema,  │
│ invalid inputs    │   │ UserService.get_user() ... │   │ _response_time, ...      │
└───────────────────┘   └─────────────┬──────────────┘   │ utils/payload_mutator.py │
                                      │ inherits         └──────────────────────────┘
                                      ▼
            ┌─────────────────────────────────────────────────────────┐
            │ core/                                                   │
            │  base_service.py  builds URLs from registry, applies    │
            │                   auth, returns ApiResponse[Model]      │
            │  api_client.py    one session, all methods, retries,    │
            │                   timeout, request/response logging     │
            │  api_response.py  status, headers, json(), model,       │
            │                   elapsed_ms, size                      │
            │  auth.py          NoAuth | BearerToken | ApiKey | Basic │
            │  registry.py      typed view of api_registry.yaml       │
            └───────┬─────────────────────────────────┬───────────────┘
                    │ reads                           │ parses into
                    ▼                                 ▼
  ┌────────────────────────────────────┐   ┌─────────────────────────────┐
  │ config/                            │   │ models/<api>/  (pydantic,   │
  │  settings.py   ENV → typed Settings│   │   strict, extra=forbid)     │
  │  environments.yaml  per-env URLs,  │   │ schemas/<api>/  (JSON Schema│
  │     timeouts, perf thresholds      │   │   2020-12, additionalProps  │
  │  api_registry.yaml  APIs/endpoints │   │   = false)                  │
  └────────────────────────────────────┘   └─────────────────────────────┘
```

### Layer responsibilities

| Layer | Responsibility | Must NOT |
|-------|----------------|----------|
| `config/` | Load the active env (`--env` > `ENV` > `.env` > `qa`), base URLs, timeouts, perf thresholds; the API registry | contain logic for a specific API |
| `core/` | Generic HTTP: session, retries (429/502/503/504), timeout, logging with secrets masked, auth strategies, URL building, response wrapper | know about any specific API, assert anything |
| `services/<api>/` | One class per API, business-named methods (`get_order`, `get_user`), returning `ApiResponse[Model]` | assert, or be bypassed by tests |
| `models/<api>/` | Strict pydantic models (structural contract) | encode business rules |
| `schemas/<api>/` | JSON Schema 2020-12 (structure + value constraints) | — |
| `testdata/<api>/` | Expected values, golden data, invalid inputs | — |
| `utils/` | Generic validators (every message is "expected X, got Y"), payload mutator, logger, testdata loader | contain API-specific code |
| `tests/common/` | Registry-driven smoke/contract/perf checks for **every** endpoint | contain API-specific code |
| `tests/<api>/` | API-specific functional, integrity, negative and non-functional tests | contain URLs, sleeps or hard-coded expected values |

**Rules enforced by the design:**
- Tests and fixtures only call service methods.
- Services never assert.
- Assertions live in `utils/validators.py`, so there is no duplicated assertion logic.
- Known API defects are kept as `xfail(strict=True, raises=AssertionError)`. When the API is fixed, the test XPASSes, the run fails, and the marker gets removed. Assertions are never weakened.

---

## Setup

Requires Python 3.11+.

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # optional: ENV, LOG_LEVEL, base-URL overrides, secrets
```

## Running

Every run writes an HTML report to `reports/report.html` (configured in `pytest.ini`).
Per-process logs go to `logs/api_<worker>.log`.

| Goal | Command |
|------|---------|
| Everything, in parallel | `pytest -n auto -v --html=reports/report.html` |
| One API | `pytest -m orders` · `pytest -m users` |
| One layer | `pytest -m smoke` · `-m contract` · `-m functional` · `-m integrity` · `-m negative` · `-m perf` |
| API + layer | `pytest -m "orders and negative"` |
| Only generic registry tests | `pytest -m registry` or `pytest tests/common` |
| Pick an environment | `pytest --env prod` or `ENV=dev pytest` (or set `ENV` in `.env`) |
| Override a base URL | `ORDERS_BASE_URL=https://staging.example.com pytest -m orders` |
| Debug logging | `LOG_LEVEL=DEBUG pytest -m orders` (logs bodies too) |

Environments (`dev`, `qa`, `prod`) differ in timeouts, retries and perf thresholds
(for example `max_response_time_ms` is 5000 / 3000 / 2000).

**CI:** `.github/workflows/api-tests.yml` runs on push, PR, a daily schedule and manual dispatch.
Manual runs can choose the env and a marker expression. It installs into a venv, runs
`pytest -n auto` on Python 3.11 and 3.13, and uploads `reports/` and `logs/` as artifacts.

---

## Current findings (orders API)

| ID | Finding | Tests (strict xfail) |
|----|---------|----------------------|
| F-1 | `Content-Type: text/plain; charset=utf-8` instead of `application/json` | ORD-002, REG-002[orders] (via registry `known_issues`) |
| F-2 | Unsupported methods (POST/PUT/PATCH/DELETE) → `403` HTML, not `405 Method Not Allowed` | ORD-028 (ORD-027 still asserts a 4xx is returned) |
| F-3 | `total` 113034 ≠ Σ options 16500; no base price/tax/fee fields, so the total cannot be reconciled | ORD-022 (ORD-021 still asserts `total ≥ Σ options`) |

There is also one soft check, ORD-023 (does the year in the order ID equal `vehicle.year`?). It only
emits a `SoftAssertionWarning`, because the ID year could legitimately be the order year.

---

## Adding a new API

### Path A: scaffold script (recommended)

```bash
python scripts/new_api.py --name users --method GET \
    --base-url https://jsonplaceholder.typicode.com --path /users/1
# optional: --endpoint-name get_user --prefix USR --auth bearer --expected-status 200
```

The script fetches a live sample and generates the following:

| File | Content |
|------|---------|
| `services/users/user_service.py` | `UserService(BaseService)` with `get_user()` |
| `models/users/user.py` | strict pydantic models inferred from the sample (`User`, `Address`, `Geo`, `Company`) |
| `schemas/users/user_schema.json` | JSON Schema 2020-12 inferred from the sample, every object `additionalProperties: false` |
| `testdata/users/expected_values.json` | stub (path, top-level keys) |
| `tests/users/conftest.py`, `tests/users/test_users_starter.py` | fixtures + USR-001..004 |
| *appended* `config/api_registry.yaml` | registry entry |
| *appended* `config/environments.yaml` | base URL for every env |
| *appended* `docs/test_cases.md` | starter test-case rows |

Then run `pytest -m users`. You get the 4 starter tests plus the 6 generic REG tests,
which are picked up from the registry automatically. The `users` marker is registered
from the registry too (see `tests/conftest.py`), so `pytest.ini` doesn't need editing.

What the users scaffold actually changed (`git diff --stat` of that commit):

```
 config/api_registry.yaml            | 12 +++++
 config/environments.yaml            |  4 ++
 docs/test_cases.md                  | 11 +++++
 models/users/user.py                | 39 +++++++++++++++
 schemas/users/user_schema.json      | 97 +++++++++++++++++++++++++++++++++++++
 services/users/user_service.py      | 15 ++++++
 testdata/users/expected_values.json | 14 ++++++
 tests/users/conftest.py             | 28 +++++++++++
 tests/users/test_users_starter.py   | 35 +++++++++++++
 (+ three empty __init__.py)          12 files changed, 255 insertions(+), 0 deletions
```
Nothing under `core/`, `utils/` or `tests/common/` changed.

After scaffolding, review the inferred model and schema (tighten types, add `format`,
`pattern` and `minimum` constraints, and mark optional fields). Then add functional and
negative tests in `tests/users/`, reusing `utils/validators.py` and `utils/payload_mutator.py`.

### Path B: manual, step by step (same users example)

1. **Base URL.** Append to the end of `config/environments.yaml` (under `base_urls:`):
   ```yaml
     users:
       dev: https://jsonplaceholder.typicode.com
       qa: https://jsonplaceholder.typicode.com
       prod: https://jsonplaceholder.typicode.com
   ```
2. **Registry entry.** Append to the end of `config/api_registry.yaml` (under `apis:`):
   ```yaml
     - name: users
       base_url_key: users
       auth: {type: none}            # or {type: bearer, token_env: USERS_TOKEN}
       endpoints:
         - name: get_user
           method: GET
           path: /users/{user_id}
           path_params: {user_id: 1}
           schema: users/user_schema.json
           expected_status: 200
           expected_content_type: application/json
   ```
   From this point `tests/common` already covers the endpoint (REG-001..006).
3. **Schema.** `schemas/users/user_schema.json`: Draft 2020-12, `additionalProperties: false`, `required` lists.
4. **Model.** `models/users/user.py`: subclass `core.base_model.StrictModel`:
   ```python
   class User(StrictModel):
       id: int
       name: str
       email: str
       ...
   ```
5. **Service.** `services/users/user_service.py`:
   ```python
   class UserService(BaseService):
       api_name = "users"
       models = {"get_user": User}

       def get_user(self, user_id: int | None = None) -> ApiResponse[User]:
           return self.call("get_user", path_params={"user_id": user_id} if user_id else None)
   ```
6. **Test data.** `testdata/users/expected_values.json`: expected and invalid values. Load it with `utils.testdata.load_testdata("users")`.
7. **Tests.** Create `tests/users/__init__.py`, plus a `conftest.py` with a `user_service` fixture
   (`service_factory(UserService)`). Then add test modules with `pytestmark = [pytest.mark.users]`
   and layer markers, a `"""USR-00n: ..."""` docstring per test, and assertions from `utils.validators`.
8. **Docs.** Add the USR rows to `docs/test_cases.md`.

**Adding an auth type** (e.g. OAuth client-credentials): add a new class plus
`@register_auth("oauth_cc")` in a new module imported by your service. The other strategies don't change.

---

## Project layout

```
config/        settings.py, environments.yaml, api_registry.yaml
core/          api_client.py, api_response.py, auth.py, base_service.py, base_model.py, registry.py
services/      orders/order_service.py, users/user_service.py
models/        orders/order.py, users/user.py
schemas/       orders/order_schema.json, users/user_schema.json
testdata/      orders/expected_values.json, users/expected_values.json
utils/         validators.py, payload_mutator.py, logger.py, testdata.py
tests/         conftest.py, common/, orders/, users/
scripts/       new_api.py
docs/          test_cases.md
.github/workflows/api-tests.yml
```
