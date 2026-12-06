"""All HTTP calls to the payments API in one place."""

import uuid
from typing import Any

import httpx


class PaymentsClient:
    def __init__(self, base_url: str) -> None:
        self.http = httpx.Client(base_url=base_url, timeout=10)

    def create_payment(self, body: dict[str, Any], idempotency_key: str | None = None) -> httpx.Response:
        key = idempotency_key or str(uuid.uuid4())
        return self.http.post("/payments", json=body, headers={"Idempotency-Key": key})

    def create_payment_without_key(self, body: dict[str, Any]) -> httpx.Response:
        return self.http.post("/payments", json=body)

    def get_payment(self, payment_id: str) -> httpx.Response:
        return self.http.get(f"/payments/{payment_id}")

    def return_payment(self, payment_id: str) -> httpx.Response:
        return self.http.post(f"/payments/{payment_id}/return")

    def get_account(self, iban: str) -> httpx.Response:
        return self.http.get(f"/accounts/{iban}")

    def seed_account(self, balance: str = "1000.00", status: str = "OPEN") -> str:
        resp = self.http.post("/test-support/accounts", json={"balance": balance, "status": status})
        resp.raise_for_status()
        return str(resp.json()["iban"])
