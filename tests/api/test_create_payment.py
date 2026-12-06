import pytest

from tests.assertions.payment_assertions import assert_balance, assert_db_matches_response, assert_payment
from tests.builders.payment_builder import PaymentBuilder
from tests.clients.payments_client import PaymentsClient
from tests.support.db import Database


def test_valid_payment_is_accepted_and_money_moves(
    api: PaymentsClient, db: Database, payment: PaymentBuilder, debtor: str, creditor: str
) -> None:
    body = assert_payment(api.create_payment(payment.with_amount("250.50").build()), 201, "ACCEPTED")

    assert_db_matches_response(db, body)
    assert_balance(db, debtor, "749.50")
    assert_balance(db, creditor, "250.50")


def test_created_payment_can_be_read_back(api: PaymentsClient, payment: PaymentBuilder) -> None:
    created = assert_payment(api.create_payment(payment.build()), 201, "ACCEPTED")

    fetched = assert_payment(api.get_payment(created["id"]), 200, "ACCEPTED")
    assert fetched == created


def test_payment_of_the_whole_balance_is_accepted(
    api: PaymentsClient, db: Database, payment: PaymentBuilder, debtor: str
) -> None:
    assert_payment(api.create_payment(payment.with_amount("1000.00").build()), 201, "ACCEPTED")
    assert_balance(db, debtor, "0.00")


def test_unknown_payment_returns_404(api: PaymentsClient) -> None:
    assert api.get_payment("00000000-0000-0000-0000-000000000000").status_code == 404


@pytest.mark.parametrize("amount", ["0.01", "999.99"])
def test_boundary_amounts_are_accepted(api: PaymentsClient, payment: PaymentBuilder, amount: str) -> None:
    assert_payment(api.create_payment(payment.with_amount(amount).build()), 201, "ACCEPTED")
