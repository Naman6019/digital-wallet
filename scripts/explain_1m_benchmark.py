"""Seed 1,000,000 ledger entries in an isolated benchmark DB and run EXPLAIN ANALYZE."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.db.migrate import apply_migrations


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://wallet:wallet_pass@localhost:5432/digital_wallet",
)
ADMIN_URL = DATABASE_URL.rsplit("/", 1)[0] + "/postgres"
BENCH_DB = "digital_wallet_bench"
BENCH_URL = DATABASE_URL.rsplit("/", 1)[0] + f"/{BENCH_DB}"


def explain(cur: psycopg.Cursor, label: str, sql: str, params: tuple = ()) -> str:
    cur.execute(f"EXPLAIN (ANALYZE, BUFFERS) {sql}", params)
    plan = "\n".join(r[0] for r in cur.fetchall())
    print(f"\n=== {label} ===\n{plan}")
    return plan


def main() -> None:
    with psycopg.connect(ADMIN_URL, autocommit=True) as admin_conn:
        with admin_conn.cursor() as cur:
            cur.execute(f"DROP DATABASE IF EXISTS {BENCH_DB} WITH (FORCE)")
            cur.execute(f"CREATE DATABASE {BENCH_DB}")

    apply_migrations(BENCH_URL)

    with psycopg.connect(BENCH_URL) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                # Create 100 users and 100 wallets
                cur.execute(
                    """
                    INSERT INTO users (name, email, phone, kyc_status)
                    SELECT 'Bench' || g, 'b' || g || '@ex.com', '+91950000' || lpad(g::text, 4, '0'), 'VERIFIED'
                    FROM generate_series(1, 100) AS g
                    RETURNING id
                    """
                )
                u_ids = [r[0] for r in cur.fetchall()]
                cur.execute(
                    """
                    INSERT INTO accounts (user_id, account_kind, wallet_type, label, balance)
                    SELECT u_id, 'USER_WALLET', 'MAIN', 'Main', 100000000
                    FROM unnest(%s::bigint[]) AS u_id
                    RETURNING id
                    """,
                    (u_ids,),
                )
                w_ids = [r[0] for r in cur.fetchall()]
                w1, w2 = w_ids[0], w_ids[1]

                # Disable deferred constraint triggers during bulk synthetic load for speed
                cur.execute("ALTER TABLE transfers DISABLE TRIGGER ALL")
                cur.execute("ALTER TABLE ledger_entries DISABLE TRIGGER ALL")
                cur.execute(
                    """
                    WITH ins AS (
                        INSERT INTO transfers (type, status, amount, source_account_id, destination_account_id, created_at)
                        SELECT
                            'PEER_TRANSFER',
                            'COMPLETED',
                            100,
                            %s,
                            %s,
                            now() - (g || ' seconds')::interval
                        FROM generate_series(1, 500000) AS g
                        RETURNING id, source_account_id, destination_account_id, amount, created_at
                    )
                    INSERT INTO ledger_entries (transfer_id, account_id, direction, amount, created_at)
                    SELECT id, source_account_id, 'DEBIT', amount, created_at FROM ins
                    UNION ALL
                    SELECT id, destination_account_id, 'CREDIT', amount, created_at FROM ins
                    """,
                    (w1, w2),
                )
                cur.execute("ALTER TABLE transfers ENABLE TRIGGER ALL")
                cur.execute("ALTER TABLE ledger_entries ENABLE TRIGGER ALL")

        # Update planner statistics
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("ANALYZE")

            explain(
                cur,
                "Check 1: Global Balance (1M entries)",
                """
                SELECT
                    COALESCE(SUM(CASE WHEN direction = 'DEBIT' THEN amount ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN direction = 'CREDIT' THEN amount ELSE 0 END), 0)
                FROM ledger_entries
                """,
            )
            explain(
                cur,
                "Check 2: Per-Transfer Balance (500k transfers, 1M entries)",
                """
                SELECT transfer_id
                FROM ledger_entries
                GROUP BY transfer_id
                HAVING SUM(CASE WHEN direction = 'DEBIT' THEN amount ELSE 0 END)
                    <> SUM(CASE WHEN direction = 'CREDIT' THEN amount ELSE 0 END)
                """,
            )
            explain(
                cur,
                "Check 3: Stored Balance vs Computed (1M entries)",
                """
                WITH computed AS (
                    SELECT account_id, SUM(CASE WHEN direction = 'CREDIT' THEN amount ELSE -amount END) AS net
                    FROM ledger_entries
                    GROUP BY account_id
                )
                SELECT a.id FROM accounts a
                LEFT JOIN computed c ON c.account_id = a.id
                WHERE a.balance <> COALESCE(c.net, 0)
                """,
            )
            explain(
                cur,
                "Check 4: No User Wallet Overdrafts",
                """
                SELECT a.id
                FROM accounts a
                LEFT JOIN ledger_entries le ON le.account_id = a.id
                WHERE a.account_kind = 'USER_WALLET'
                GROUP BY a.id
                HAVING COALESCE(SUM(CASE WHEN le.direction = 'CREDIT' THEN le.amount ELSE -le.amount END), 0) < 0
                """,
            )
            explain(
                cur,
                "Check 5a: Orphaned Completed Transfers",
                """
                SELECT t.id
                FROM transfers t
                LEFT JOIN ledger_entries le ON le.transfer_id = t.id
                WHERE t.status IN ('COMPLETED', 'REVERSED')
                GROUP BY t.id
                HAVING COUNT(le.id) = 0
                """,
            )
            explain(
                cur,
                "Pagination: OFFSET 100000 (w1 has 500k entries)",
                """
                SELECT le.id, le.transfer_id, le.direction, le.amount, le.created_at
                FROM ledger_entries le
                WHERE le.account_id = %s
                ORDER BY le.created_at DESC, le.id DESC
                LIMIT 20 OFFSET 100000
                """,
                (w1,),
            )
            # Pick a cursor row around offset 100000
            cur.execute(
                """
                SELECT created_at, id FROM ledger_entries
                WHERE account_id = %s
                ORDER BY created_at DESC, id DESC
                LIMIT 1 OFFSET 100000
                """,
                (w1,),
            )
            c_ts, c_id = cur.fetchone()
            explain(
                cur,
                "Pagination: Keyset Cursor (created_at, id) at 100k depth",
                """
                SELECT le.id, le.transfer_id, le.direction, le.amount, le.created_at
                FROM ledger_entries le
                WHERE le.account_id = %s
                  AND (le.created_at, le.id) < (%s, %s)
                ORDER BY le.created_at DESC, le.id DESC
                LIMIT 20
                """,
                (w1, c_ts, c_id),
            )

    with psycopg.connect(ADMIN_URL, autocommit=True) as admin_conn:
        with admin_conn.cursor() as cur:
            cur.execute(f"DROP DATABASE IF EXISTS {BENCH_DB} WITH (FORCE)")


if __name__ == "__main__":
    main()
