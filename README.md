# Payments API Test Suite

[![CI](https://github.com/deingvard/payments-api-tests/actions/workflows/ci.yml/badge.svg)](https://github.com/deingvard/payments-api-tests/actions/workflows/ci.yml)

Test automation for a small payments API: SEPA-style transfers, ISO 20022 reject codes, returns,
duplicate prevention and core banking failures. Python, pytest, WireMock, Pact, k6, GitHub Actions.

> Personal learning project. The service is a training service written for this repo; all data is synthetic.

## How it fits together

```
pytest / k6 / Pact ──HTTP──▶ Payments API (FastAPI) ──▶ PostgreSQL
        │                          │
        │                          └──HTTP──▶ Core banking (WireMock: OK, delay, 503)
        └──SQL──▶ checks that the database matches every API response
```

## What is tested

| Risk | Tests | How |
|---|---|---|
| Money moves wrongly | `test_create_payment.py` | API response, DB record and both balances are checked after each payment |
| Wrong reject handling | `test_rejects.py` | AC01 wrong or unknown IBAN, AC04 closed account, AM04 insufficient funds; no call to core banking, no money moves |
| Bad input reaches the DB | `test_validation.py` | 15 malformed requests (bad fields, missing fields, no Idempotency-Key) → 422, nothing stored |
| Double refund | `test_returns.py` | Return moves money back once; second return → 409 |
| Duplicate payment | `test_idempotency.py` | Same `Idempotency-Key` → same result and one booking, also with 5 parallel requests; same key + different body → 409 |
| Lost or double payment on timeout | `test_core_banking_failures.py` | WireMock delays 3 s (service timeout 1 s) → `PENDING`, retry books nothing; 503 → nothing stored, retry succeeds |
| Client and API drift apart | `tests/contract` | Pact V4 consumer test + provider verification with provider states |
| Slow under load | `load/load.js` | k6 thresholds: p95 and error rate; smoke on every push, 50 users nightly |

Every test creates its own accounts through a test-only endpoint (`ENABLE_TEST_SUPPORT=true`), so tests share
no data and run in parallel. Core banking stubs match on the test's own debtor IBAN for the same reason.

## Results

Measured on a 2 vCPU Linux VM, service with 2 uvicorn workers, PostgreSQL 16, WireMock 3.9.

**Parallel run (pytest-xdist).** 38 API tests: 8.1–8.3 s in one process, 3.8–4.1 s with `-n 4`
(3 runs each), about 2× faster. This works only because tests do not share accounts or stubs.

**Load (k6, `POST /payments`).**

| Run | Users | p95 | p99 | Requests/s | Errors |
|---|---|---|---|---|---|
| Smoke | 1 | 56 ms | 60 ms | 19 | 0% |
| Load, DB pool 1 | 50 | 489 ms | 667 ms | 173 | 0% |
| Load, DB pool 5 | 50 | 396 ms | 504 ms | 171 | 0% |
| Load, DB pool 5, 4 workers | 50 | 504 ms | 636 ms | 174 | 0% |

What this shows: a bigger connection pool cut p99 by about 25%, but throughput stayed at about 172 requests/s.
More workers did not help, because the VM has 2 vCPUs and k6 runs on the same machine: the limit is CPU,
not the database. At 50 users the p95 < 300 ms threshold fails, so the nightly job uses 600 ms for a shared runner.

**Do the tests catch real bugs?** Three bugs were put into the service on purpose:

| Bug | Caught by |
|---|---|
| Idempotency check removed | 3 tests: retry, 409 on changed body, retry after timeout |
| Funds check off by 1 EUR | `test_insufficient_funds_is_rejected_am04` |
| "Already returned" check removed | Not caught, and correctly so: the "status must be ACCEPTED" check still blocks a second return |

One real problem was found by rerunning the contract test: the pact uses a fixed `Idempotency-Key`, so the
second run got `200` (replay) instead of `201`. The provider state now removes payments from earlier runs.

## Run it

```bash
docker compose up -d --build --wait
pip install -r requirements.txt
pytest tests/api -n 4          # API tests
pytest tests/contract          # Pact consumer + provider
k6 run -e PROFILE=smoke load/load.js
```

Quality gates: `ruff`, `ruff format` and `mypy --strict` run in pre-commit and in CI before the tests.
CI uploads Allure results and the pact file as build artifacts (`allure serve allure-results` to view).

## Limits

- Training service, not a real payment system; no ISO 20022 XML, JSON only.
- Load numbers are from one small VM and show trends, not capacity.
