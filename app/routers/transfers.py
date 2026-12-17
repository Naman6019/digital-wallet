"""Transfer endpoints with mandatory Idempotency-Key enforcement."""

from __future__ import annotations

import uuid
from fastapi import APIRouter, Body, Depends, Request
from fastapi.responses import JSONResponse

from app.db.pool import get_pool
from app.errors import AppError
from app.schemas import (
    LedgerEntryItem,
    PeerTransferRequest,
    ReverseTransferRequest,
    StatusLogItem,
    TopupRequest,
    TransferDetailResponse,
    TransferResponse,
    WithdrawRequest,
)
from app.services.idempotency import require_idempotency_key, run_idempotent
from app.services.transfers import (
    execute_peer_transfer,
    execute_reversal,
    execute_topup,
    execute_withdrawal,
)


router = APIRouter(tags=["transfers"])


def _lookup_wallet_owner(wallet_id: int) -> int | None:
    pool = get_pool()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT user_id FROM accounts WHERE id = %s", (wallet_id,))
            row = cur.fetchone()
            return int(row[0]) if row and row[0] is not None else None


def _lookup_transfer_owner(transfer_id: int) -> int | None:
    pool = get_pool()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT initiated_by_user_id FROM transfers WHERE id = %s", (transfer_id,))
            row = cur.fetchone()
            return int(row[0]) if row and row[0] is not None else None


@router.post("/transfers/topup", response_model=TransferResponse, status_code=201)
def topup_wallet(
    request: Request,
    payload: TopupRequest,
    idempotency_key: uuid.UUID = Depends(require_idempotency_key),
) -> JSONResponse:
    owner_id = _lookup_wallet_owner(payload.wallet_id)

    def _op(conn):
        result = execute_topup(conn, wallet_id=payload.wallet_id, amount=payload.amount, note=payload.note)
        return 201, TransferResponse(**result).model_dump()

    return run_idempotent(
        request=request,
        idempotency_key=idempotency_key,
        user_id=owner_id,
        payload=payload.model_dump(),
        success_status=201,
        fn=_op,
    )


@router.post("/transfers", response_model=TransferResponse, status_code=201)
def create_peer_transfer(
    request: Request,
    payload: PeerTransferRequest,
    idempotency_key: uuid.UUID = Depends(require_idempotency_key),
) -> JSONResponse:
    owner_id = _lookup_wallet_owner(payload.from_wallet_id)

    def _op(conn):
        result = execute_peer_transfer(
            conn,
            from_wallet_id=payload.from_wallet_id,
            to_wallet_id=payload.to_wallet_id,
            amount=payload.amount,
            note=payload.note,
        )
        status_code = 202 if result["status"] == "HELD" else 201
        return status_code, TransferResponse(**result).model_dump()

    return run_idempotent(
        request=request,
        idempotency_key=idempotency_key,
        user_id=owner_id,
        payload=payload.model_dump(),
        success_status=201,
        fn=_op,
    )


@router.post("/transfers/withdraw", response_model=TransferResponse, status_code=201)
def withdraw_wallet(
    request: Request,
    payload: WithdrawRequest,
    idempotency_key: uuid.UUID = Depends(require_idempotency_key),
) -> JSONResponse:
    owner_id = _lookup_wallet_owner(payload.wallet_id)

    def _op(conn):
        result = execute_withdrawal(conn, wallet_id=payload.wallet_id, amount=payload.amount, note=payload.note)
        return 201, TransferResponse(**result).model_dump()

    return run_idempotent(
        request=request,
        idempotency_key=idempotency_key,
        user_id=owner_id,
        payload=payload.model_dump(),
        success_status=201,
        fn=_op,
    )


@router.post("/transfers/{transfer_id}/reverse", response_model=TransferResponse, status_code=201)
def reverse_transfer(
    transfer_id: int,
    request: Request,
    payload: ReverseTransferRequest | None = Body(default=None),
    idempotency_key: uuid.UUID = Depends(require_idempotency_key),
) -> JSONResponse:
    owner_id = _lookup_transfer_owner(transfer_id)
    reason = payload.reason if payload else None

    def _op(conn):
        result = execute_reversal(conn, transfer_id=transfer_id, changed_by="api", reason=reason)
        return 201, TransferResponse(**result).model_dump()

    return run_idempotent(
        request=request,
        idempotency_key=idempotency_key,
        user_id=owner_id,
        payload=payload.model_dump() if payload else {},
        success_status=201,
        fn=_op,
    )


@router.get("/transfers/{transfer_id}", response_model=TransferDetailResponse)
def get_transfer(transfer_id: int) -> TransferDetailResponse:
    pool = get_pool()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, type, status, amount, currency,
                       source_account_id, destination_account_id,
                       parent_transfer_id, initiated_by_user_id, note, created_at
                FROM transfers
                WHERE id = %s
                """,
                (transfer_id,),
            )
            t = cur.fetchone()
            if t is None:
                raise AppError(404, "TRANSFER_NOT_FOUND", f"Transfer {transfer_id} not found")

            cur.execute(
                """
                SELECT id, transfer_id, account_id, direction, amount, created_at
                FROM ledger_entries
                WHERE transfer_id = %s
                ORDER BY id ASC
                """,
                (transfer_id,),
            )
            entry_rows = cur.fetchall()

            cur.execute(
                """
                SELECT id, transfer_id, from_status, to_status, changed_by, reason, changed_at
                FROM transfer_status_logs
                WHERE transfer_id = %s
                ORDER BY changed_at ASC, id ASC
                """,
                (transfer_id,),
            )
            log_rows = cur.fetchall()

    return TransferDetailResponse(
        transfer=TransferResponse(
            id=t[0],
            type=t[1],
            status=t[2],
            amount=t[3],
            currency=t[4],
            source_account_id=t[5],
            destination_account_id=t[6],
            parent_transfer_id=t[7],
            initiated_by_user_id=t[8],
            note=t[9],
            created_at=t[10],
        ),
        entries=[
            LedgerEntryItem(
                id=r[0], transfer_id=r[1], account_id=r[2], direction=r[3], amount=r[4], created_at=r[5]
            )
            for r in entry_rows
        ],
        status_history=[
            StatusLogItem(
                id=r[0],
                transfer_id=r[1],
                from_status=r[2],
                to_status=r[3],
                changed_by=r[4],
                reason=r[5],
                changed_at=r[6],
            )
            for r in log_rows
        ],
    )
