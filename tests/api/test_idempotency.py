"""Duplicate prevention: the same Idempotency-Key never creates a second payment."""

import uuid
from concurrent.futures import ThreadPoolExecutor

from tests.assertions.payment_assertions import assert_balance, assert_payment
from tests.builders.payment_builder import PaymentBuilder
from tests.clients.payments_client import PaymentsClient
from tests.support.db import Database
from tests.support.wiremock import CoreBankingStub


def test_retry_with_same_key_returns_first_result(
    api: PaymentsClient, db: Database, payment: PaymentBuilder, debtor: str, core: CoreBankingStub
) -> None:
    key, body = str(uuid.uuid4()), payment.build()

    first = assert_payment(api.create_payment(body, key), 201, "ACCEPTED")
    second = api.create_payment(body, key)

    assert second.status_code == 200
    assert second.headers.get("Idempotent-Replayed") == "true"
    assert second.json() == first
    assert db.payments_by_key(key) == 1
    assert core.booking_calls_for(debtor) == 1
    assert_balance(db, debtor, "900.00")


def test_same_key_with_different_body_returns_409(
    api: PaymentsClient, db: Database, payment: PaymentBuilder, debtor: str
) -> None:
    key = str(uuid.uuid4())
    assert_payment(api.create_payment(payment.build(), key), 201, "ACCEPTED")

    resp = api.create_payment(payment.with_amount("999.00").build(), key)

    assert resp.status_code == 409
    assert db.payments_by_key(key) == 1
    assert_balance(db, debtor, "900.00")


def test_parallel_requests_with_same_key_book_once(
    api: PaymentsClient, db: Database, payment: PaymentBuilder, debtor: str
) -> None:
    key, body = str(uuid.uuid4()), payment.build()

    with ThreadPoolExecutor(max_workers=5) as pool:
        codes = sorted(r.status_code for r in pool.map(lambda _: api.create_payment(body, key), range(5)))

    assert codes.count(201) + codes.count(200) == 5, codes
    assert db.payments_by_key(key) == 1
    assert_balance(db, debtor, "900.00")


def test_rejected_payment_is_also_idempotent(api: PaymentsClient, db: Database, payment: PaymentBuilder) -> None:
    key, body = str(uuid.uuid4()), payment.with_amount("5000.00").build()

    first = assert_payment(api.create_payment(body, key), 201, "REJECTED", "AM04")
    second = api.create_payment(body, key)

    assert second.status_code == 200
    assert second.json() == first
    assert db.payments_by_key(key) == 1
