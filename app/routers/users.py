"""User and wallet onboarding endpoints."""

from __future__ import annotations

import uuid
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from psycopg import errors

from app.db.pool import get_pool
from app.errors import AppError
from app.schemas import (
    CreateUserRequest,
    CreateWalletRequest,
    StatementAskRequest,
    StatementAskResponse,
    UserResponse,
    WalletResponse,
)
from app.services.idempotency import require_idempotency_key, run_idempotent
from app.services.statement_qa import answer_statement_question


router = APIRouter(tags=["users"])


@router.post("/users", response_model=UserResponse, status_code=201)
def create_user(
    request: Request,
    payload: CreateUserRequest,
    idempotency_key: uuid.UUID = Depends(require_idempotency_key),
) -> JSONResponse:
    def _op(conn):
        try:
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO users (name, email, phone, kyc_status)
                        VALUES (%s, %s, %s, %s)
                        RETURNING id, name, email, phone, kyc_status, created_at
                        """,
                        (payload.name.strip(), payload.email.strip(), payload.phone.strip(), payload.kyc_status),
                    )
                    row = cur.fetchone()
        except errors.UniqueViolation as exc:
            raise AppError(409, "USER_ALREADY_EXISTS", "A user with that email or phone already exists") from exc

        return 201, UserResponse(
            id=row[0],
            name=row[1],
            email=row[2],
            phone=row[3],
            kyc_status=row[4],
            created_at=row[5],
        ).model_dump()

    return run_idempotent(
        request=request,
        idempotency_key=idempotency_key,
        user_id=None,
        payload=payload.model_dump(),
        success_status=201,
        fn=_op,
    )


@router.post("/users/{user_id}/wallets", response_model=WalletResponse, status_code=201)
def open_wallet(
    user_id: int,
    request: Request,
    payload: CreateWalletRequest,
    idempotency_key: uuid.UUID = Depends(require_idempotency_key),
) -> JSONResponse:
    pool = get_pool()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE id = %s", (user_id,))
            if cur.fetchone() is None:
                raise AppError(404, "USER_NOT_FOUND", f"User {user_id} not found")

    def _op(conn):
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO accounts (user_id, account_kind, wallet_type, label, currency, balance, status)
                    VALUES (%s, 'USER_WALLET', %s, %s, 'INR', 0, 'ACTIVE')
                    RETURNING id, user_id, account_kind, wallet_type, label, currency, balance, status, created_at
                    """,
                    (user_id, payload.wallet_type, payload.label.strip()),
                )
                row = cur.fetchone()

        return 201, WalletResponse(
            id=row[0],
            user_id=row[1],
            account_kind=row[2],
            wallet_type=row[3],
            label=row[4],
            currency=row[5],
            balance=row[6],
            status=row[7],
            created_at=row[8],
        ).model_dump()

    return run_idempotent(
        request=request,
        idempotency_key=idempotency_key,
        user_id=user_id,
        payload=payload.model_dump(),
        success_status=201,
        fn=_op,
    )


@router.post("/users/{user_id}/statement/ask", response_model=StatementAskResponse)
def ask_statement(
    user_id: int,
    request: Request,
    payload: StatementAskRequest,
    idempotency_key: uuid.UUID = Depends(require_idempotency_key),
) -> JSONResponse:
    pool = get_pool()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM users WHERE id = %s", (user_id,))
            if cur.fetchone() is None:
                raise AppError(404, "USER_NOT_FOUND", f"User {user_id} not found")

    def _op(conn):
        res = answer_statement_question(conn, user_id=user_id, question=payload.question)
        return 200, StatementAskResponse(**res).model_dump()

    return run_idempotent(
        request=request,
        idempotency_key=idempotency_key,
        user_id=user_id,
        payload=payload.model_dump(),
        success_status=200,
        fn=_op,
    )
