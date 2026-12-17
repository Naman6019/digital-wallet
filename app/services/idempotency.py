"""Idempotency key enforcement and response caching backed by PostgreSQL."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Callable
import uuid

from fastapi import Header, Request
from fastapi.responses import JSONResponse
import psycopg

from app.db.pool import get_pool
from app.errors import AppError


def require_idempotency_key(
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> uuid.UUID:
    """Validate that Idempotency-Key header is present and a valid UUID."""
    if not idempotency_key:
        raise AppError(400, "MISSING_IDEMPOTENCY_KEY", "Idempotency-Key header is required")
    try:
        return uuid.UUID(idempotency_key)
    except ValueError as exc:
        raise AppError(400, "INVALID_IDEMPOTENCY_KEY", "Idempotency-Key header must be a valid UUID") from exc


def compute_request_hash(endpoint: str, payload: dict[str, Any] | None) -> str:
    """Compute deterministic SHA-256 hex digest of endpoint + canonical JSON body."""
    canonical = json.dumps(
        {"endpoint": endpoint, "body": payload or {}},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def run_idempotent(
    *,
    request: Request,
    idempotency_key: uuid.UUID,
    user_id: int | None,
    payload: dict[str, Any] | None,
    success_status: int,
    fn: Callable[[psycopg.Connection[Any]], tuple[int, dict[str, Any]]],
) -> JSONResponse:
    """Execute a POST operation idempotently.

    1. Claims (user_id, idempotency_key) as IN_PROGRESS using ON CONFLICT DO NOTHING.
    2. If already present:
       - different request_hash -> 422 IDEMPOTENCY_PAYLOAD_MISMATCH
       - IN_PROGRESS -> 409 IDEMPOTENCY_IN_PROGRESS
       - COMPLETED -> returns exact saved status code & JSON body
    3. Otherwise runs `fn(conn)`, stores response_code + response_body, and marks COMPLETED.
    """
    endpoint = request.url.path
    req_hash = compute_request_hash(endpoint, payload)
    key_str = str(idempotency_key)
    pool = get_pool()

    with pool.connection() as conn:
        # Phase 1: Claim the key atomically
        with conn.transaction():
            with conn.cursor() as cur:
                if user_id is not None:
                    cur.execute(
                        """
                        INSERT INTO idempotency_keys (
                            user_id, idempotency_key, endpoint, request_hash, status
                        )
                        VALUES (%s, %s, %s, %s, 'IN_PROGRESS')
                        ON CONFLICT (user_id, idempotency_key) DO NOTHING
                        RETURNING id
                        """,
                        (user_id, key_str, endpoint, req_hash),
                    )
                else:
                    cur.execute(
                        """
                        INSERT INTO idempotency_keys (
                            user_id, idempotency_key, endpoint, request_hash, status
                        )
                        VALUES (NULL, %s, %s, %s, 'IN_PROGRESS')
                        ON CONFLICT (idempotency_key) WHERE user_id IS NULL DO NOTHING
                        RETURNING id
                        """,
                        (key_str, endpoint, req_hash),
                    )
                claimed = cur.fetchone()

                if claimed is None:
                    if user_id is not None:
                        cur.execute(
                            """
                            SELECT request_hash, status, response_code, response_body
                            FROM idempotency_keys
                            WHERE user_id = %s AND idempotency_key = %s
                            """,
                            (user_id, key_str),
                        )
                    else:
                        cur.execute(
                            """
                            SELECT request_hash, status, response_code, response_body
                            FROM idempotency_keys
                            WHERE user_id IS NULL AND idempotency_key = %s
                            """,
                            (key_str,),
                        )
                    existing = cur.fetchone()
                    assert existing is not None
                    saved_hash, saved_status, saved_code, saved_body = existing

                    if saved_hash != req_hash:
                        raise AppError(
                            422,
                            "IDEMPOTENCY_PAYLOAD_MISMATCH",
                            "Idempotency-Key was already used with a different request payload",
                        )
                    if saved_status == "IN_PROGRESS":
                        raise AppError(
                            409,
                            "IDEMPOTENCY_IN_PROGRESS",
                            "A request with this Idempotency-Key is currently running; retry shortly",
                        )
                    return JSONResponse(status_code=int(saved_code or success_status), content=saved_body)

                key_row_id = int(claimed[0])

        # Phase 2: Execute business logic and persist final response
        try:
            status_code, body_dict = fn(conn)
            # Ensure JSON-serializable dict (e.g. datetimes -> isoformat)
            serialized_body = json.loads(json.dumps(body_dict, default=str))
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE idempotency_keys
                        SET status = 'COMPLETED', response_code = %s, response_body = %s::jsonb
                        WHERE id = %s
                        """,
                        (status_code, json.dumps(serialized_body), key_row_id),
                    )
            return JSONResponse(status_code=status_code, content=serialized_body)
        except AppError as exc:
            err_body = {
                "code": exc.code,
                "message": exc.message,
                "request_id": getattr(request.state, "request_id", "unknown"),
            }
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        UPDATE idempotency_keys
                        SET status = 'COMPLETED', response_code = %s, response_body = %s::jsonb
                        WHERE id = %s
                        """,
                        (exc.status_code, json.dumps(err_body), key_row_id),
                    )
            raise
        except Exception:
            # Unexpected 500: release the key so the client can safely retry
            with conn.transaction():
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM idempotency_keys WHERE id = %s", (key_row_id,))
            raise
