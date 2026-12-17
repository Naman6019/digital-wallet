"""Core double-entry transfer engine with explicit transactions and ascending row locks.

Every money-moving function makes its SQL queries, transaction boundaries, and
SELECT ... FOR UPDATE lock ordering explicit.
"""

from __future__ import annotations

from typing import Any
import psycopg
from psycopg import errors

from app.errors import AppError


def _lock_accounts_ordered(cur: psycopg.Cursor[Any], account_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Lock all involved accounts in ascending account_id order to prevent deadlocks."""
    ordered_ids = sorted(set(account_ids))
    cur.execute(
        """
        SELECT id, user_id, account_kind, wallet_type, balance, status
        FROM accounts
        WHERE id = ANY(%s)
        ORDER BY id ASC
        FOR UPDATE
        """,
        (ordered_ids,),
    )
    rows = cur.fetchall()
    accounts: dict[int, dict[str, Any]] = {}
    for row in rows:
        accounts[row[0]] = {
            "id": row[0],
            "user_id": row[1],
            "account_kind": row[2],
            "wallet_type": row[3],
            "balance": row[4],
            "status": row[5],
        }
    return accounts


def _get_system_account_id(cur: psycopg.Cursor[Any], wallet_type: str) -> int:
    cur.execute(
        "SELECT id FROM accounts WHERE account_kind = 'SYSTEM' AND wallet_type = %s",
        (wallet_type,),
    )
    row = cur.fetchone()
    if row is None:
        raise AppError(500, "SYSTEM_ACCOUNT_MISSING", f"System account {wallet_type} is not configured")
    return int(row[0])


def _record_double_entry(
    cur: psycopg.Cursor[Any],
    *,
    transfer_type: str,
    status: str,
    amount: int,
    source_account_id: int,
    destination_account_id: int,
    parent_transfer_id: int | None,
    initiated_by_user_id: int | None,
    note: str | None,
    changed_by: str,
    reason: str | None = None,
) -> dict[str, Any]:
    """Insert transfer, status audit log, two balanced ledger entries, and update stored balances."""
    cur.execute(
        """
        INSERT INTO transfers (
            type, status, amount, currency,
            source_account_id, destination_account_id,
            parent_transfer_id, initiated_by_user_id, note
        )
        VALUES (%s, %s, %s, 'INR', %s, %s, %s, %s, %s)
        RETURNING id, type, status, amount, currency,
                  source_account_id, destination_account_id,
                  parent_transfer_id, initiated_by_user_id, note, created_at
        """,
        (
            transfer_type,
            status,
            amount,
            source_account_id,
            destination_account_id,
            parent_transfer_id,
            initiated_by_user_id,
            note,
        ),
    )
    t = cur.fetchone()
    transfer_id = int(t[0])

    cur.execute(
        """
        INSERT INTO transfer_status_logs (transfer_id, from_status, to_status, changed_by, reason)
        VALUES (%s, NULL, %s, %s, %s)
        """,
        (transfer_id, status, changed_by, reason),
    )

    if status == "COMPLETED":
        # Double-entry: debit source, credit destination
        cur.execute(
            """
            INSERT INTO ledger_entries (transfer_id, account_id, direction, amount)
            VALUES (%s, %s, 'DEBIT', %s), (%s, %s, 'CREDIT', %s)
            """,
            (transfer_id, source_account_id, amount, transfer_id, destination_account_id, amount),
        )
        # Update stored balances in ascending account_id order as well
        first_id, second_id = sorted([source_account_id, destination_account_id])
        deltas = {source_account_id: -amount, destination_account_id: amount}
        cur.execute("UPDATE accounts SET balance = balance + %s WHERE id = %s", (deltas[first_id], first_id))
        cur.execute("UPDATE accounts SET balance = balance + %s WHERE id = %s", (deltas[second_id], second_id))

    return {
        "id": t[0],
        "type": t[1],
        "status": t[2],
        "amount": t[3],
        "currency": t[4],
        "source_account_id": t[5],
        "destination_account_id": t[6],
        "parent_transfer_id": t[7],
        "initiated_by_user_id": t[8],
        "note": t[9],
        "created_at": t[10],
    }


def execute_topup(
    conn: psycopg.Connection[Any],
    *,
    wallet_id: int,
    amount: int,
    note: str | None = None,
) -> dict[str, Any]:
    """Top up a user wallet from the platform CASH_IN system account."""
    with conn.transaction():
        with conn.cursor() as cur:
            cash_in_id = _get_system_account_id(cur, "CASH_IN")
            if cash_in_id == wallet_id:
                raise AppError(422, "SAME_ACCOUNT", "Cannot top up a system account directly")

            locked = _lock_accounts_ordered(cur, [cash_in_id, wallet_id])
            wallet = locked.get(wallet_id)
            if wallet is None:
                raise AppError(404, "WALLET_NOT_FOUND", f"Wallet {wallet_id} not found")
            if wallet["account_kind"] != "USER_WALLET":
                raise AppError(422, "INVALID_ACCOUNT", "Top-up target must be a user wallet")
            if wallet["status"] != "ACTIVE":
                raise AppError(422, "WALLET_INACTIVE", f"Wallet {wallet_id} is {wallet['status']}")

            return _record_double_entry(
                cur,
                transfer_type="TOPUP",
                status="COMPLETED",
                amount=amount,
                source_account_id=cash_in_id,
                destination_account_id=wallet_id,
                parent_transfer_id=None,
                initiated_by_user_id=wallet["user_id"],
                note=note,
                changed_by=f"user:{wallet['user_id']}",
            )


def execute_peer_transfer(
    conn: psycopg.Connection[Any],
    *,
    from_wallet_id: int,
    to_wallet_id: int,
    amount: int,
    note: str | None = None,
) -> dict[str, Any]:
    """Move money between two user wallets using ascending SELECT ... FOR UPDATE locks."""
    if from_wallet_id == to_wallet_id:
        raise AppError(422, "SAME_ACCOUNT", "Source and destination wallets must differ")

    with conn.transaction():
        with conn.cursor() as cur:
            locked = _lock_accounts_ordered(cur, [from_wallet_id, to_wallet_id])
            src = locked.get(from_wallet_id)
            dst = locked.get(to_wallet_id)
            if src is None:
                raise AppError(404, "WALLET_NOT_FOUND", f"Source wallet {from_wallet_id} not found")
            if dst is None:
                raise AppError(404, "WALLET_NOT_FOUND", f"Destination wallet {to_wallet_id} not found")
            if src["account_kind"] != "USER_WALLET" or dst["account_kind"] != "USER_WALLET":
                raise AppError(422, "INVALID_ACCOUNT", "Peer transfers require user wallets")
            if src["status"] != "ACTIVE":
                raise AppError(422, "WALLET_INACTIVE", f"Source wallet {from_wallet_id} is {src['status']}")
            if dst["status"] != "ACTIVE":
                raise AppError(422, "WALLET_INACTIVE", f"Destination wallet {to_wallet_id} is {dst['status']}")

            if src["balance"] < amount:
                raise AppError(
                    422,
                    "INSUFFICIENT_FUNDS",
                    f"Wallet {from_wallet_id} has balance {src['balance']} paise, cannot send {amount} paise",
                )

            from app.services.risk import evaluate_peer_transfer_risk, record_risk_flags

            decision_status, triggered_rules = evaluate_peer_transfer_risk(
                cur,
                source_account_id=from_wallet_id,
                destination_account_id=to_wallet_id,
                amount=amount,
            )

            transfer = _record_double_entry(
                cur,
                transfer_type="PEER_TRANSFER",
                status=decision_status,
                amount=amount,
                source_account_id=from_wallet_id,
                destination_account_id=to_wallet_id,
                parent_transfer_id=None,
                initiated_by_user_id=src["user_id"],
                note=note,
                changed_by=f"user:{src['user_id']}",
                reason="Held by fraud rules" if decision_status == "HELD" else None,
            )
            if triggered_rules:
                record_risk_flags(cur, transfer_id=transfer["id"], triggered_rules=triggered_rules)
            return transfer


def execute_withdrawal(
    conn: psycopg.Connection[Any],
    *,
    wallet_id: int,
    amount: int,
    note: str | None = None,
) -> dict[str, Any]:
    """Withdraw money from a user wallet to the platform CASH_OUT system account."""
    with conn.transaction():
        with conn.cursor() as cur:
            cash_out_id = _get_system_account_id(cur, "CASH_OUT")
            locked = _lock_accounts_ordered(cur, [wallet_id, cash_out_id])
            wallet = locked.get(wallet_id)
            if wallet is None:
                raise AppError(404, "WALLET_NOT_FOUND", f"Wallet {wallet_id} not found")
            if wallet["account_kind"] != "USER_WALLET":
                raise AppError(422, "INVALID_ACCOUNT", "Withdrawal source must be a user wallet")
            if wallet["status"] != "ACTIVE":
                raise AppError(422, "WALLET_INACTIVE", f"Wallet {wallet_id} is {wallet['status']}")
            if wallet["balance"] < amount:
                raise AppError(
                    422,
                    "INSUFFICIENT_FUNDS",
                    f"Wallet {wallet_id} has balance {wallet['balance']} paise, cannot withdraw {amount} paise",
                )

            return _record_double_entry(
                cur,
                transfer_type="WITHDRAWAL",
                status="COMPLETED",
                amount=amount,
                source_account_id=wallet_id,
                destination_account_id=cash_out_id,
                parent_transfer_id=None,
                initiated_by_user_id=wallet["user_id"],
                note=note,
                changed_by=f"user:{wallet['user_id']}",
            )


def execute_reversal(
    conn: psycopg.Connection[Any],
    *,
    transfer_id: int,
    changed_by: str = "system",
    reason: str | None = None,
) -> dict[str, Any]:
    """Reverse a COMPLETED transfer by creating a new REVERSAL transfer pointing to it."""
    try:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, type, status, amount, source_account_id, destination_account_id, initiated_by_user_id
                    FROM transfers
                    WHERE id = %s
                    FOR UPDATE
                    """,
                    (transfer_id,),
                )
                orig = cur.fetchone()
                if orig is None:
                    raise AppError(404, "TRANSFER_NOT_FOUND", f"Transfer {transfer_id} not found")

                orig_id, orig_type, orig_status, amount, orig_src, orig_dst, initiator = orig
                if orig_type == "REVERSAL":
                    raise AppError(409, "CANNOT_REVERSE_REVERSAL", "Cannot reverse a reversal transfer")
                if orig_status == "REVERSED":
                    raise AppError(409, "ALREADY_REVERSED", f"Transfer {transfer_id} is already reversed")
                if orig_status != "COMPLETED":
                    raise AppError(
                        409,
                        "TRANSFER_NOT_REVERSIBLE",
                        f"Only COMPLETED transfers can be reversed (current status: {orig_status})",
                    )

                # Reversal debits original destination and credits original source
                locked = _lock_accounts_ordered(cur, [orig_dst, orig_src])
                rev_src = locked[orig_dst]
                if rev_src["account_kind"] == "USER_WALLET" and rev_src["balance"] < amount:
                    raise AppError(
                        422,
                        "INSUFFICIENT_FUNDS",
                        f"Account {orig_dst} lacks funds ({rev_src['balance']} paise) to reverse {amount} paise",
                    )

                cur.execute("UPDATE transfers SET status = 'REVERSED' WHERE id = %s", (orig_id,))
                cur.execute(
                    """
                    INSERT INTO transfer_status_logs (transfer_id, from_status, to_status, changed_by, reason)
                    VALUES (%s, 'COMPLETED', 'REVERSED', %s, %s)
                    """,
                    (orig_id, changed_by, reason or "Reversed by reversal transfer"),
                )

                return _record_double_entry(
                    cur,
                    transfer_type="REVERSAL",
                    status="COMPLETED",
                    amount=amount,
                    source_account_id=orig_dst,
                    destination_account_id=orig_src,
                    parent_transfer_id=orig_id,
                    initiated_by_user_id=initiator,
                    note=reason or f"Reversal of transfer {orig_id}",
                    changed_by=changed_by,
                    reason=reason,
                )
    except errors.UniqueViolation as exc:
        raise AppError(409, "ALREADY_REVERSED", f"Transfer {transfer_id} is already reversed") from exc
