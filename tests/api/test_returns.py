from tests.assertions.payment_assertions import assert_balance, assert_payment
from tests.builders.payment_builder import PaymentBuilder
from tests.clients.payments_client import PaymentsClient
from tests.support.db import Database


def test_return_moves_money_back_once(
    api: PaymentsClient, db: Database, payment: PaymentBuilder, debtor: str, creditor: str
) -> None:
    created = assert_payment(api.create_payment(payment.with_amount("300.00").build()), 201, "ACCEPTED")

    assert_payment(api.return_payment(created["id"]), 200, "RETURNED")
    assert_balance(db, debtor, "1000.00")
    assert_balance(db, creditor, "0.00")


def test_second_return_is_refused_and_money_does_not_move_again(
    api: PaymentsClient, db: Database, payment: PaymentBuilder, debtor: str
) -> None:
    created = assert_payment(api.create_payment(payment.build()), 201, "ACCEPTED")
    api.return_payment(created["id"])

    second = api.return_payment(created["id"])

    assert second.status_code == 409
    assert_balance(db, debtor, "1000.00")


def test_rejected_payment_cannot_be_returned(api: PaymentsClient, payment: PaymentBuilder) -> None:
    created = assert_payment(api.create_payment(payment.with_amount("5000.00").build()), 201, "REJECTED", "AM04")

    assert api.return_payment(created["id"]).status_code == 409


def test_return_of_unknown_payment_returns_404(api: PaymentsClient) -> None:
    assert api.return_payment("00000000-0000-0000-0000-000000000000").status_code == 404
