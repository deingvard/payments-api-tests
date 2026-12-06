"""Training payments API (synthetic data only).

Flow of POST /payments:
1. Idempotency-Key is required. Same key + same body returns the stored result,
   same key + different body returns 409.
2. Business checks give ISO 20022 reason codes: AC01 (wrong or unknown IBAN),
   AC04 (closed account), AM04 (insufficient funds).
3. The payment is booked in the core banking system (WireMock in tests).
   - timeout  -> outcome unknown, payment stays PENDING, no money moves
   - 5xx      -> nothing is stored, the client gets 503 and may retry
   - 2xx      -> money moves, payment is ACCEPTED
"""

import hashlib
import json
import os
import uuid
from decimal import Decimal
from typing import Annotated, Any, Literal

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from service.db import Account, Base, Payment, SessionLocal, engine
from service.iban import is_valid_iban, random_lt_iban

CORE_URL = os.getenv("CORE_URL", "http://localhost:8080")
CORE_TIMEOUT = float(os.getenv("CORE_TIMEOUT_SECONDS", "1"))
TEST_SUPPORT = os.getenv("ENABLE_TEST_SUPPORT", "false").lower() == "true"

IbanStr = Annotated[str, Field(min_length=15, max_length=34, pattern=r"^[A-Z]{2}[0-9]{2}[A-Z0-9]+$")]

app = FastAPI(title="Payments API (training)")
core_client = httpx.Client(base_url=CORE_URL, timeout=CORE_TIMEOUT)


@app.on_event("startup")
def create_tables() -> None:
    Base.metadata.create_all(engine)


def get_session() -> Any:
    with SessionLocal() as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


class PaymentRequest(BaseModel):
    debtor_iban: IbanStr
    creditor_iban: IbanStr
    amount: Decimal = Field(gt=0, le=1_000_000, decimal_places=2)
    currency: Literal["EUR"]


class PaymentResponse(BaseModel):
    id: str
    status: str
    reason_code: str | None
    debtor_iban: str
    creditor_iban: str
    amount: Decimal
    currency: str


def to_response(p: Payment) -> dict[str, Any]:
    return PaymentResponse(
        id=p.id,
        status=p.status,
        reason_code=p.reason_code,
        debtor_iban=p.debtor_iban,
        creditor_iban=p.creditor_iban,
        amount=p.amount,
        currency=p.currency,
    ).model_dump(mode="json")


def request_hash(body: PaymentRequest) -> str:
    return hashlib.sha256(json.dumps(body.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()


def reject_reason(session: Session, body: PaymentRequest) -> str | None:
    if not (is_valid_iban(body.debtor_iban) and is_valid_iban(body.creditor_iban)):
        return "AC01"
    debtor = session.get(Account, body.debtor_iban)
    creditor = session.get(Account, body.creditor_iban)
    if debtor is None or creditor is None:
        return "AC01"
    if debtor.status != "OPEN" or creditor.status != "OPEN":
        return "AC04"
    if debtor.balance < body.amount:
        return "AM04"
    return None


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/payments")
def create_payment(
    body: PaymentRequest,
    session: SessionDep,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=64)],
) -> JSONResponse:
    digest = request_hash(body)
    existing = session.scalar(select(Payment).where(Payment.idempotency_key == idempotency_key))
    if existing is not None:
        if existing.request_hash != digest:
            raise HTTPException(409, "Idempotency-Key was already used with a different request")
        return JSONResponse(to_response(existing), status_code=200, headers={"Idempotent-Replayed": "true"})

    payment = Payment(
        id=str(uuid.uuid4()),
        idempotency_key=idempotency_key,
        request_hash=digest,
        debtor_iban=body.debtor_iban,
        creditor_iban=body.creditor_iban,
        amount=body.amount,
        currency=body.currency,
        status="PENDING",
    )

    reason = reject_reason(session, body)
    if reason:
        payment.status, payment.reason_code = "REJECTED", reason
        return _store(session, payment, 201)

    try:
        resp = core_client.post(
            "/core/book",
            json={
                "payment_id": payment.id,
                "debtor_iban": body.debtor_iban,
                "creditor_iban": body.creditor_iban,
                "amount": str(body.amount),
            },
        )
    except httpx.TimeoutException:
        # Outcome unknown: keep PENDING, never move money twice.
        return _store(session, payment, 202)
    except httpx.TransportError as err:
        raise HTTPException(503, "Core banking is unavailable, retry later") from err
    if resp.status_code >= 500:
        raise HTTPException(503, "Core banking is unavailable, retry later")

    debtor = session.get(Account, body.debtor_iban, with_for_update=True)
    creditor = session.get(Account, body.creditor_iban, with_for_update=True)
    if debtor is None or creditor is None:
        raise HTTPException(409, "Account was removed during booking")
    debtor.balance -= body.amount
    creditor.balance += body.amount
    payment.status = "ACCEPTED"
    return _store(session, payment, 201)


