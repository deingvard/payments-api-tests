"""Core banking failures (WireMock): a timeout or an outage must never lose or double a payment."""

import uuid

from tests.assertions.payment_assertions import assert_balance, assert_db_matches_response, assert_payment
from tests.builders.payment_builder import PaymentBuilder
from tests.clients.payments_client import PaymentsClient
from tests.support.db import Database
from tests.support.wiremock import CoreBankingStub


def test_timeout_keeps_payment_pending_and_money_untouched(
    api: PaymentsClient, db: Database, payment: PaymentBuilder, debtor: str, core: CoreBankingStub
) -> None:
    core.delay_for(debtor, millis=3000)  # service timeout is 1 s

    body = assert_payment(api.create_payment(payment.build()), 202, "PENDING")

    assert_db_matches_response(db, body)
    assert_balance(db, debtor, "1000.00")


def test_retry_after_timeout_does_not_book_twice(
    api: PaymentsClient, db: Database, payment: PaymentBuilder, debtor: str, core: CoreBankingStub
) -> None:
    core.delay_for(debtor, millis=3000)
    key, body = str(uuid.uuid4()), payment.build()

    first = assert_payment(api.create_payment(body, key), 202, "PENDING")
    retry = api.create_payment(body, key)

    assert retry.status_code == 200
    assert retry.json() == first
    assert core.booking_calls_for(debtor) == 1
    assert db.payments_by_key(key) == 1


def test_core_outage_returns_503_and_stores_nothing(
    api: PaymentsClient, db: Database, payment: PaymentBuilder, debtor: str, core: CoreBankingStub
) -> None:
    core.fail_for(debtor, status=503)

    resp = api.create_payment(payment.build())

    assert resp.status_code == 503
    assert db.payments_by_debtor(debtor) == 0
    assert_balance(db, debtor, "1000.00")


def test_retry_after_outage_succeeds_with_same_key(
    api: PaymentsClient, db: Database, payment: PaymentBuilder, debtor: str, core: CoreBankingStub
) -> None:
    key, body = str(uuid.uuid4()), payment.build()
    core.fail_for(debtor, status=503)
    assert api.create_payment(body, key).status_code == 503

    core.cleanup()  # core banking is back
    assert_payment(api.create_payment(body, key), 201, "ACCEPTED")

    assert db.payments_by_key(key) == 1
    assert_balance(db, debtor, "900.00")
