"""Admin endpoints for reconciliation (and later risk review)."""

from __future__ import annotations

from typing import Literal
import uuid
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.db.pool import get_pool
from app.errors import AppError
from app.schemas import TransferResponse
from app.services.idempotency import require_idempotency_key, run_idempotent
from app.services.reconciliation import run_reconciliation
from app.services.risk import decide_held_transfer


class RiskDecisionRequest(BaseModel):
    decision: Literal["RELEASE", "REVERSE"]
    reason: str | None = Field(default=None, max_length=500)


router = APIRouter(prefix="/admin", tags=["admin"])


@router.post("/reconciliation/run", status_code=202)
def trigger_reconciliation(
    request: Request,
    idempotency_key: uuid.UUID = Depends(require_idempotency_key),
) -> JSONResponse:
    def _op(conn):
        report = run_reconciliation(conn)
        return 202, {
            "run_id": report["run_id"],
            "status": report["status"],
            "issues_found": report["issues_found"],
            "total_transfers_checked": report["total_transfers_checked"],
            "total_entries_checked": report["total_entries_checked"],
            "total_accounts_checked": report["total_accounts_checked"],
            "started_at": report["started_at"],
            "finished_at": report["finished_at"],
        }

    return run_idempotent(
        request=request,
        idempotency_key=idempotency_key,
        user_id=None,
        payload={},
        success_status=202,
        fn=_op,
    )


@router.get("/reconciliation/runs/{run_id}")
def get_reconciliation_run(run_id: int) -> dict:
    pool = get_pool()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, started_at, finished_at, status,
                       total_transfers_checked, total_entries_checked,
                       total_accounts_checked, issues_found, summary
                FROM reconciliation_runs
                WHERE id = %s
                """,
                (run_id,),
            )
            run = cur.fetchone()
            if run is None:
                raise AppError(404, "RECONCILIATION_RUN_NOT_FOUND", f"Reconciliation run {run_id} not found")

            cur.execute(
                """
                SELECT id, check_name, entity_type, entity_id, expected, actual, details, created_at
                FROM reconciliation_issues
                WHERE run_id = %s
                ORDER BY id ASC
                """,
                (run_id,),
            )
            issue_rows = cur.fetchall()

    return {
        "id": run[0],
        "started_at": run[1],
        "finished_at": run[2],
        "status": run[3],
        "total_transfers_checked": run[4],
        "total_entries_checked": run[5],
        "total_accounts_checked": run[6],
        "issues_found": run[7],
        "summary": run[8],
        "issues": [
            {
                "id": r[0],
                "check_name": r[1],
                "entity_type": r[2],
                "entity_id": r[3],
                "expected": r[4],
                "actual": r[5],
                "details": r[6],
                "created_at": r[7],
            }
            for r in issue_rows
        ],
    }


@router.get("/risk/queue")
def get_risk_queue() -> dict:
    """Return held and flagged transfers for admin review."""
    pool = get_pool()
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    rf.id,
                    rf.transfer_id,
                    t.status,
                    t.amount,
                    t.source_account_id,
                    t.destination_account_id,
                    t.note,
                    rf.action_taken,
                    rf.rule_snapshot,
                    rf.llm_explanation,
                    rf.llm_label,
                    rf.created_at
                FROM risk_flags rf
                JOIN transfers t ON t.id = rf.transfer_id
                WHERE rf.action_taken IN ('HELD', 'FLAGGED')
                ORDER BY rf.created_at DESC, rf.id DESC
                """
            )
            rows = cur.fetchall()

    return {
        "items": [
            {
                "flag_id": r[0],
                "transfer_id": r[1],
                "transfer_status": r[2],
                "amount": r[3],
                "source_account_id": r[4],
                "destination_account_id": r[5],
                "note": r[6],
                "action_taken": r[7],
                "rule": r[8],
                "llm_explanation": r[9],
                "llm_label": r[10],
                "created_at": r[11],
            }
            for r in rows
        ]
    }


@router.post("/risk/{transfer_id}/decision", response_model=TransferResponse)
def decide_risk_transfer(
    transfer_id: int,
    request: Request,
    payload: RiskDecisionRequest,
    idempotency_key: uuid.UUID = Depends(require_idempotency_key),
) -> JSONResponse:
    def _op(conn):
        result = decide_held_transfer(
            conn,
            transfer_id=transfer_id,
            decision=payload.decision,
            reviewed_by="admin:risk",
            reason=payload.reason,
        )
        return 200, TransferResponse(**result).model_dump()

    return run_idempotent(
        request=request,
        idempotency_key=idempotency_key,
        user_id=None,
        payload=payload.model_dump(),
        success_status=200,
        fn=_op,
    )
