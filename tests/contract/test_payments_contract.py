"""Consumer-driven contract (Pact V4).

1. Consumer test: the client's expectations run against a Pact mock server and are written to pacts/.
2. Provider test: the real API is checked against that pact file.
"""

import os
from pathlib import Path

import httpx
import pytest
from pact import Pact, Verifier, match

PACT_DIR = Path(__file__).resolve().parents[2] / "pacts"
API_URL = os.getenv("API_URL", "http://localhost:8000")

DEBTOR = "LT307300010000000001"
CREDITOR = "LT037300010000000002"


@pytest.mark.contract
def test_consumer_expects_accepted_payment() -> None:
    pact = Pact("payments-client", "payments-api").with_specification("V4")
    (
        pact.upon_receiving("a valid payment request")
        .given("debtor has enough money")
        .with_request("POST", "/payments")
        .with_header("Idempotency-Key", match.str("3f1c2b7e-1d2a-4c5b-9e8f-0a1b2c3d4e5f"))
        .with_body(
            {"debtor_iban": DEBTOR, "creditor_iban": CREDITOR, "amount": "10.00", "currency": "EUR"},
            content_type="application/json",
        )
        .will_respond_with(201)
        .with_body(
            {
                "id": match.uuid(),
                "status": "ACCEPTED",
                "reason_code": None,
                "debtor_iban": DEBTOR,
                "creditor_iban": CREDITOR,
                "amount": match.str("10.00"),
                "currency": "EUR",
            },
            content_type="application/json",
        )
    )

    with pact.serve() as srv:
        resp = httpx.post(
            f"{srv.url}/payments",
            json={"debtor_iban": DEBTOR, "creditor_iban": CREDITOR, "amount": "10.00", "currency": "EUR"},
            headers={"Idempotency-Key": "3f1c2b7e-1d2a-4c5b-9e8f-0a1b2c3d4e5f"},
        )
        assert resp.status_code == 201
        assert resp.json()["status"] == "ACCEPTED"

    pact.write_file(PACT_DIR, overwrite=True)


@pytest.mark.contract
def test_provider_honours_the_contract() -> None:
    verifier = (
        Verifier("payments-api")
        .add_transport(url=API_URL)
        .add_source(PACT_DIR)
        .state_handler(f"{API_URL}/test-support/provider-states", body=True)
    )
    verifier.verify()
