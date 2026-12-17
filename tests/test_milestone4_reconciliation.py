"""Milestone 4 acceptance tests: reconciliation checks, NOWAIT lock, and 10,000-transfer corruption."""

from __future__ import annotations

import os
import socket
import threading
import time
import uuid

import httpx
import psycopg
import pytest
import uvicorn

from app.db.migrate import apply_migrations
from app.main import app
from app.services.reconciliation import run_reconciliation


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://wallet:wallet_pass@localhost:5432/digital_wallet",
)
ADMIN_URL = DATABASE_URL.rsplit("/", 1)[0] + "/postgres"
RECON_TEST_DB = "digital_wallet_recon_test"
RECON_TEST_URL = DATABASE_URL.rsplit("/", 1)[0] + f"/{RECON_TEST_DB}"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def api_base_url():
    apply_migrations(DATABASE_URL)
    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 10.0
    while time.time() < deadline:
        try:
            r = httpx.get(f"{base_url}/health", timeout=1.0)
            if r.status_code == 200:
                break
        except Exception:
            time.sleep(0.1)
    else:
        raise RuntimeError("Uvicorn test server failed to start")

    try:
        yield base_url
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def test_manual_reconciliation_endpoint_and_nowait_lock(api_base_url: str):
    with httpx.Client(base_url=api_base_url, timeout=15.0) as client:
        r = client.post("/admin/reconciliation/run", headers={"Idempotency-Key": str(uuid.uuid4())})
        assert r.status_code == 202, r.text
        run_id = r.json()["run_id"]
        assert r.json()["status"] == "PASSED"

        report = client.get(f"/admin/reconciliation/runs/{run_id}").json()
        assert report["id"] == run_id
        assert report["status"] == "PASSED"
        assert report["issues_found"] == 0

    # Hold job_locks row in another connection -> NOWAIT must return 409
    with psycopg.connect(DATABASE_URL) as lock_conn:
        with lock_conn.transaction():
            with lock_conn.cursor() as cur:
                cur.execute("SELECT id FROM job_locks WHERE job_name = 'nightly_reconciliation' FOR UPDATE")
                cur.fetchone()

                with httpx.Client(base_url=api_base_url, timeout=10.0) as client:
                    r_locked = client.post(
                        "/admin/reconciliation/run",
                        headers={"Idempotency-Key": str(uuid.uuid4())},
                    )
                    assert r_locked.status_code == 409
                    assert r_locked.json()["code"] == "JOB_ALREADY_RUNNING"


