"""Safe plain-English Statement Q&A service.

The LLM ONLY translates the user's question into one of 4 validated JSON intent schemas.
All data access uses parameterized SQL strictly scoped to `user_id`. The LLM never writes SQL.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Literal
import psycopg
from pydantic import BaseModel, Field, ValidationError, model_validator

from app.errors import AppError
from app.services.llm import get_llm_provider


UNSUPPORTED_MESSAGE = (
    "I can only answer these four kinds of questions about your statement: "
    "(1) total sent to a person in a date range, "
    "(2) total received in a date range, "
    "(3) largest transfer in a date range, and "
    "(4) number of transfers in a date range."
)


class StatementIntent(BaseModel):
    supported: Literal[True]
    type: Literal[1, 2, 3, 4]
    counterparty: str | None = Field(default=None, min_length=1, max_length=100)
    date_from: date = Field(alias="from")
    date_to: date = Field(alias="to")

    @model_validator(mode="after")
    def validate_semantics(self) -> "StatementIntent":
        if self.date_from > self.date_to:
            raise ValueError("'from' date must not be after 'to' date")
        if self.type == 1 and not (self.counterparty and self.counterparty.strip()):
            raise ValueError("type 1 requires a non-empty counterparty")
        return self


def answer_statement_question(
    conn: psycopg.Connection[Any],
    *,
    user_id: int,
    question: str,
    today: date | None = None,
) -> dict[str, Any]:
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM users WHERE id = %s", (user_id,))
        if cur.fetchone() is None:
            raise AppError(404, "USER_NOT_FOUND", f"User {user_id} not found")

    llm = get_llm_provider()
    ref_today = today or datetime.now(timezone.utc).date()
    raw_intent = llm.parse_statement_question(question=question, today=ref_today)

    if not isinstance(raw_intent, dict) or not raw_intent.get("supported"):
        return {
            "supported": False,
            "query_type": None,
            "answer": UNSUPPORTED_MESSAGE,
            "value_paise": None,
            "count": None,
            "transfer_ids": [],
        }

    try:
        intent = StatementIntent.model_validate(raw_intent)
    except ValidationError:
        return {
            "supported": False,
            "query_type": None,
            "answer": UNSUPPORTED_MESSAGE,
            "value_paise": None,
            "count": None,
            "transfer_ids": [],
        }

    start_ts = datetime.combine(intent.date_from, datetime.min.time(), tzinfo=timezone.utc)
    end_ts = datetime.combine(intent.date_to, datetime.max.time(), tzinfo=timezone.utc)

    with conn.cursor() as cur:
        if intent.type == 1:
            # Total sent to a person in a date range (strictly scoped to caller's accounts)
            pattern = f"%{intent.counterparty.strip()}%"
            cur.execute(
                """
                SELECT t.id, t.amount
                FROM transfers t
                JOIN accounts src ON src.id = t.source_account_id
                JOIN accounts dst ON dst.id = t.destination_account_id
                JOIN users dst_u ON dst_u.id = dst.user_id
                WHERE src.user_id = %s
                  AND t.status = 'COMPLETED'
                  AND t.created_at >= %s
                  AND t.created_at <= %s
                  AND dst_u.name ILIKE %s
                ORDER BY t.id ASC
                """,
                (user_id, start_ts, end_ts, pattern),
            )
            rows = cur.fetchall()
            transfer_ids = [int(r[0]) for r in rows]
            total = sum(int(r[1]) for r in rows)
            return {
                "supported": True,
                "query_type": 1,
                "answer": (
                    f"You sent {total} paise (Rs {total / 100:.2f}) to {intent.counterparty.strip()} "
                    f"between {intent.date_from} and {intent.date_to}."
                ),
                "value_paise": total,
                "count": len(transfer_ids),
                "transfer_ids": transfer_ids,
            }

        if intent.type == 2:
            # Total received in a date range (strictly scoped to caller's accounts)
            cur.execute(
                """
                SELECT t.id, t.amount
                FROM transfers t
                JOIN accounts dst ON dst.id = t.destination_account_id
                WHERE dst.user_id = %s
                  AND t.status = 'COMPLETED'
                  AND t.created_at >= %s
                  AND t.created_at <= %s
                ORDER BY t.id ASC
                """,
                (user_id, start_ts, end_ts),
            )
            rows = cur.fetchall()
            transfer_ids = [int(r[0]) for r in rows]
            total = sum(int(r[1]) for r in rows)
            return {
                "supported": True,
                "query_type": 2,
                "answer": (
                    f"You received {total} paise (Rs {total / 100:.2f}) "
                    f"between {intent.date_from} and {intent.date_to}."
                ),
                "value_paise": total,
                "count": len(transfer_ids),
                "transfer_ids": transfer_ids,
            }

        if intent.type == 3:
            # Largest transfer involving caller's accounts in date range
            cur.execute(
                """
                SELECT t.id, t.amount
                FROM transfers t
                JOIN accounts src ON src.id = t.source_account_id
                JOIN accounts dst ON dst.id = t.destination_account_id
                WHERE (src.user_id = %s OR dst.user_id = %s)
                  AND t.status = 'COMPLETED'
                  AND t.created_at >= %s
                  AND t.created_at <= %s
                ORDER BY t.amount DESC, t.id DESC
                LIMIT 1
                """,
                (user_id, user_id, start_ts, end_ts),
            )
            row = cur.fetchone()
            if row is None:
                return {
                    "supported": True,
                    "query_type": 3,
                    "answer": f"No completed transfers found between {intent.date_from} and {intent.date_to}.",
                    "value_paise": 0,
                    "count": 0,
                    "transfer_ids": [],
                }
            tid, largest = int(row[0]), int(row[1])
            return {
                "supported": True,
                "query_type": 3,
                "answer": (
                    f"Your largest transfer between {intent.date_from} and {intent.date_to} "
                    f"was {largest} paise (Rs {largest / 100:.2f})."
                ),
                "value_paise": largest,
                "count": 1,
                "transfer_ids": [tid],
            }

        # Type 4: Number of transfers involving caller's accounts in date range
        cur.execute(
            """
            SELECT t.id
            FROM transfers t
            JOIN accounts src ON src.id = t.source_account_id
            JOIN accounts dst ON dst.id = t.destination_account_id
            WHERE (src.user_id = %s OR dst.user_id = %s)
              AND t.status = 'COMPLETED'
              AND t.created_at >= %s
              AND t.created_at <= %s
            ORDER BY t.id ASC
            """,
            (user_id, user_id, start_ts, end_ts),
        )
        transfer_ids = [int(r[0]) for r in cur.fetchall()]
        return {
            "supported": True,
            "query_type": 4,
            "answer": (
                f"You had {len(transfer_ids)} completed transfer(s) "
                f"between {intent.date_from} and {intent.date_to}."
            ),
            "value_paise": None,
            "count": len(transfer_ids),
            "transfer_ids": transfer_ids,
        }
