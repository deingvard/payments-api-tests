"""WireMock admin API: per-test stubs for the core banking system.

Stubs match on the debtor IBAN, which is unique per test, so tests can run in parallel.
"""

from typing import Any

import httpx


class CoreBankingStub:
    def __init__(self, admin_url: str) -> None:
        self.http = httpx.Client(base_url=admin_url, timeout=10)
        self.created: list[str] = []

    def _stub(self, debtor_iban: str, response: dict[str, Any]) -> None:
        mapping = {
            "priority": 1,
            "request": {
                "method": "POST",
                "urlPath": "/core/book",
                "bodyPatterns": [{"matchesJsonPath": f"$[?(@.debtor_iban == '{debtor_iban}')]"}],
            },
            "response": response,
        }
        resp = self.http.post("/__admin/mappings", json=mapping)
        resp.raise_for_status()
        self.created.append(resp.json()["id"])

    def delay_for(self, debtor_iban: str, millis: int) -> None:
        self._stub(debtor_iban, {"status": 200, "fixedDelayMilliseconds": millis, "jsonBody": {"booked": True}})

    def fail_for(self, debtor_iban: str, status: int = 503) -> None:
        self._stub(debtor_iban, {"status": status, "jsonBody": {"error": "unavailable"}})

    def booking_calls_for(self, debtor_iban: str) -> int:
        query = {
            "method": "POST",
            "urlPath": "/core/book",
            "bodyPatterns": [{"matchesJsonPath": f"$[?(@.debtor_iban == '{debtor_iban}')]"}],
        }
        return int(self.http.post("/__admin/requests/count", json=query).json()["count"])

    def cleanup(self) -> None:
        for stub_id in self.created:
            self.http.delete(f"/__admin/mappings/{stub_id}")
        self.created.clear()
