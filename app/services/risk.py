"""Fraud evaluation inside transfer transactions, admin risk queue, and nightly LLM flag explanation."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any
import psycopg

from app.errors import AppError
from app.services.llm import get_llm_provider
from app.services.transfers import _lock_accounts_ordered


def evaluate_peer_transfer_risk(
    cur: psycopg.Cursor[Any],
    *,
    source_account_id: int,
    destination_account_id: int,
    amount: int,
) -> tuple[str, list[dict[str, Any]]]:
    """Evaluate enabled risk_rules inside the transfer transaction before commit.

    Implements the three brief rules with thresholds read from risk_rules:
    VELOCITY_COUNT_LIMIT (HOLD), AMOUNT_SPIKE (HOLD), and
    NEW_PAYEE_LARGE_AMOUNT (FLAG). Returns (decision_status, triggered_rules)
    where decision_status is 'HELD' or 'COMPLETED'.
    """
    cur.execute(
        """
        SELECT id, rule_code, name, action, threshold_value, window_seconds
        FROM risk_rules
        WHERE enabled = TRUE
        ORDER BY id ASC
        """
    )
    rules = cur.fetchall()
    triggered: list[dict[str, Any]] = []
    should_hold = False

    for rule_id, rule_code, name, action, threshold_value, window_seconds in rules:
        hit = False
        metric_value = amount
        details: dict[str, Any] = {}

        if rule_code == "VELOCITY_COUNT_LIMIT":
            win = window_seconds or 600
            # Index-only scan on idx_transfers_peer_source_created.
            cur.execute(
                """
                SELECT COUNT(*)
                FROM transfers
                WHERE source_account_id = %s
                  AND type = 'PEER_TRANSFER'
                  AND status IN ('COMPLETED', 'HELD', 'PENDING', 'REVERSED')
                  AND created_at >= now() - make_interval(secs => %s)
                """,
                (source_account_id, win),
            )
            prior_count = int(cur.fetchone()[0])
            metric_value = prior_count + 1
            details = {"prior_count": prior_count, "window_seconds": win}
            hit = metric_value > int(threshold_value)

        elif rule_code == "AMOUNT_SPIKE":
            win = window_seconds or 2592000
            # Index-only scan on idx_transfers_peer_source_created.
            cur.execute(
                """
                SELECT COUNT(*), COALESCE(SUM(amount), 0)
                FROM transfers
                WHERE source_account_id = %s
                  AND type = 'PEER_TRANSFER'
                  AND status = 'COMPLETED'
                  AND created_at >= now() - make_interval(secs => %s)
                """,
                (source_account_id, win),
            )
            prior_count, prior_sum = cur.fetchone()
            prior_count = int(prior_count)
            prior_sum = int(prior_sum)
            metric_value = amount
            details = {"prior_count": prior_count, "prior_sum": prior_sum, "window_seconds": win}
            if prior_count > 0:
                details["prior_average_paise"] = prior_sum // prior_count
                # Exact integer comparison: amount / prior_sum > threshold / prior_count.
                comparison_lhs = amount * prior_count
                comparison_rhs = int(threshold_value) * prior_sum
                details["comparison_lhs"] = comparison_lhs
                details["comparison_rhs"] = comparison_rhs
                hit = comparison_lhs > comparison_rhs

        elif rule_code == "NEW_PAYEE_LARGE_AMOUNT":
            # Index scan on idx_transfers_peer_source_dest.
            cur.execute(
                """
                SELECT COUNT(*)
                FROM transfers
                WHERE source_account_id = %s
                  AND destination_account_id = %s
                  AND type = 'PEER_TRANSFER'
                  AND status IN ('COMPLETED', 'HELD', 'PENDING', 'REVERSED')
                """,
                (source_account_id, destination_account_id),
            )
            prior_to_payee = int(cur.fetchone()[0])
            metric_value = amount
            details = {"prior_to_payee": prior_to_payee}
            hit = prior_to_payee == 0 and amount > int(threshold_value)

        # Unknown/legacy rule codes are ignored (no hit).

        if hit:
            if action == "HOLD":
                should_hold = True
            triggered.append(
                {
                    "rule_id": int(rule_id),
                    "rule_code": rule_code,
                    "name": name,
                    "action": action,
                    "threshold_value": int(threshold_value),
                    "window_seconds": window_seconds,
                    "observed_value": metric_value,
                    "details": details,
                }
            )

    return ("HELD" if should_hold else "COMPLETED"), triggered


def record_risk_flags(
    cur: psycopg.Cursor[Any],
    *,
    transfer_id: int,
    triggered_rules: list[dict[str, Any]],
) -> None:
    for rule in triggered_rules:
        action_taken = "HELD" if rule["action"] == "HOLD" else "FLAGGED"
        cur.execute(
            """
            INSERT INTO risk_flags (transfer_id, rule_id, action_taken, rule_snapshot)
            VALUES (%s, %s, %s, %s::jsonb)
            """,
            (transfer_id, rule["rule_id"], action_taken, json.dumps(rule)),
        )


def decide_held_transfer(
    conn: psycopg.Connection[Any],
    *,
    transfer_id: int,
    decision: str,
    reviewed_by: str = "admin:risk",
    reason: str | None = None,
) -> dict[str, Any]:
    """Release (complete and post ledger entries) or reverse/reject a HELD transfer."""
    decision_upper = decision.upper()
    if decision_upper not in ("RELEASE", "REVERSE"):
        raise AppError(422, "INVALID_DECISION", "Decision must be RELEASE or REVERSE")

    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, type, status, amount, currency,
                       source_account_id, destination_account_id,
                       parent_transfer_id, initiated_by_user_id, note, created_at
                FROM transfers
                WHERE id = %s
                FOR UPDATE
                """,
                (transfer_id,),
            )
            t = cur.fetchone()
            if t is None:
                raise AppError(404, "TRANSFER_NOT_FOUND", f"Transfer {transfer_id} not found")
            if t[2] != "HELD":
                raise AppError(409, "TRANSFER_NOT_HELD", f"Transfer {transfer_id} has status {t[2]}, expected HELD")

            amount = int(t[3])
            src_id = int(t[5])
            dst_id = int(t[6])
            now_ts = datetime.now(timezone.utc)

            if decision_upper == "RELEASE":
                locked = _lock_accounts_ordered(cur, [src_id, dst_id])
                src = locked[src_id]
                if src["account_kind"] == "USER_WALLET" and src["balance"] < amount:
                    raise AppError(
                        422,
                        "INSUFFICIENT_FUNDS",
                        f"Wallet {src_id} balance {src['balance']} is insufficient to release {amount}",
                    )

                new_status = "COMPLETED"
                flag_action = "RELEASED"
                cur.execute("UPDATE transfers SET status = 'COMPLETED' WHERE id = %s", (transfer_id,))
                cur.execute(
                    """
                    INSERT INTO transfer_status_logs (transfer_id, from_status, to_status, changed_by, reason)
                    VALUES (%s, 'HELD', 'COMPLETED', %s, %s)
                    """,
                    (transfer_id, reviewed_by, reason or "Released by risk review"),
                )
                cur.execute(
                    """
                    INSERT INTO ledger_entries (transfer_id, account_id, direction, amount)
                    VALUES (%s, %s, 'DEBIT', %s), (%s, %s, 'CREDIT', %s)
                    """,
                    (transfer_id, src_id, amount, transfer_id, dst_id, amount),
                )
                first_id, second_id = sorted([src_id, dst_id])
                deltas = {src_id: -amount, dst_id: amount}
                cur.execute("UPDATE accounts SET balance = balance + %s WHERE id = %s", (deltas[first_id], first_id))
                cur.execute("UPDATE accounts SET balance = balance + %s WHERE id = %s", (deltas[second_id], second_id))
            else:
                # No money ever moved for HELD transfer, so rejecting it cancels it cleanly.
                new_status = "REJECTED"
                flag_action = "REVERSED"
                cur.execute("UPDATE transfers SET status = 'REJECTED' WHERE id = %s", (transfer_id,))
                cur.execute(
                    """
                    INSERT INTO transfer_status_logs (transfer_id, from_status, to_status, changed_by, reason)
                    VALUES (%s, 'HELD', 'REJECTED', %s, %s)
                    """,
                    (transfer_id, reviewed_by, reason or "Reversed/rejected by risk review"),
                )

            cur.execute(
                """
                UPDATE risk_flags
                SET action_taken = %s, reviewed_by = %s, reviewed_at = %s
                WHERE transfer_id = %s
                """,
                (flag_action, reviewed_by, now_ts, transfer_id),
            )

            return {
                "id": t[0],
                "type": t[1],
                "status": new_status,
                "amount": amount,
                "currency": t[4],
                "source_account_id": src_id,
                "destination_account_id": dst_id,
                "parent_transfer_id": t[7],
                "initiated_by_user_id": t[8],
                "note": t[9],
                "created_at": t[10],
            }


