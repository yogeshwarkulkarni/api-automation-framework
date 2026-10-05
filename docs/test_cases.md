# Test Case Catalogue

Legend — Priority: P1 (blocker) · P2 (major) · P3 (minor).
Status column in the run report: `xfail(F-n)` = known API finding, kept strict so a fix is noticed.

## API findings referenced below

| ID  | Finding |
|-----|---------|
| F-1 | `orders` responds with `Content-Type: text/plain; charset=utf-8` instead of `application/json`. |
| F-2 | `orders` rejects unsupported methods with `403 Forbidden` (HTML body) instead of `405 Method Not Allowed`. |
| F-3 | `orders.total` (113034) cannot be reconciled from the payload: Σ option prices = 16500 and no base price / tax / fee fields are exposed. |

## REG — Generic registry contract (auto-parametrized over every endpoint in `config/api_registry.yaml`)

| ID | API | Category | Title | Preconditions | Steps | Expected | Priority | Marker |
|----|-----|----------|-------|---------------|-------|----------|----------|--------|
| REG-001 | all | Smoke | Endpoint returns its registered status | Endpoint registered | Call endpoint via generic service | Status == `expected_status` | P1 | smoke |
| REG-002 | all | Smoke | Endpoint returns registered content type | Endpoint registered | Call endpoint, read `Content-Type` | Media type == `expected_content_type` (orders: xfail F-1) | P1 | smoke |
| REG-003 | all | Smoke | Endpoint returns non-empty body | Endpoint registered | Call endpoint | Body length > 0 | P1 | smoke |
| REG-004 | all | Contract | Registered schema file is a valid Draft 2020-12 schema | Schema path in registry | Load + `check_schema` | Schema loads and is valid | P1 | contract |
| REG-005 | all | Contract | Body validates against registered schema | REG-004 | Call endpoint, validate JSON | Zero schema errors | P1 | contract |
| REG-006 | all | Perf | Response time within env threshold | Threshold in `environments.yaml` (or registry override) | Call endpoint, measure wall time | elapsed_ms < threshold | P2 | perf |

## ORD — Orders API (`GET /{order_ref}`)

