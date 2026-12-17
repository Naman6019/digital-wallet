"""Milestone 2 acceptance tests: transfers, error format, deadlock avoidance, and 20x stampede."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
import socket
import threading
import time
import uuid

import httpx
import psycopg
import pytest
import uvicorn

from app.db.migrate import apply_migrations
from app.main import app


DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://wallet:wallet_pass@localhost:5432/digital_wallet",
)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def api_base_url():
    apply_migrations(DATABASE_URL)
    # Disable risk_rules during Milestone 2 pure concurrency stampede tests
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("UPDATE risk_rules SET enabled = FALSE")

    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 10.0
    while time.time() < deadline:
        try:
            r = httpx.get(f"{base_url}/health", timeout=1.0)
            if r.status_code == 200:
                break
        except Exception:
            time.sleep(0.1)
    else:
        raise RuntimeError("Uvicorn test server failed to start")

    try:
        yield base_url
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        with psycopg.connect(DATABASE_URL) as conn:
            with conn.transaction():
                with conn.cursor() as cur:
                    # Restore only the three brief rules; legacy rules stay disabled.
                    cur.execute(
                        """
                        UPDATE risk_rules SET enabled = TRUE
                        WHERE rule_code IN ('VELOCITY_COUNT_LIMIT', 'AMOUNT_SPIKE', 'NEW_PAYEE_LARGE_AMOUNT')
                        """
                    )


def _ikey() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


def _create_user_and_wallet(client: httpx.Client, name_prefix: str) -> tuple[int, int]:
    tag = uuid.uuid4().hex[:8]
    u = client.post(
        "/users",
        headers=_ikey(),
        json={
            "name": f"{name_prefix} {tag}",
            "email": f"{name_prefix.lower()}_{tag}@example.com",
            "phone": f"+9198{tag}",
        },
    )
    assert u.status_code == 201, u.text
    user_id = u.json()["id"]

    w = client.post(
        f"/users/{user_id}/wallets",
        headers=_ikey(),
        json={"wallet_type": "MAIN", "label": "Main Wallet"},
    )
    assert w.status_code == 201, w.text
    return user_id, w.json()["id"]


def test_transfer_lifecycle_and_error_shape(api_base_url: str):
    with httpx.Client(base_url=api_base_url, timeout=10.0) as client:
        _, w1 = _create_user_and_wallet(client, "Asha")
        _, w2 = _create_user_and_wallet(client, "Rahul")

        topup = client.post(
            "/transfers/topup",
            headers=_ikey(),
            json={"wallet_id": w1, "amount": 50000, "note": "Initial topup"},
        )
        assert topup.status_code == 201
        assert client.get(f"/wallets/{w1}/balance").json()["balance"] == 50000

        xfer = client.post(
            "/transfers",
            headers=_ikey(),
            json={"from_wallet_id": w1, "to_wallet_id": w2, "amount": 20000, "note": "Lunch"},
        )
        assert xfer.status_code == 201
        xfer_id = xfer.json()["id"]

        assert client.get(f"/wallets/{w1}/balance").json()["balance"] == 30000
        assert client.get(f"/wallets/{w2}/balance").json()["balance"] == 20000

        # Insufficient funds returns standard error shape
        over = client.post(
            "/transfers",
            headers=_ikey(),
            json={"from_wallet_id": w1, "to_wallet_id": w2, "amount": 999999},
        )
        assert over.status_code == 422
        err = over.json()
        assert err["code"] == "INSUFFICIENT_FUNDS"
        assert "request_id" in err and err["request_id"]

        # Withdraw
        wd = client.post("/transfers/withdraw", headers=_ikey(), json={"wallet_id": w2, "amount": 5000})
        assert wd.status_code == 201
        assert client.get(f"/wallets/{w2}/balance").json()["balance"] == 15000

        # Statement newest first
        stmt = client.get(f"/wallets/{w1}/statement?limit=10&offset=0").json()
        assert len(stmt["items"]) == 2
        assert stmt["items"][0]["direction"] == "DEBIT"
        assert stmt["items"][1]["direction"] == "CREDIT"

        # Reverse original transfer (w2 still has 15000 < 20000 -> fails cleanly, top up w2 then reverse)
        rev_fail = client.post(f"/transfers/{xfer_id}/reverse", headers=_ikey(), json={"reason": "refund"})
        assert rev_fail.status_code == 422
        assert client.post("/transfers/topup", headers=_ikey(), json={"wallet_id": w2, "amount": 10000}).status_code == 201

        rev_ok = client.post(f"/transfers/{xfer_id}/reverse", headers=_ikey(), json={"reason": "refund"})
        assert rev_ok.status_code == 201
        assert rev_ok.json()["parent_transfer_id"] == xfer_id

        # Second reversal must be rejected with 409
        rev_dup = client.post(f"/transfers/{xfer_id}/reverse", headers=_ikey(), json={"reason": "dup"})
        assert rev_dup.status_code == 409

        # Transfer detail includes entries and status history
        detail = client.get(f"/transfers/{xfer_id}").json()
        assert detail["transfer"]["status"] == "REVERSED"
        assert len(detail["entries"]) == 2
        assert len(detail["status_history"]) == 2


def test_bidirectional_transfers_no_deadlock(api_base_url: str):
    with httpx.Client(base_url=api_base_url, timeout=10.0) as client:
        _, w1 = _create_user_and_wallet(client, "BidA")
        _, w2 = _create_user_and_wallet(client, "BidB")
        assert client.post("/transfers/topup", headers=_ikey(), json={"wallet_id": w1, "amount": 100000}).status_code == 201
        assert client.post("/transfers/topup", headers=_ikey(), json={"wallet_id": w2, "amount": 100000}).status_code == 201

    def send_dir(idx: int) -> int:
        src, dst = (w1, w2) if idx % 2 == 0 else (w2, w1)
        with httpx.Client(base_url=api_base_url, timeout=10.0) as c:
            r = c.post("/transfers", headers=_ikey(), json={"from_wallet_id": src, "to_wallet_id": dst, "amount": 100})
            return r.status_code

    with ThreadPoolExecutor(max_workers=20) as ex:
        codes = list(ex.map(send_dir, range(40)))

    assert all(c == 201 for c in codes), f"Unexpected status codes: {codes}"


def test_stampede_20_runs(api_base_url: str):
    """Acceptance test: Rs 500 wallet, 100 concurrent Rs 10 transfers, repeated 20 times."""
    for run_idx in range(20):
        with httpx.Client(base_url=api_base_url, timeout=15.0) as client:
            _, src_wallet = _create_user_and_wallet(client, f"StampSrc{run_idx}")
            _, dst_wallet = _create_user_and_wallet(client, f"StampDst{run_idx}")
            topup = client.post("/transfers/topup", headers=_ikey(), json={"wallet_id": src_wallet, "amount": 50000})
            assert topup.status_code == 201

        def fire_one(_: int) -> int:
            with httpx.Client(base_url=api_base_url, timeout=15.0) as c:
                r = c.post(
                    "/transfers",
                    headers=_ikey(),
                    json={"from_wallet_id": src_wallet, "to_wallet_id": dst_wallet, "amount": 1000},
                )
                return r.status_code

        with ThreadPoolExecutor(max_workers=32) as ex:
            statuses = list(ex.map(fire_one, range(100)))

        succeeded = statuses.count(201)
        rejected = statuses.count(422)
        assert succeeded == 50, f"Run {run_idx}: expected 50 succeeded, got {succeeded} ({statuses})"
        assert rejected == 50, f"Run {run_idx}: expected 50 rejected, got {rejected}"

        with httpx.Client(base_url=api_base_url, timeout=10.0) as client:
            src_bal = client.get(f"/wallets/{src_wallet}/balance").json()["balance"]
            dst_bal = client.get(f"/wallets/{dst_wallet}/balance").json()["balance"]
            assert src_bal == 0, f"Run {run_idx}: src_bal={src_bal}"
            assert dst_bal == 50000, f"Run {run_idx}: dst_bal={dst_bal}"

    # Verify global ledger invariant: total debits == total credits
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    COALESCE(SUM(CASE WHEN direction = 'DEBIT' THEN amount ELSE 0 END), 0),
                    COALESCE(SUM(CASE WHEN direction = 'CREDIT' THEN amount ELSE 0 END), 0)
                FROM ledger_entries
                """
            )
            debits, credits = cur.fetchone()
            assert debits == credits