def test_10000_transfers_corruption_detection():
    """Seed 10,000 transfers in an isolated DB, corrupt 3 items, verify exact detection."""
    with psycopg.connect(ADMIN_URL, autocommit=True) as admin_conn:
        with admin_conn.cursor() as cur:
            cur.execute(f"DROP DATABASE IF EXISTS {RECON_TEST_DB} WITH (FORCE)")
            cur.execute(f"CREATE DATABASE {RECON_TEST_DB}")

    apply_migrations(RECON_TEST_URL)

    with psycopg.connect(RECON_TEST_URL) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                # Create 4 users + 4 wallets so we can isolate the 3 corruptions cleanly
                cur.execute(
                    """
                    INSERT INTO users (name, email, phone, kyc_status)
                    SELECT
                        'U' || g,
                        'u' || g || '@example.com',
                        '+9190000000' || lpad(g::text, 2, '0'),
                        'VERIFIED'
                    FROM generate_series(1, 4) AS g
                    RETURNING id
                    """
                )
                user_ids = [r[0] for r in cur.fetchall()]
                cur.execute(
                    """
                    INSERT INTO accounts (user_id, account_kind, wallet_type, label, balance)
                    SELECT u_id, 'USER_WALLET', 'MAIN', 'Main', 0
                    FROM unnest(%s::bigint[]) AS u_id
                    RETURNING id
                    """,
                    (user_ids,),
                )
                wallet_ids = [r[0] for r in cur.fetchall()]
                w1, w2, w3, w4 = wallet_ids

                cur.execute("SELECT id FROM accounts WHERE wallet_type = 'CASH_IN'")
                cash_in_id = cur.fetchone()[0]

                # Top up w1 and w3 with 20,000,000 paise each
                for w_id in (w1, w3):
                    cur.execute(
                        """
                        INSERT INTO transfers (type, status, amount, source_account_id, destination_account_id)
                        VALUES ('TOPUP', 'COMPLETED', 20000000, %s, %s)
                        RETURNING id
                        """,
                        (cash_in_id, w_id),
                    )
                    tid = cur.fetchone()[0]
                    cur.execute(
                        """
                        INSERT INTO ledger_entries (transfer_id, account_id, direction, amount)
                        VALUES (%s, %s, 'DEBIT', 20000000), (%s, %s, 'CREDIT', 20000000)
                        """,
                        (tid, cash_in_id, tid, w_id),
                    )
                    cur.execute("UPDATE accounts SET balance = balance - 20000000 WHERE id = %s", (cash_in_id,))
                    cur.execute("UPDATE accounts SET balance = balance + 20000000 WHERE id = %s", (w_id,))

                # Bulk-insert 10,000 balanced peer transfers:
                # 5,000 from w1 -> w2 (1000 paise each), 5,000 from w3 -> w4 (1000 paise each)
                cur.execute(
                    """
                    WITH ins AS (
                        INSERT INTO transfers (type, status, amount, source_account_id, destination_account_id)
                        SELECT
                            'PEER_TRANSFER',
                            'COMPLETED',
                            1000,
                            CASE WHEN g <= 5000 THEN %s ELSE %s END,
                            CASE WHEN g <= 5000 THEN %s ELSE %s END
                        FROM generate_series(1, 10000) AS g
                        RETURNING id, source_account_id, destination_account_id, amount
                    )
                    INSERT INTO ledger_entries (transfer_id, account_id, direction, amount)
                    SELECT id, source_account_id, 'DEBIT', amount FROM ins
                    UNION ALL
                    SELECT id, destination_account_id, 'CREDIT', amount FROM ins
                    """,
                    (w1, w3, w2, w4),
                )
                cur.execute("UPDATE accounts SET balance = balance - 5000000 WHERE id IN (%s, %s)", (w1, w3))
                cur.execute("UPDATE accounts SET balance = balance + 5000000 WHERE id IN (%s, %s)", (w2, w4))

        # Baseline clean run -> 0 issues
        clean_report = run_reconciliation(conn)
        assert clean_report["status"] == "PASSED"
        assert clean_report["issues_found"] == 0
        assert clean_report["total_transfers_checked"] == 10002

        # Pick 2 distinct peer transfers for corruptions 1 and 2
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id FROM transfers
                    WHERE type = 'PEER_TRANSFER' AND source_account_id = %s
                    ORDER BY id ASC LIMIT 1
                    """,
                    (w1,),
                )
                t_corrupt_amt = cur.fetchone()[0]

                cur.execute(
                    """
                    SELECT id FROM transfers
                    WHERE type = 'PEER_TRANSFER' AND source_account_id = %s
                    ORDER BY id DESC LIMIT 1
                    """,
                    (w3,),
                )
                t_delete_credit = cur.fetchone()[0]

                # Temporarily disable ledger_entries triggers to simulate raw DB corruption
                cur.execute("ALTER TABLE ledger_entries DISABLE TRIGGER ALL")
                # 1. Change one entry's amount (debit on t_corrupt_amt: 1000 -> 1500)
                cur.execute(
                    """
                    UPDATE ledger_entries SET amount = 1500
                    WHERE transfer_id = %s AND direction = 'DEBIT'
                    """,
                    (t_corrupt_amt,),
                )
                # 2. Delete one credit (on t_delete_credit)
                cur.execute(
                    """
                    DELETE FROM ledger_entries
                    WHERE transfer_id = %s AND direction = 'CREDIT'
                    """,
                    (t_delete_credit,),
                )
                cur.execute("ALTER TABLE ledger_entries ENABLE TRIGGER ALL")

                # 3. Change one stored balance directly (on cash_in_id)
                cur.execute("UPDATE accounts SET balance = balance + 999 WHERE id = %s", (cash_in_id,))

        corrupt_report = run_reconciliation(conn)
        assert corrupt_report["status"] == "FAILED"

        issues = corrupt_report["issues"]
        transfer_balance_ids = {
            i["entity_id"] for i in issues if i["check_name"] == "TRANSFER_BALANCE"
        }
        stored_mismatch_ids = {
            i["entity_id"] for i in issues if i["check_name"] == "STORED_BALANCE_MISMATCH"
        }
        global_issues = [i for i in issues if i["check_name"] == "GLOBAL_BALANCE"]

        # Exact transfers reported: only the 2 corrupted transfers
        assert transfer_balance_ids == {t_corrupt_amt, t_delete_credit}
        # Exact accounts with stored-balance drift: w1 (modified debit), w4 (deleted credit), cash_in_id (modified stored balance)
        assert stored_mismatch_ids == {w1, w4, cash_in_id}
        # Global debits (changed +500) != global credits (deleted 1000)
        assert len(global_issues) == 1
        # No overdrafts or orphaned transfers/entries
        assert not any(
            i["check_name"] in ("USER_WALLET_OVERDRAFT", "ORPHANED_TRANSFER", "ORPHANED_ENTRY")
            for i in issues
        )

    with psycopg.connect(ADMIN_URL, autocommit=True) as admin_conn:
        with admin_conn.cursor() as cur:
            cur.execute(f"DROP DATABASE IF EXISTS {RECON_TEST_DB} WITH (FORCE)")
