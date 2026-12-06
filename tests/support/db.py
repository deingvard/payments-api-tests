"""Direct database reads: the API response must match what is stored."""

from decimal import Decimal
from typing import Any

import psycopg
from psycopg.rows import dict_row


class Database:
    def __init__(self, dsn: str) -> None:
        self.conn = psycopg.connect(dsn, autocommit=True, row_factory=dict_row)

    def payment(self, payment_id: str) -> dict[str, Any] | None:
        return self.conn.execute("SELECT * FROM payments WHERE id = %s", (payment_id,)).fetchone()

    def payments_by_key(self, key: str) -> int:
        row = self.conn.execute("SELECT count(*) AS n FROM payments WHERE idempotency_key = %s", (key,)).fetchone()
        return int(row["n"]) if row else 0

    def payments_by_debtor(self, iban: str) -> int:
        row = self.conn.execute("SELECT count(*) AS n FROM payments WHERE debtor_iban = %s", (iban,)).fetchone()
        return int(row["n"]) if row else 0

    def balance(self, iban: str) -> Decimal:
        row = self.conn.execute("SELECT balance FROM accounts WHERE iban = %s", (iban,)).fetchone()
        assert row is not None, f"account {iban} not found"
        return Decimal(row["balance"])
