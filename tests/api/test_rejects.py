"""Business rejects with ISO 20022 reason codes: the payment is stored as REJECTED and no money moves."""

from tests.assertions.payment_assertions import assert_balance, assert_db_matches_response, assert_payment
from tests.builders.payment_builder import PaymentBuilder
from tests.clients.payments_client import PaymentsClient
from tests.support.db import Database
from tests.support.wiremock import CoreBankingStub

WRONG_CHECKSUM_IBAN = "LT317300010000000001"  # valid format, mod-97 check fails
UNKNOWN_IBAN = "LT117300099999999999"  # valid checksum, no such account


def test_wrong_iban_checksum_is_rejected_ac01(
    api: PaymentsClient, db: Database, payment: PaymentBuilder, debtor: str, core: CoreBankingStub
) -> None:
    body = assert_payment(api.create_payment(payment.with_creditor(WRONG_CHECKSUM_IBAN).build()), 201, "REJECTED", "AC01")

    assert_db_matches_response(db, body)
    assert_balance(db, debtor, "1000.00")
    assert core.booking_calls_for(debtor) == 0, "a rejected payment must not reach core banking"


def test_unknown_creditor_account_is_rejected_ac01(api: PaymentsClient, payment: PaymentBuilder, debtor: str) -> None:
    assert_payment(api.create_payment(payment.with_creditor(UNKNOWN_IBAN).build()), 201, "REJECTED", "AC01")


def test_closed_debtor_account_is_rejected_ac04(api: PaymentsClient, db: Database, creditor: str) -> None:
    closed = api.seed_account("1000.00", status="CLOSED")
    body = PaymentBuilder(closed, creditor).build()

    assert_payment(api.create_payment(body), 201, "REJECTED", "AC04")
    assert_balance(db, closed, "1000.00")


def test_closed_creditor_account_is_rejected_ac04(api: PaymentsClient, debtor: str) -> None:
    closed = api.seed_account("0.00", status="CLOSED")
    assert_payment(api.create_payment(PaymentBuilder(debtor, closed).build()), 201, "REJECTED", "AC04")


def test_insufficient_funds_is_rejected_am04(
    api: PaymentsClient, db: Database, payment: PaymentBuilder, debtor: str, creditor: str
) -> None:
    assert_payment(api.create_payment(payment.with_amount("1000.01").build()), 201, "REJECTED", "AM04")

    assert_balance(db, debtor, "1000.00")
    assert_balance(db, creditor, "0.00")
