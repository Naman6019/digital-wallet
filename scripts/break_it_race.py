"""Milestone 2 Step 2 — Break it first: unlocked read-check-update race demonstration."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
import uuid
import psycopg
from psycopg import errors

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://wallet:wallet_pass@localhost:5432/digital_wallet",
)


def main() -> None:
    suffix = uuid.uuid4().hex[:8]
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO users (name, email, phone, kyc_status) VALUES (%s, %s, %s, 'VERIFIED') RETURNING id",
                    (f"RaceA {suffix}", f"racea_{suffix}@example.com", f"+9191{suffix[:8]}"),
                )
                u1 = cur.fetchone()[0]
                cur.execute(
                    "INSERT INTO users (name, email, phone, kyc_status) VALUES (%s, %s, %s, 'VERIFIED') RETURNING id",
                    (f"RaceB {suffix}", f"raceb_{suffix}@example.com", f"+9192{suffix[:8]}"),
                )
                u2 = cur.fetchone()[0]
                cur.execute(
                    "INSERT INTO accounts (user_id, account_kind, wallet_type, label, balance) VALUES (%s, 'USER_WALLET', 'MAIN', 'A', 50000) RETURNING id",
                    (u1,),
                )
                src_id = cur.fetchone()[0]
                cur.execute(
                    "INSERT INTO accounts (user_id, account_kind, wallet_type, label, balance) VALUES (%s, 'USER_WALLET', 'MAIN', 'B', 0) RETURNING id",
                    (u2,),
                )
                dst_id = cur.fetchone()[0]

    def unsafe_transfer(_: int) -> str:
        try:
            with psycopg.connect(DATABASE_URL) as conn:
                with conn.transaction():
                    with conn.cursor() as cur:
                        # BUG: No FOR UPDATE lock! Reads stale balance under Read Committed.
                        cur.execute("SELECT balance FROM accounts WHERE id = %s", (src_id,))
                        bal = cur.fetchone()[0]
                        if bal < 1000:
                            return "insufficient"
                        # Non-atomic write based on stale read (lost update!)
                        cur.execute("UPDATE accounts SET balance = %s WHERE id = %s", (bal - 1000, src_id))
                        cur.execute("UPDATE accounts SET balance = balance + 1000 WHERE id = %s", (dst_id,))
                        return "ok"
        except errors.CheckViolation:
            return "db_overdraft_blocked"

    with ThreadPoolExecutor(max_workers=25) as ex:
        results = list(ex.map(unsafe_transfer, range(100)))

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT balance FROM accounts WHERE id = %s", (src_id,))
            final_src = cur.fetchone()[0]
            cur.execute("SELECT balance FROM accounts WHERE id = %s", (dst_id,))
            final_dst = cur.fetchone()[0]

    ok_count = results.count("ok")
    print(f"Unlocked 100 x Rs 10 transfers from Rs 500 wallet:")
    print(f"  Succeeded ('ok'): {ok_count} (expected 50!)")
    print(f"  Source final balance: {final_src} paise")
    print(f"  Dest final balance:   {final_dst} paise")
    print(f"  Lost-update discrepancy: src + dst = {final_src + final_dst} paise (should be 50000!)")


if __name__ == "__main__":
    main()
