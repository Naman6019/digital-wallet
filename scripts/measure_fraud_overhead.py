"""Measure per-transfer latency overhead added by in-transaction fraud rules.

Phase A runs with rules disabled; Phase B runs with rules enabled. Both phases
use 10 fresh source wallets making 5 peer transfers each (50 transfers), so the
velocity rule (6th outgoing transfer held) never fires during the measurement.
"""

from __future__ import annotations

import os
from pathlib import Path
import sys
import time
import uuid
import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.db.migrate import apply_migrations
from app.services.transfers import execute_peer_transfer, execute_topup


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://wallet:wallet_pass@localhost:5432/digital_wallet",
)


def _insert_user_and_wallet(cur, *, name: str, email: str, phone: str, label: str) -> int:
    cur.execute(
        "INSERT INTO users (name, email, phone, kyc_status) VALUES (%s, %s, %s, 'VERIFIED') RETURNING id",
        (name, email, phone),
    )
    user_id = int(cur.fetchone()[0])
    cur.execute(
        """
        INSERT INTO accounts (user_id, account_kind, wallet_type, label, balance)
        VALUES (%s, 'USER_WALLET', 'MAIN', %s, 0)
        RETURNING id
        """,
        (user_id, label),
    )
    return int(cur.fetchone()[0])


def _create_funded_pairs(
    conn: psycopg.Connection,
    *,
    prefix: str,
    tag: str,
    phone_prefix: str,
    count: int = 10,
) -> list[tuple[int, int]]:
    """Create `count` fresh (source, destination) wallet pairs and fund each source."""
    pairs: list[tuple[int, int]] = []
    with conn.transaction():
        with conn.cursor() as cur:
            for i in range(count):
                src = _insert_user_and_wallet(
                    cur,
                    name=f"{prefix}Src{i}",
                    email=f"{prefix.lower()}_src_{tag}_{i}@ex.com",
                    phone=f"{phone_prefix}{i:02d}{tag[:6]}",
                    label="Bench source",
                )
                dst = _insert_user_and_wallet(
                    cur,
                    name=f"{prefix}Dst{i}",
                    email=f"{prefix.lower()}_dst_{tag}_{i}@ex.com",
                    phone=f"{phone_prefix}{i + 50:02d}{tag[:6]}",
                    label="Bench destination",
                )
                pairs.append((src, dst))

    for src, _ in pairs:
        execute_topup(conn, wallet_id=src, amount=10000000, note="Overhead bench")

    return pairs


RISK_RULE_CODES = ("VELOCITY_COUNT_LIMIT", "AMOUNT_SPIKE", "NEW_PAYEE_LARGE_AMOUNT")


def _set_rules_enabled(conn: psycopg.Connection, enabled: bool) -> None:
    """Toggle only the three brief rules, leaving legacy rule rows untouched."""
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE risk_rules SET enabled = %s WHERE rule_code = ANY(%s)",
                (enabled, list(RISK_RULE_CODES)),
            )


def _run_phase(
    conn: psycopg.Connection,
    pairs: list[tuple[int, int]],
    *,
    label: str,
) -> float:
    """Run 5 peer transfers per source and return average milliseconds per transfer."""
    t0 = time.perf_counter()
    total = 0
    for src, dst in pairs:
        for _ in range(5):
            transfer = execute_peer_transfer(conn, from_wallet_id=src, to_wallet_id=dst, amount=100)
            assert transfer["status"] == "COMPLETED", (
                f"{label}: expected COMPLETED, got {transfer['status']} for transfer {transfer['id']}"
            )
            total += 1
    elapsed = time.perf_counter() - t0
    return elapsed * 1000 / total


def main() -> None:
    apply_migrations(DATABASE_URL)
    tag = uuid.uuid4().hex[:8]
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT rule_code, enabled FROM risk_rules WHERE rule_code = ANY(%s)",
                (list(RISK_RULE_CODES),),
            )
            original_enabled = {str(code): bool(enabled) for code, enabled in cur.fetchall()}

        no_rules_pairs = _create_funded_pairs(
            conn, prefix="NoRules", tag=tag, phone_prefix="+9194", count=10
        )
        with_rules_pairs = _create_funded_pairs(
            conn, prefix="WithRules", tag=tag, phone_prefix="+9195", count=10
        )
        warmup_pairs = _create_funded_pairs(
            conn, prefix="Warmup", tag=tag, phone_prefix="+9193", count=2
        )

        try:
            # Warm up connection/statement/plan caches so Phase A does not pay
            # a one-off cost that is unrelated to the fraud rules.
            _set_rules_enabled(conn, False)
            _run_phase(conn, [warmup_pairs[0]], label="warmup rules disabled")
            _set_rules_enabled(conn, True)
            _run_phase(conn, [warmup_pairs[1]], label="warmup rules enabled")

            _set_rules_enabled(conn, False)
            no_rules_ms = _run_phase(conn, no_rules_pairs, label="rules disabled")

            _set_rules_enabled(conn, True)
            with_rules_ms = _run_phase(conn, with_rules_pairs, label="rules enabled")
        finally:
            with conn.transaction():
                with conn.cursor() as cur:
                    for rule_code, enabled in original_enabled.items():
                        cur.execute(
                            "UPDATE risk_rules SET enabled = %s WHERE rule_code = %s",
                            (enabled, rule_code),
                        )

    print(f"Avg transfer without fraud rules: {no_rules_ms:.3f} ms")
    print(f"Avg transfer with fraud rules:    {with_rules_ms:.3f} ms")
    print(f"Fraud rules overhead per transfer: {with_rules_ms - no_rules_ms:.3f} ms")


if __name__ == "__main__":
    main()
