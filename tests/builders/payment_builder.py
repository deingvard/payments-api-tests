"""Builds a valid payment request; each test changes only what it is about."""

from typing import Any


class PaymentBuilder:
    def __init__(self, debtor_iban: str, creditor_iban: str) -> None:
        self._body: dict[str, Any] = {
            "debtor_iban": debtor_iban,
            "creditor_iban": creditor_iban,
            "amount": "100.00",
            "currency": "EUR",
        }

    def with_amount(self, amount: Any) -> "PaymentBuilder":
        self._body["amount"] = amount
        return self

    def with_currency(self, currency: Any) -> "PaymentBuilder":
        self._body["currency"] = currency
        return self

    def with_debtor(self, iban: Any) -> "PaymentBuilder":
        self._body["debtor_iban"] = iban
        return self

    def with_creditor(self, iban: Any) -> "PaymentBuilder":
        self._body["creditor_iban"] = iban
        return self

    def without(self, field: str) -> "PaymentBuilder":
        self._body.pop(field, None)
        return self

    def build(self) -> dict[str, Any]:
        return dict(self._body)
