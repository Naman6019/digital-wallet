"""Milestone 1 verification tests: schema invariants & DB-level constraints."""

from __future__ import annotations

import os
import uuid
import psycopg
from psycopg import errors
import pytest

from app.db.migrate import apply_migrations


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://wallet:wallet_pass@localhost:5432/digital_wallet",
)


@pytest.fixture(scope="session", autouse=True)
def ensure_migrated():
    apply_migrations(DATABASE_URL)


@pytest.fixture()
def db_conn():
    with psycopg.connect(DATABASE_URL) as conn:
        yield conn


def _create_user_and_wallet(cur, suffix: str) -> tuple[int, int]:
    cur.execute(
        """
        INSERT INTO users (name, email, phone, kyc_status)
        VALUES (%s, %s, %s, 'VERIFIED')
        RETURNING id
        """,
        (f"User {suffix}", f"user_{suffix}@example.com", f"+9199{suffix[:8].ljust(8, '0')}"),
    )
    user_id = cur.fetchone()[0]
    cur.execute(
        """
        INSERT INTO accounts (user_id, account_kind, wallet_type, label, balance)
        VALUES (%s, 'USER_WALLET', 'MAIN', 'Main Wallet', 0)
        RETURNING id
        """,
        (user_id,),
    )
    wallet_id = cur.fetchone()[0]
    return user_id, wallet_id


def test_system_accounts_and_tables_seeded(db_conn):
    with db_conn.cursor() as cur:
        cur.execute(
            "SELECT wallet_type FROM accounts WHERE account_kind = 'SYSTEM' ORDER BY wallet_type"
        )
        system_types = [r[0] for r in cur.fetchall()]
        assert system_types == ["CASH_IN", "CASH_OUT", "FEE_REVENUE"]

        cur.execute("SELECT job_name FROM job_locks ORDER BY job_name")
        jobs = [r[0] for r in cur.fetchall()]
        assert "nightly_reconciliation" in jobs


def test_user_wallet_cannot_go_negative_but_system_account_can(db_conn):
    suffix = uuid.uuid4().hex[:8]
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            _, wallet_id = _create_user_and_wallet(cur, suffix)

    with pytest.raises(errors.CheckViolation):
        with db_conn.transaction():
            with db_conn.cursor() as cur:
                cur.execute(
                    "UPDATE accounts SET balance = -1 WHERE id = %s",
                    (wallet_id,),
                )

    with db_conn.transaction():
        with db_conn.cursor() as cur:
            cur.execute(
                "SELECT id, balance FROM accounts WHERE account_kind = 'SYSTEM' AND wallet_type = 'CASH_IN'"
            )
            cash_in_id, orig_balance = cur.fetchone()
            cur.execute("UPDATE accounts SET balance = -5000 WHERE id = %s", (cash_in_id,))
            cur.execute("SELECT balance FROM accounts WHERE id = %s", (cash_in_id,))
            assert cur.fetchone()[0] == -5000
            cur.execute("UPDATE accounts SET balance = %s WHERE id = %s", (orig_balance, cash_in_id))


