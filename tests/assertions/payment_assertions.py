"""Shared checks: response schema, status, and the record in the database."""

from decimal import Decimal
from typing import Any

import httpx
from pydantic import BaseModel

from tests.support.db import Database


class PaymentSchema(BaseModel):
    id: str
    status: str
    reason_code: str | None
    debtor_iban: str
    creditor_iban: str
    amount: Decimal
    currency: str


def assert_payment(resp: httpx.Response, http_status: int, status: str, reason: str | None = None) -> dict[str, Any]:
    assert resp.status_code == http_status, f"HTTP {resp.status_code}: {resp.text}"
    body = PaymentSchema.model_validate(resp.json())
    assert body.status == status, f"status {body.status}, expected {status}"
    assert body.reason_code == reason, f"reason {body.reason_code}, expected {reason}"
    return dict(resp.json())


def assert_db_matches_response(db: Database, body: dict[str, Any]) -> None:
    row = db.payment(body["id"])
    assert row is not None, "payment is missing in the database"
    assert row["status"] == body["status"]
    assert row["reason_code"] == body["reason_code"]
    assert row["amount"] == Decimal(body["amount"])
    assert row["debtor_iban"] == body["debtor_iban"]


def assert_balance(db: Database, iban: str, expected: str) -> None:
    actual = db.balance(iban)
    assert actual == Decimal(expected), f"{iban}: balance {actual}, expected {expected}"