def _store(session: Session, payment: Payment, status_code: int) -> JSONResponse:
    session.add(payment)
    try:
        session.commit()
    except IntegrityError:
        # Two requests with the same key at the same time: the first one wins.
        session.rollback()
        winner = session.scalar(select(Payment).where(Payment.idempotency_key == payment.idempotency_key))
        assert winner is not None
        return JSONResponse(to_response(winner), status_code=200, headers={"Idempotent-Replayed": "true"})
    return JSONResponse(to_response(payment), status_code=status_code)


@app.get("/payments/{payment_id}")
def get_payment(payment_id: str, session: SessionDep) -> dict[str, Any]:
    payment = session.get(Payment, payment_id)
    if payment is None:
        raise HTTPException(404, "Payment not found")
    return to_response(payment)


@app.post("/payments/{payment_id}/return")
def return_payment(payment_id: str, session: SessionDep) -> dict[str, Any]:
    payment = session.get(Payment, payment_id, with_for_update=True)
    if payment is None:
        raise HTTPException(404, "Payment not found")
    if payment.status == "RETURNED":
        raise HTTPException(409, "Payment is already returned")
    if payment.status != "ACCEPTED":
        raise HTTPException(409, f"Payment in status {payment.status} cannot be returned")
    debtor = session.get(Account, payment.debtor_iban, with_for_update=True)
    creditor = session.get(Account, payment.creditor_iban, with_for_update=True)
    if debtor is None or creditor is None:
        raise HTTPException(409, "Account was removed")
    creditor.balance -= payment.amount
    debtor.balance += payment.amount
    payment.status = "RETURNED"
    session.commit()
    return to_response(payment)


@app.get("/accounts/{iban}")
def get_account(iban: str, session: SessionDep) -> dict[str, Any]:
    account = session.get(Account, iban)
    if account is None:
        raise HTTPException(404, "Account not found")
    return {"iban": account.iban, "balance": str(account.balance), "status": account.status}


# ---- test support (off by default): lets every test create its own data ----


class AccountSeed(BaseModel):
    iban: str | None = None
    balance: Decimal = Decimal("1000.00")
    status: Literal["OPEN", "CLOSED"] = "OPEN"


if TEST_SUPPORT:

    @app.post("/test-support/accounts", status_code=201)
    def seed_account(seed: AccountSeed, session: SessionDep) -> dict[str, Any]:
        iban = seed.iban or random_lt_iban()
        account = session.get(Account, iban) or Account(iban=iban)
        account.balance, account.status = seed.balance, seed.status
        session.add(account)
        session.commit()
        return {"iban": iban, "balance": str(seed.balance), "status": seed.status}

    PROVIDER_ACCOUNTS = {
        "debtor has enough money": [("LT307300010000000001", "1000.00"), ("LT037300010000000002", "0.00")],
    }

    @app.post("/test-support/provider-states")
    def provider_state(payload: dict[str, Any], session: SessionDep) -> dict[str, str]:
        """Pact provider states: set up the data a contract interaction expects."""
        accounts = PROVIDER_ACCOUNTS.get(payload.get("state", ""), [])
        # Remove payments from earlier runs: the contract uses a fixed Idempotency-Key,
        # so without this a rerun gets 200 (replay) instead of 201.
        session.execute(delete(Payment).where(Payment.debtor_iban.in_([iban for iban, _ in accounts])))
        for iban, balance in accounts:
            account = session.get(Account, iban) or Account(iban=iban)
            account.balance, account.status = Decimal(balance), "OPEN"
            session.add(account)
        session.commit()
        return {"result": "ok"}
