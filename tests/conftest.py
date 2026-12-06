import os
from collections.abc import Iterator

import pytest

from tests.builders.payment_builder import PaymentBuilder
from tests.clients.payments_client import PaymentsClient
from tests.support.db import Database
from tests.support.wiremock import CoreBankingStub

API_URL = os.getenv("API_URL", "http://localhost:8000")
WIREMOCK_URL = os.getenv("WIREMOCK_URL", "http://localhost:8080")
DB_DSN = os.getenv("DB_DSN", "postgresql://postgres:postgres@localhost:5432/payments")


@pytest.fixture(scope="session")
def api() -> PaymentsClient:
    return PaymentsClient(API_URL)


@pytest.fixture(scope="session")
def db() -> Database:
    return Database(DB_DSN)


@pytest.fixture
def core() -> Iterator[CoreBankingStub]:
    stub = CoreBankingStub(WIREMOCK_URL)
    yield stub
    stub.cleanup()


@pytest.fixture
def debtor(api: PaymentsClient) -> str:
    """A fresh account with 1000.00 EUR for every test: no shared data between tests."""
    return api.seed_account("1000.00")


@pytest.fixture
def creditor(api: PaymentsClient) -> str:
    return api.seed_account("0.00")


@pytest.fixture
def payment(debtor: str, creditor: str) -> PaymentBuilder:
    return PaymentBuilder(debtor, creditor)
