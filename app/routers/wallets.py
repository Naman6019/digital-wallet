"""Wallet balance and statement endpoints."""

from __future__ import annotations

import base64
from datetime import datetime
from fastapi import APIRouter, Query

from app.db.pool import get_pool
from app.errors import AppError
from app.schemas import BalanceResponse, StatementEntry, StatementResponse


router = APIRouter(tags=["wallets"])


@router.get("/wallets/{wallet_id}/balance", response_model=BalanceResponse)
def get_balance(wallet_id: int) -> BalanceResponse:
    pool = get_pool()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, user_id, currency, balance, status, account_kind
                FROM accounts
                WHERE id = %s
                """,
                (wallet_id,),
            )
            row = cur.fetchone()
            if row is None or row[5] != "USER_WALLET":
                raise AppError(404, "WALLET_NOT_FOUND", f"Wallet {wallet_id} not found")

    return BalanceResponse(
        wallet_id=row[0],
        user_id=row[1],
        currency=row[2],
        balance=row[3],
        status=row[4],
    )


@router.get("/wallets/{wallet_id}/statement", response_model=StatementResponse)
def get_statement(
    wallet_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    cursor: str | None = Query(default=None),
) -> StatementResponse:
    pool = get_pool()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, account_kind FROM accounts WHERE id = %s", (wallet_id,))
            acct = cur.fetchone()
            if acct is None or acct[1] != "USER_WALLET":
                raise AppError(404, "WALLET_NOT_FOUND", f"Wallet {wallet_id} not found")

            if cursor:
                try:
                    raw_cursor = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
                    ts_str, id_str = raw_cursor.split("|", 1)
                    cursor_ts = datetime.fromisoformat(ts_str)
                    cursor_id = int(id_str)
                except Exception as exc:
                    raise AppError(422, "INVALID_CURSOR", "Invalid pagination cursor") from exc

                cur.execute(
                    """
                    SELECT
                        le.id,
                        le.transfer_id,
                        t.type,
                        t.status,
                        le.direction,
                        le.amount,
                        t.note,
                        le.created_at
                    FROM ledger_entries le
                    JOIN transfers t ON t.id = le.transfer_id
                    WHERE le.account_id = %s
                      AND (le.created_at, le.id) < (%s, %s)
                    ORDER BY le.created_at DESC, le.id DESC
                    LIMIT %s
                    """,
                    (wallet_id, cursor_ts, cursor_id, limit),
                )
            else:
                cur.execute(
                    """
                    SELECT
                        le.id,
                        le.transfer_id,
                        t.type,
                        t.status,
                        le.direction,
                        le.amount,
                        t.note,
                        le.created_at
                    FROM ledger_entries le
                    JOIN transfers t ON t.id = le.transfer_id
                    WHERE le.account_id = %s
                    ORDER BY le.created_at DESC, le.id DESC
                    LIMIT %s OFFSET %s
                    """,
                    (wallet_id, limit, offset),
                )
            rows = cur.fetchall()

    items = [
        StatementEntry(
            entry_id=r[0],
            transfer_id=r[1],
            transfer_type=r[2],
            transfer_status=r[3],
            direction=r[4],
            amount=r[5],
            note=r[6],
            created_at=r[7],
        )
        for r in rows
    ]
    next_cursor = (
        base64.urlsafe_b64encode(f"{items[-1].created_at.isoformat()}|{items[-1].entry_id}".encode("utf-8")).decode("ascii")
        if len(items) == limit
        else None
    )
    return StatementResponse(
        wallet_id=wallet_id,
        items=items,
        limit=limit,
        offset=offset,
        next_cursor=next_cursor,
    )