| ID | API | Category | Title | Preconditions | Steps | Expected | Priority | Marker |
|----|-----|----------|-------|---------------|-------|----------|----------|--------|
| ORD-001 | orders | Smoke | Get order returns 200 | API reachable | `OrderService.get_order()` | 200 OK | P1 | smoke |
| ORD-002 | orders | Smoke | Get order returns JSON content type | ORD-001 | Read `Content-Type` | `application/json` (xfail F-1) | P1 | smoke |
| ORD-003 | orders | Smoke | Body is non-empty, valid JSON object | ORD-001 | Parse body | Non-empty, parses to an object | P1 | smoke |
| ORD-004 | orders | Contract | Body matches JSON schema (2020-12, additionalProperties=false) | Schema file | Validate body | Zero errors | P1 | contract |
| ORD-005 | orders | Contract | Body parses into strict pydantic `OrderEnvelope` | Model | `response.model` | No ValidationError | P1 | contract |
| ORD-006 | orders | Contract | Required keys present at every object level (param: object path) | testdata key map | Compare keys | Expected ⊆ actual | P1 | contract |
| ORD-007 | orders | Contract | No unexpected keys at every object level (param: object path) | testdata key map | Compare keys | actual ⊆ expected | P1 | contract |
| ORD-008 | orders | Contract | Field has correct JSON type (param: path → type) | testdata type map | Read field | Type matches | P1 | contract |
| ORD-009 | orders | Functional | Order id matches `^TSLA-ORD-\d{4}-\d+$` | — | Regex match | Match | P1 | functional |
| ORD-010 | orders | Functional | Customer email is a valid address | — | Email regex | Valid | P1 | functional |
| ORD-011 | orders | Functional | Customer name is non-empty (not whitespace) | — | Strip + length | len > 0 | P2 | functional |
| ORD-012 | orders | Functional | Vehicle year within 2012..current+1 | Range in testdata | Range check | In range | P2 | functional |
| ORD-013 | orders | Functional | Vehicle model in allowed list | Allowed list in testdata | Membership | Member | P2 | functional |
| ORD-014 | orders | Functional | Vehicle variant is non-empty | — | Strip + length | len > 0 | P3 | functional |
| ORD-015 | orders | Functional | Spec is a positive integer (param: range_miles, horsepower) | — | Type + > 0 | Positive int | P2 | functional |
| ORD-016 | orders | Functional | Options list is non-empty | — | len(options) | ≥ 1 | P2 | functional |
| ORD-017 | orders | Functional | Every option has a non-empty name | ORD-016 | Iterate options | All names non-empty | P2 | functional |
| ORD-018 | orders | Functional | Every option price is a positive integer | ORD-016 | Iterate options | All prices int > 0 | P2 | functional |
| ORD-019 | orders | Data integrity | Option names are unique | ORD-016 | Find duplicates | None | P2 | functional, integrity |
| ORD-020 | orders | Data integrity | Total is a positive integer | — | Check total | int > 0 | P1 | functional, integrity |
| ORD-021 | orders | Data integrity | Total ≥ Σ option prices | — | Sum + compare | total ≥ sum | P1 | functional, integrity |
| ORD-022 | orders | Data integrity | Total fully itemised (total == Σ line items) | — | Sum + compare | Equal (xfail F-3) | P3 | functional, integrity |
| ORD-023 | orders | Data integrity | Year in id matches vehicle year (soft) | — | Compare | Warning only (ambiguity A4) | P3 | functional, integrity |
| ORD-024 | orders | Data integrity | Field equals golden value (param: path) | Golden values in testdata | Read field | Equal | P2 | functional, integrity |
| ORD-025 | orders | Data integrity | Model round-trip equals raw JSON (no coercion/loss) | ORD-005 | `model_dump(by_alias)` vs JSON | Equal | P2 | contract, integrity |
| ORD-026 | orders | Negative | Unknown order ref → 404 (param: refs) | Refs in testdata | `get_order(ref)` | 404 | P1 | negative |
| ORD-027 | orders | Negative | Unsupported method rejected (param: POST/PUT/PATCH/DELETE) | — | `send_order_request(method)` | 4xx and no order body | P1 | negative |
| ORD-028 | orders | Negative | Unsupported method returns 405 | — | POST to order | 405 (xfail F-2) | P3 | negative |
| ORD-029 | orders | Negative | Malformed JSON surfaced as clear error (param: bodies; mocked with `responses`) | Mocked 200 | `get_order()` → `.json()` / `.model` | `InvalidJsonError` raised | P1 | negative |
| ORD-030 | orders | Negative | Missing required field fails schema + model (param: every required path) | payload_mutator | remove field | Schema & pydantic both reject | P1 | negative |
| ORD-031 | orders | Negative | Wrong type fails schema + model (param: every path) | payload_mutator | change type | Both reject | P1 | negative |
| ORD-032 | orders | Negative | Null value fails schema + model (param: every path) | payload_mutator | nullify | Both reject | P1 | negative |
| ORD-033 | orders | Negative | Unexpected key fails schema + model (param: every object path) | payload_mutator | add field | Both reject | P2 | negative |
| ORD-034 | orders | Negative | Business-invalid value fails schema (param: bad id/email/year/price/hp/empty options/empty name) | payload_mutator | set value | Schema rejects | P2 | negative |
| ORD-035 | orders | Non-functional | Response time < env threshold | Threshold in config | Measure | elapsed < threshold | P2 | perf |
| ORD-036 | orders | Non-functional | Payload size sane (1 B ≤ size ≤ max; equals Content-Length) | Max in config | Measure | Within bounds | P3 | perf |
| ORD-037 | orders | Non-functional | Repeated calls return identical body (idempotency) | N in config | Call N times | All bodies equal | P2 | perf |
| ORD-038 | orders | Non-functional | Repeated calls return same ETag | N in config | Call N times | All ETags equal and present | P3 | perf |
| ORD-039 | orders | Non-functional | `X-Content-Type-Options: nosniff` present | — | Read header | `nosniff` | P3 | perf |

## USR — users API (`GET /users/1`) — scaffolded starter set

| ID | API | Category | Title | Preconditions | Steps | Expected | Priority | Marker |
|----|-----|----------|-------|---------------|-------|----------|----------|--------|
| USR-001 | users | Smoke | get_user returns 200 | API reachable | Call service | Status 200 | P1 | smoke |
| USR-002 | users | Contract | Body parses into strict User | — | Parse | No ValidationError | P1 | contract |
| USR-003 | users | Contract | Body matches inferred JSON schema | — | Validate | 0 errors | P1 | contract |
| USR-004 | users | Contract | Top-level keys match testdata | — | Compare keys | Exact match | P2 | contract |

(Plus REG-001..006 automatically via `tests/common/test_registry_contract.py`.)
