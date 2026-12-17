"""Nightly double-entry reconciliation engine.

Runs all 5 integrity checks inside a single REPEATABLE READ transaction guarded by
SELECT ... FOR UPDATE NOWAIT on job_locks('nightly_reconciliation').
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any
import psycopg
from psycopg import errors

from app.errors import AppError


def run_reconciliation(conn: psycopg.Connection[Any]) -> dict[str, Any]:
    """Execute all 5 ledger reconciliation checks in one REPEATABLE READ transaction.

    Raises AppError(409, 'JOB_ALREADY_RUNNING', ...) if another worker holds the lock.
    """
    started_at = datetime.now(timezone.utc)
    issues: list[dict[str, Any]] = []

    try:
        with conn.transaction():
            with conn.cursor() as cur:
                # Must be the first statement in the transaction.
                cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")

                # Single-runner lock: fail immediately if another run is active.
                cur.execute(
                    """
                    SELECT id
                    FROM job_locks
                    WHERE job_name = 'nightly_reconciliation'
                    FOR UPDATE NOWAIT
                    """
                )
                lock_row = cur.fetchone()
                if lock_row is None:
                    raise AppError(500, "JOB_LOCK_MISSING", "job_locks row 'nightly_reconciliation' is missing")

                cur.execute(
                    "UPDATE job_locks SET locked_at = %s WHERE id = %s",
                    (started_at, lock_row[0]),
                )

                # Snapshot counts for the run summary
                cur.execute("SELECT COUNT(*) FROM transfers")
                total_transfers = int(cur.fetchone()[0])
                cur.execute("SELECT COUNT(*) FROM ledger_entries")
                total_entries = int(cur.fetchone()[0])
                cur.execute("SELECT COUNT(*) FROM accounts")
                total_accounts = int(cur.fetchone()[0])

                # Check 1: Everything balances (sum of all debits == sum of all credits)
                cur.execute(
                    """
                    SELECT
                        COALESCE(SUM(CASE WHEN direction = 'DEBIT' THEN amount ELSE 0 END), 0),
                        COALESCE(SUM(CASE WHEN direction = 'CREDIT' THEN amount ELSE 0 END), 0)
                    FROM ledger_entries
                    """
                )
                total_debits, total_credits = cur.fetchone()
                if total_debits != total_credits:
                    issues.append(
                        {
                            "check_name": "GLOBAL_BALANCE",
                            "entity_type": "LEDGER",
                            "entity_id": None,
                            "expected": str(total_debits),
                            "actual": str(total_credits),
                            "details": {"total_debits": int(total_debits), "total_credits": int(total_credits)},
                        }
                    )

                # Check 2: Every transfer balances (GROUP BY ... HAVING)
                cur.execute(
                    """
                    SELECT
                        transfer_id,
                        COALESCE(SUM(CASE WHEN direction = 'DEBIT' THEN amount ELSE 0 END), 0) AS debits,
                        COALESCE(SUM(CASE WHEN direction = 'CREDIT' THEN amount ELSE 0 END), 0) AS credits
                    FROM ledger_entries
                    GROUP BY transfer_id
                    HAVING
                        COALESCE(SUM(CASE WHEN direction = 'DEBIT' THEN amount ELSE 0 END), 0)
                        <>
                        COALESCE(SUM(CASE WHEN direction = 'CREDIT' THEN amount ELSE 0 END), 0)
                    """
                )
                for transfer_id, debits, credits in cur.fetchall():
                    issues.append(
                        {
                            "check_name": "TRANSFER_BALANCE",
                            "entity_type": "TRANSFER",
                            "entity_id": int(transfer_id),
                            "expected": str(debits),
                            "actual": str(credits),
                            "details": {"debits": int(debits), "credits": int(credits)},
                        }
                    )

                # Check 3: Stored balances match computed ledger balances
                cur.execute(
                    """
                    WITH computed AS (
                        SELECT
                            account_id,
                            COALESCE(SUM(
                                CASE WHEN direction = 'CREDIT' THEN amount ELSE -amount END
                            ), 0) AS net_amount
                        FROM ledger_entries
                        GROUP BY account_id
                    )
                    SELECT
                        a.id,
                        COALESCE(c.net_amount, 0) AS expected_balance,
                        a.balance AS stored_balance
                    FROM accounts a
                    LEFT JOIN computed c ON c.account_id = a.id
                    WHERE a.balance <> COALESCE(c.net_amount, 0)
                    """
                )
                for account_id, expected_bal, stored_bal in cur.fetchall():
                    issues.append(
                        {
                            "check_name": "STORED_BALANCE_MISMATCH",
                            "entity_type": "ACCOUNT",
                            "entity_id": int(account_id),
                            "expected": str(expected_bal),
                            "actual": str(stored_bal),
                            "details": {"expected_balance": int(expected_bal), "stored_balance": int(stored_bal)},
                        }
                    )

                # Check 4: No user wallet overdrafts (computed balance < 0)
                cur.execute(
                    """
                    SELECT
                        a.id,
                        COALESCE(SUM(
                            CASE WHEN le.direction = 'CREDIT' THEN le.amount ELSE -le.amount END
                        ), 0) AS computed_balance
                    FROM accounts a
                    LEFT JOIN ledger_entries le ON le.account_id = a.id
                    WHERE a.account_kind = 'USER_WALLET'
                    GROUP BY a.id
                    HAVING COALESCE(SUM(
                        CASE WHEN le.direction = 'CREDIT' THEN le.amount ELSE -le.amount END
                    ), 0) < 0
                    """
                )
                for account_id, computed_bal in cur.fetchall():
                    issues.append(
                        {
                            "check_name": "USER_WALLET_OVERDRAFT",
                            "entity_type": "ACCOUNT",
                            "entity_id": int(account_id),
                            "expected": ">= 0",
                            "actual": str(computed_bal),
                            "details": {"computed_balance": int(computed_bal)},
                        }
                    )

                # Check 5a: Orphaned completed/reversed transfers (no ledger entries)
                cur.execute(
                    """
                    SELECT t.id
                    FROM transfers t
                    LEFT JOIN ledger_entries le ON le.transfer_id = t.id
                    WHERE t.status IN ('COMPLETED', 'REVERSED')
                    GROUP BY t.id
                    HAVING COUNT(le.id) = 0
                    """
                )
                for (transfer_id,) in cur.fetchall():
                    issues.append(
                        {
                            "check_name": "ORPHANED_TRANSFER",
                            "entity_type": "TRANSFER",
                            "entity_id": int(transfer_id),
                            "expected": ">= 2 entries",
                            "actual": "0 entries",
                            "details": None,
                        }
                    )

                # Check 5b: Orphaned ledger entries (no parent transfer)
                cur.execute(
                    """
                    SELECT le.id
                    FROM ledger_entries le
                    LEFT JOIN transfers t ON t.id = le.transfer_id
                    WHERE t.id IS NULL
                    """
                )
                for (entry_id,) in cur.fetchall():
                    issues.append(
                        {
                            "check_name": "ORPHANED_ENTRY",
                            "entity_type": "LEDGER_ENTRY",
                            "entity_id": int(entry_id),
                            "expected": "valid transfer_id",
                            "actual": "NULL",
                            "details": None,
                        }
                    )

                finished_at = datetime.now(timezone.utc)
                status = "PASSED" if len(issues) == 0 else "FAILED"
                summary = {
                    "total_debits": int(total_debits),
                    "total_credits": int(total_credits),
                    "issues_by_check": _count_by_check(issues),
                }

                cur.execute(
                    """
                    INSERT INTO reconciliation_runs (
                        started_at, finished_at, status,
                        total_transfers_checked, total_entries_checked,
                        total_accounts_checked, issues_found, summary
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                    RETURNING id
                    """,
                    (
                        started_at,
                        finished_at,
                        status,
                        total_transfers,
                        total_entries,
                        total_accounts,
                        len(issues),
                        json.dumps(summary),
                    ),
                )
                run_id = int(cur.fetchone()[0])

                for issue in issues:
                    cur.execute(
                        """
                        INSERT INTO reconciliation_issues (
                            run_id, check_name, entity_type, entity_id, expected, actual, details
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
                        """,
                        (
                            run_id,
                            issue["check_name"],
                            issue["entity_type"],
                            issue["entity_id"],
                            issue["expected"],
                            issue["actual"],
                            json.dumps(issue["details"]) if issue["details"] is not None else None,
                        ),
                    )

                return {
                    "run_id": run_id,
                    "started_at": started_at,
                    "finished_at": finished_at,
                    "status": status,
                    "total_transfers_checked": total_transfers,
                    "total_entries_checked": total_entries,
                    "total_accounts_checked": total_accounts,
                    "issues_found": len(issues),
                    "summary": summary,
                    "issues": issues,
                }
    except errors.LockNotAvailable as exc:
        raise AppError(409, "JOB_ALREADY_RUNNING", "Reconciliation job is already running") from exc


def cleanup_old_idempotency_keys(
    conn: psycopg.Connection[Any],
    hours: int = 24,
    stale_in_progress_minutes: int = 60,
) -> int:
    """Delete stale idempotency keys.

    Removes COMPLETED keys whose last update is older than `hours`, plus
    IN_PROGRESS keys abandoned for more than `stale_in_progress_minutes`
    (a crashed request would otherwise leave its key stuck forever).
    """
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                DELETE FROM idempotency_keys
                WHERE (status = 'COMPLETED'
                       AND updated_at < now() - make_interval(hours => %s))
                   OR (status = 'IN_PROGRESS'
                       AND updated_at < now() - make_interval(mins => %s))
                """,
                (hours, stale_in_progress_minutes),
            )
            return cur.rowcount


def _count_by_check(issues: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for issue in issues:
        name = issue["check_name"]
        counts[name] = counts.get(name, 0) + 1
    return counts
