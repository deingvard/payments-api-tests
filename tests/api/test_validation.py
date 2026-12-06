"""Malformed requests: 422/400, nothing is stored."""

from typing import Any

import pytest

from tests.builders.payment_builder import PaymentBuilder
from tests.clients.payments_client import PaymentsClient
from tests.support.db import Database


@pytest.mark.parametrize(
    ("change", "value"),
    [
        ("amount", "0"),
        ("amount", "-10.00"),
        ("amount", "10.001"),
        ("amount", "1000000.01"),
        ("amount", "abc"),
        ("currency", "USD"),
        ("currency", ""),
        ("debtor_iban", "LT30730001"),
        ("debtor_iban", "LT30" + "1" * 31),
        ("creditor_iban", "lt037300010000000002"),
    ],
)
def test_invalid_field_returns_422(
    api: PaymentsClient, db: Database, payment: PaymentBuilder, debtor: str, change: str, value: Any
) -> None:
    body = payment.build() | {change: value}

    resp = api.create_payment(body)

    assert resp.status_code == 422, resp.text
    assert db.payments_by_debtor(debtor) == 0


@pytest.mark.parametrize("field", ["debtor_iban", "creditor_iban", "amount", "currency"])
def test_missing_field_returns_422(api: PaymentsClient, payment: PaymentBuilder, field: str) -> None:
    assert api.create_payment(payment.without(field).build()).status_code == 422


def test_missing_idempotency_key_is_refused(api: PaymentsClient, db: Database, payment: PaymentBuilder, debtor: str) -> None:
    resp = api.create_payment_without_key(payment.build())

    assert resp.status_code == 422
    assert db.payments_by_debtor(debtor) == 0
