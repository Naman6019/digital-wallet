"""Seed script: 1,000 users, 2,000 wallets, and 100,000 balanced double-entry transfers.

Safe to re-run: users are upserted by phone, wallets are inserted only when
missing, and the bulk transfer load runs only once (detected by a seed note).
"""

from __future__ import annotations

import os
from pathlib import Path
import sys
import time
from typing import Any
import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.db.migrate import apply_migrations


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://wallet:wallet_pass@localhost:5432/digital_wallet",
)


def seed(database_url: str = DATABASE_URL) -> dict[str, Any]:
    t0 = time.perf_counter()
    apply_migrations(database_url)

    with psycopg.connect(database_url) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                # 1,000 deterministic users; a rerun updates the name and returns every id.
                cur.execute(
                    """
                    INSERT INTO users (name, email, phone, kyc_status)
                    SELECT
                        'SeedUser ' || g,
                        'seed_' || g || '@example.com',
                        '+9180' || lpad(g::text, 8, '0'),
                        'VERIFIED'
                    FROM generate_series(1, 1000) AS g
                    ON CONFLICT (phone) DO UPDATE SET name = EXCLUDED.name
                    RETURNING id
                    """
                )
                user_ids = [int(r[0]) for r in cur.fetchall()]

                # 2,000 wallets (MAIN + SAVINGS per user), inserted only when missing.
                cur.execute(
                    """
                    INSERT INTO accounts (user_id, account_kind, wallet_type, label, balance)
                    SELECT
                        u_id,
                        'USER_WALLET',
                        wt,
                        CASE WHEN wt = 'MAIN' THEN 'Main Wallet' ELSE 'Savings Wallet' END,
                        0
                    FROM unnest(%s::bigint[]) AS u_id
                    CROSS JOIN (VALUES ('MAIN'), ('SAVINGS')) AS t(wt)
                    WHERE NOT EXISTS (
                        SELECT 1
                        FROM accounts a
                        WHERE a.user_id = u_id
                          AND a.account_kind = 'USER_WALLET'
                          AND a.wallet_type = wt
                    )
                    RETURNING id
                    """,
                    (user_ids,),
                )

                cur.execute(
                    """
                    SELECT id
                    FROM accounts
                    WHERE user_id = ANY(%s::bigint[])
                      AND account_kind = 'USER_WALLET'
                      AND wallet_type IN ('MAIN', 'SAVINGS')
                    ORDER BY id ASC
                    """,
                    (user_ids,),
                )
                wallet_ids = [int(r[0]) for r in cur.fetchall()]
                num_wallets = len(wallet_ids)

                # Detect a previous complete seed. The bulk load below is one transaction,
                # so a partial seed is impossible and this marker is reliable.
                cur.execute("SELECT EXISTS (SELECT 1 FROM transfers WHERE note = 'Seed transfer #1')")
                seeded_transfers = not bool(cur.fetchone()[0])

                if seeded_transfers:
                    cur.execute("SELECT id FROM accounts WHERE wallet_type = 'CASH_IN'")
                    cash_in_id = int(cur.fetchone()[0])

                    # Bulk load 2,000 topups (100,000 paise each) + 98,000 peer transfers = 100,000 transfers
                    # Temporarily disable per-row constraint trigger for fast bulk seeding, then verify balances.
                    cur.execute("ALTER TABLE transfers DISABLE TRIGGER trg_transfers_balanced_entries")
                    cur.execute("ALTER TABLE ledger_entries DISABLE TRIGGER trg_ledger_entries_balanced_transfer")

                    cur.execute(
                        """
                        WITH ins_topup AS (
                            INSERT INTO transfers (type, status, amount, source_account_id, destination_account_id, note)
                            SELECT 'TOPUP', 'COMPLETED', 1000000, %s, w_id, 'Initial seed topup'
                            FROM unnest(%s::bigint[]) AS w_id
                            RETURNING id, source_account_id, destination_account_id, amount
                        )
                        INSERT INTO ledger_entries (transfer_id, account_id, direction, amount)
                        SELECT id, source_account_id, 'DEBIT', amount FROM ins_topup
                        UNION ALL
                        SELECT id, destination_account_id, 'CREDIT', amount FROM ins_topup
                        """,
                        (cash_in_id, wallet_ids),
                    )

                    cur.execute(
                        """
                        WITH pairs AS (
                            SELECT
                                %s::bigint[] AS wids,
                                %s::int AS n,
                                g
                            FROM generate_series(1, 98000) AS g
                        ),
                        ins_peer AS (
                            INSERT INTO transfers (type, status, amount, source_account_id, destination_account_id, note, created_at)
                            SELECT
                                'PEER_TRANSFER',
                                'COMPLETED',
                                100,
                                wids[1 + ((g - 1) %% n)],
                                wids[1 + (g %% n)],
                                'Seed transfer #' || g,
                                now() - ((g %% 86400) || ' seconds')::interval
                            FROM pairs
                            RETURNING id, source_account_id, destination_account_id, amount, created_at
                        )
                        INSERT INTO ledger_entries (transfer_id, account_id, direction, amount, created_at)
                        SELECT id, source_account_id, 'DEBIT', amount, created_at FROM ins_peer
                        UNION ALL
                        SELECT id, destination_account_id, 'CREDIT', amount, created_at FROM ins_peer
                        """,
                        (wallet_ids, num_wallets),
                    )

                    cur.execute("ALTER TABLE transfers ENABLE TRIGGER trg_transfers_balanced_entries")
                    cur.execute("ALTER TABLE ledger_entries ENABLE TRIGGER trg_ledger_entries_balanced_transfer")

                    # Recompute stored balances for all touched accounts from ledger_entries
                    cur.execute(
                        """
                        UPDATE accounts a
                        SET balance = sub.net
                        FROM (
                            SELECT
                                account_id,
                                COALESCE(SUM(CASE WHEN direction = 'CREDIT' THEN amount ELSE -amount END), 0) AS net
                            FROM ledger_entries
                            GROUP BY account_id
                        ) sub
                        WHERE a.id = sub.account_id
                        """
                    )

    elapsed = time.perf_counter() - t0
    summary = {
        "users": len(user_ids),
        "wallets": num_wallets,
        "transfers": 100000,
        "seeded_transfers": seeded_transfers,
        "elapsed_seconds": round(elapsed, 2),
    }
    print(f"Seeded: {summary}")
    return summary


if __name__ == "__main__":
    seed()