def test_ledger_entry_amount_must_be_positive_and_valid_direction(db_conn):
    suffix = uuid.uuid4().hex[:8]
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            user_id, wallet_id = _create_user_and_wallet(cur, suffix)
            cur.execute("SELECT id FROM accounts WHERE wallet_type = 'CASH_IN'")
            cash_in_id = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO transfers (type, status, amount, source_account_id, destination_account_id, initiated_by_user_id)
                VALUES ('TOPUP', 'HELD', 1000, %s, %s, %s)
                RETURNING id
                """,
                (cash_in_id, wallet_id, user_id),
            )
            transfer_id = cur.fetchone()[0]

    with pytest.raises(errors.CheckViolation):
        with db_conn.transaction():
            with db_conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO ledger_entries (transfer_id, account_id, direction, amount)
                    VALUES (%s, %s, 'CREDIT', 0)
                    """,
                    (transfer_id, wallet_id),
                )

    with pytest.raises(errors.CheckViolation):
        with db_conn.transaction():
            with db_conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO ledger_entries (transfer_id, account_id, direction, amount)
                    VALUES (%s, %s, 'SIDEWAYS', 100)
                    """,
                    (transfer_id, wallet_id),
                )


def test_ledger_entries_and_status_logs_are_append_only(db_conn):
    suffix = uuid.uuid4().hex[:8]
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            user_id, wallet_id = _create_user_and_wallet(cur, suffix)
            cur.execute("SELECT id FROM accounts WHERE wallet_type = 'CASH_IN'")
            cash_in_id = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO transfers (type, status, amount, source_account_id, destination_account_id, initiated_by_user_id)
                VALUES ('TOPUP', 'COMPLETED', 10000, %s, %s, %s)
                RETURNING id
                """,
                (cash_in_id, wallet_id, user_id),
            )
            transfer_id = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO ledger_entries (transfer_id, account_id, direction, amount)
                VALUES (%s, %s, 'DEBIT', 10000), (%s, %s, 'CREDIT', 10000)
                RETURNING id
                """,
                (transfer_id, cash_in_id, transfer_id, wallet_id),
            )
            entry_id = cur.fetchone()[0]
            cur.execute("UPDATE accounts SET balance = balance - 10000 WHERE id = %s", (cash_in_id,))
            cur.execute("UPDATE accounts SET balance = balance + 10000 WHERE id = %s", (wallet_id,))
            cur.execute(
                """
                INSERT INTO transfer_status_logs (transfer_id, from_status, to_status, changed_by)
                VALUES (%s, NULL, 'COMPLETED', 'test')
                RETURNING id
                """,
                (transfer_id,),
            )
            log_id = cur.fetchone()[0]

    with pytest.raises(errors.RestrictViolation):
        with db_conn.transaction():
            with db_conn.cursor() as cur:
                cur.execute("UPDATE ledger_entries SET amount = 999 WHERE id = %s", (entry_id,))

    with pytest.raises(errors.RestrictViolation):
        with db_conn.transaction():
            with db_conn.cursor() as cur:
                cur.execute("DELETE FROM ledger_entries WHERE id = %s", (entry_id,))

    with pytest.raises(errors.RestrictViolation):
        with db_conn.transaction():
            with db_conn.cursor() as cur:
                cur.execute("UPDATE transfer_status_logs SET to_status = 'FAILED' WHERE id = %s", (log_id,))

    with pytest.raises(errors.RestrictViolation):
        with db_conn.transaction():
            with db_conn.cursor() as cur:
                cur.execute("DELETE FROM transfer_status_logs WHERE id = %s", (log_id,))


def test_unbalanced_completed_transfer_fails_at_commit(db_conn):
    suffix = uuid.uuid4().hex[:8]
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            user_id, wallet_id = _create_user_and_wallet(cur, suffix)
            cur.execute("SELECT id FROM accounts WHERE wallet_type = 'CASH_IN'")
            cash_in_id = cur.fetchone()[0]

    with pytest.raises(errors.CheckViolation):
        with db_conn.transaction():
            with db_conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO transfers (type, status, amount, source_account_id, destination_account_id, initiated_by_user_id)
                    VALUES ('TOPUP', 'COMPLETED', 5000, %s, %s, %s)
                    RETURNING id
                    """,
                    (cash_in_id, wallet_id, user_id),
                )
                transfer_id = cur.fetchone()[0]
                # Only debit inserted, missing matching credit
                cur.execute(
                    """
                    INSERT INTO ledger_entries (transfer_id, account_id, direction, amount)
                    VALUES (%s, %s, 'DEBIT', 5000)
                    """,
                    (transfer_id, cash_in_id),
                )


def test_idempotency_key_unique_per_user(db_conn):
    s1 = uuid.uuid4().hex[:8]
    s2 = uuid.uuid4().hex[:8]
    shared_key = str(uuid.uuid4())
    with db_conn.transaction():
        with db_conn.cursor() as cur:
            u1, _ = _create_user_and_wallet(cur, s1)
            u2, _ = _create_user_and_wallet(cur, s2)
            cur.execute(
                """
                INSERT INTO idempotency_keys (user_id, idempotency_key, endpoint, request_hash, status)
                VALUES (%s, %s, '/transfers', %s, 'IN_PROGRESS')
                """,
                (u1, shared_key, "a" * 64),
            )
            # Same key for a different user must succeed
            cur.execute(
                """
                INSERT INTO idempotency_keys (user_id, idempotency_key, endpoint, request_hash, status)
                VALUES (%s, %s, '/transfers', %s, 'IN_PROGRESS')
                """,
                (u2, shared_key, "a" * 64),
            )

    with pytest.raises(errors.UniqueViolation):
        with db_conn.transaction():
            with db_conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO idempotency_keys (user_id, idempotency_key, endpoint, request_hash, status)
                    VALUES (%s, %s, '/transfers', %s, 'IN_PROGRESS')
                    """,
                    (u1, shared_key, "a" * 64),
                )