def explain_unexplained_risk_flags(conn: psycopg.Connection[Any]) -> int:
    """Nightly batch step: ask LLM to explain each unexplained risk_flag with last 10 transfers."""
    llm = get_llm_provider()
    updated = 0

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT rf.id, rf.transfer_id, rf.rule_snapshot, t.source_account_id
            FROM risk_flags rf
            JOIN transfers t ON t.id = rf.transfer_id
            WHERE rf.llm_explanation IS NULL
            ORDER BY rf.created_at ASC
            """
        )
        pending = cur.fetchall()

    for flag_id, transfer_id, rule_snapshot, src_account_id in pending:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, type, status, amount, destination_account_id, note, created_at
                FROM transfers
                WHERE source_account_id = %s
                ORDER BY created_at DESC, id DESC
                LIMIT 10
                """,
                (src_account_id,),
            )
            recent = [
                {
                    "id": r[0],
                    "type": r[1],
                    "status": r[2],
                    "amount": r[3],
                    "destination_account_id": r[4],
                    "note": r[5],
                    "created_at": r[6].isoformat() if hasattr(r[6], "isoformat") else str(r[6]),
                }
                for r in cur.fetchall()
            ]

        result = llm.explain_risk_flag(rule=rule_snapshot, recent_transfers=recent)
        label = result["label"] if result["label"] in ("likely_ok", "review", "likely_fraud") else "review"

        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE risk_flags
                    SET llm_explanation = %s, llm_label = %s, explained_at = now()
                    WHERE id = %s
                    """,
                    (result["explanation"], label, flag_id),
                )
        updated += 1

    return updated
