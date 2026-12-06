"""Database models. PostgreSQL in docker compose and CI, any SQLAlchemy URL works."""

import os
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import DateTime, Numeric, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5432/payments")
POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "5"))

engine = create_engine(DATABASE_URL, pool_size=POOL_SIZE, max_overflow=POOL_SIZE, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "accounts"

    iban: Mapped[str] = mapped_column(String(34), primary_key=True)
    balance: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(10))  # OPEN | CLOSED


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    # unique=True creates the index that makes the idempotency lookup fast
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    debtor_iban: Mapped[str] = mapped_column(String(34))
    creditor_iban: Mapped[str] = mapped_column(String(34))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(10))  # ACCEPTED | REJECTED | PENDING | RETURNED
    reason_code: Mapped[str | None] = mapped_column(String(4), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
