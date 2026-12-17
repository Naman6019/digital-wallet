"""Milestone 3 acceptance tests: Idempotency-Key enforcement, replays, 409 in-flight, 422 mismatch."""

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
from app.services.idempotency import compute_request_hash
from app.services.reconciliation import cleanup_old_idempotency_keys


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


def _ikey() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


def _create_funded_wallet(client: httpx.Client, prefix: str, initial_paise: int = 50000) -> tuple[int, int]:
    tag = uuid.uuid4().hex[:8]
    u = client.post(
        "/users",
        headers=_ikey(),
        json={
            "name": f"{prefix} {tag}",
            "email": f"{prefix.lower()}_{tag}@example.com",
            "phone": f"+9197{tag}",
        },
    )
    assert u.status_code == 201
    user_id = u.json()["id"]
    w = client.post(f"/users/{user_id}/wallets", headers=_ikey(), json={"wallet_type": "MAIN"})
    assert w.status_code == 201
    wallet_id = w.json()["id"]
    if initial_paise > 0:
        t = client.post("/transfers/topup", headers=_ikey(), json={"wallet_id": wallet_id, "amount": initial_paise})
        assert t.status_code == 201
    return user_id, wallet_id


def test_missing_or_invalid_idempotency_key_returns_400(api_base_url: str):
    with httpx.Client(base_url=api_base_url, timeout=10.0) as client:
        r_missing = client.post("/users", json={"name": "NoKey", "email": "nk@example.com", "phone": "+919000000099"})
        assert r_missing.status_code == 400
        assert r_missing.json()["code"] == "MISSING_IDEMPOTENCY_KEY"

        r_bad = client.post(
            "/users",
            headers={"Idempotency-Key": "not-a-uuid"},
            json={"name": "BadKey", "email": "bk@example.com", "phone": "+919000000098"},
        )
        assert r_bad.status_code == 400
        assert r_bad.json()["code"] == "INVALID_IDEMPOTENCY_KEY"


def test_same_request_5_times_in_a_row_creates_1_transfer(api_base_url: str):
    with httpx.Client(base_url=api_base_url, timeout=10.0) as client:
        _, w1 = _create_funded_wallet(client, "SeqA", 50000)
        _, w2 = _create_funded_wallet(client, "SeqB", 0)

        key = str(uuid.uuid4())
        body = {"from_wallet_id": w1, "to_wallet_id": w2, "amount": 12000, "note": "5x retry"}
        responses = [
            client.post("/transfers", headers={"Idempotency-Key": key}, json=body)
            for _ in range(5)
        ]

        assert all(r.status_code == 201 for r in responses)
        bodies = [r.json() for r in responses]
        assert len({b["id"] for b in bodies}) == 1
        assert all(b == bodies[0] for b in bodies)

        assert client.get(f"/wallets/{w1}/balance").json()["balance"] == 38000
        assert client.get(f"/wallets/{w2}/balance").json()["balance"] == 12000


def test_same_key_10_times_in_parallel_creates_1_transfer(api_base_url: str):
    with httpx.Client(base_url=api_base_url, timeout=10.0) as client:
        _, w1 = _create_funded_wallet(client, "ParA", 50000)
        _, w2 = _create_funded_wallet(client, "ParB", 0)

    key = str(uuid.uuid4())
    body = {"from_wallet_id": w1, "to_wallet_id": w2, "amount": 15000, "note": "10x parallel"}

    def send_once(_: int) -> tuple[int, dict]:
        with httpx.Client(base_url=api_base_url, timeout=10.0) as c:
            r = c.post("/transfers", headers={"Idempotency-Key": key}, json=body)
            return r.status_code, r.json()

    with ThreadPoolExecutor(max_workers=10) as ex:
        results = list(ex.map(send_once, range(10)))

    created_ids = {res[1]["id"] for res in results if res[0] == 201}
    assert len(created_ids) == 1
    assert all(code in (201, 409) for code, _ in results)

    with httpx.Client(base_url=api_base_url, timeout=10.0) as client:
        assert client.get(f"/wallets/{w1}/balance").json()["balance"] == 35000
        assert client.get(f"/wallets/{w2}/balance").json()["balance"] == 15000


def test_same_key_different_body_returns_422_and_moves_no_money(api_base_url: str):
    with httpx.Client(base_url=api_base_url, timeout=10.0) as client:
        _, w1 = _create_funded_wallet(client, "MisA", 50000)
        _, w2 = _create_funded_wallet(client, "MisB", 0)

        key = str(uuid.uuid4())
        r1 = client.post(
            "/transfers",
            headers={"Idempotency-Key": key},
            json={"from_wallet_id": w1, "to_wallet_id": w2, "amount": 5000},
        )
        assert r1.status_code == 201

        r2 = client.post(
            "/transfers",
            headers={"Idempotency-Key": key},
            json={"from_wallet_id": w1, "to_wallet_id": w2, "amount": 9000},
        )
        assert r2.status_code == 422
        assert r2.json()["code"] == "IDEMPOTENCY_PAYLOAD_MISMATCH"

        assert client.get(f"/wallets/{w1}/balance").json()["balance"] == 45000
        assert client.get(f"/wallets/{w2}/balance").json()["balance"] == 5000


def test_in_flight_key_returns_409_conflict(api_base_url: str):
    with httpx.Client(base_url=api_base_url, timeout=10.0) as client:
        u1, w1 = _create_funded_wallet(client, "InfA", 50000)
        _, w2 = _create_funded_wallet(client, "InfB", 0)

    key = str(uuid.uuid4())
    payload = {"from_wallet_id": w1, "to_wallet_id": w2, "amount": 2500, "note": None}
    req_hash = compute_request_hash("/transfers", payload)

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO idempotency_keys (user_id, idempotency_key, endpoint, request_hash, status)
                    VALUES (%s, %s, '/transfers', %s, 'IN_PROGRESS')
                    """,
                    (u1, key, req_hash),
                )

    with httpx.Client(base_url=api_base_url, timeout=10.0) as client:
        r = client.post("/transfers", headers={"Idempotency-Key": key}, json=payload)
        assert r.status_code == 409
        assert r.json()["code"] == "IDEMPOTENCY_IN_PROGRESS"


def test_same_key_scoped_per_user(api_base_url: str):
    with httpx.Client(base_url=api_base_url, timeout=10.0) as client:
        _, w1 = _create_funded_wallet(client, "ScopeA", 50000)
        _, w2 = _create_funded_wallet(client, "ScopeB", 50000)
        _, dst = _create_funded_wallet(client, "ScopeDst", 0)

        shared_key = str(uuid.uuid4())
        r1 = client.post(
            "/transfers",
            headers={"Idempotency-Key": shared_key},
            json={"from_wallet_id": w1, "to_wallet_id": dst, "amount": 1000},
        )
        r2 = client.post(
            "/transfers",
            headers={"Idempotency-Key": shared_key},
            json={"from_wallet_id": w2, "to_wallet_id": dst, "amount": 1000},
        )
        assert r1.status_code == 201
        assert r2.status_code == 201
        assert r1.json()["id"] != r2.json()["id"]


def test_cleanup_removes_expired_completed_and_stale_in_progress_keys():
    stale_completed = str(uuid.uuid4())
    fresh_completed = str(uuid.uuid4())
    stale_in_progress = str(uuid.uuid4())
    fresh_in_progress = str(uuid.uuid4())
    request_hash = "0" * 64

    rows = [
        (stale_completed, "COMPLETED", 25),
        (fresh_completed, "COMPLETED", 0),
        (stale_in_progress, "IN_PROGRESS", 2),
        (fresh_in_progress, "IN_PROGRESS", 0),
    ]

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    INSERT INTO idempotency_keys (
                        user_id, idempotency_key, endpoint, request_hash,
                        status, created_at, updated_at
                    )
                    VALUES (
                        NULL, %s, '/transfers', %s, %s,
                        now() - make_interval(hours => %s),
                        now() - make_interval(hours => %s)
                    )
                    """,
                    [
                        (key, request_hash, status, age_hours, age_hours)
                        for key, status, age_hours in rows
                    ],
                )

        cleanup_old_idempotency_keys(conn)

        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT idempotency_key::text, status
                    FROM idempotency_keys
                    WHERE idempotency_key::text = ANY(%s)
                    """,
                    ([stale_completed, fresh_completed, stale_in_progress, fresh_in_progress],),
                )
                remaining = {key: status for key, status in cur.fetchall()}

        assert stale_completed not in remaining
        assert stale_in_progress not in remaining
        assert remaining.get(fresh_completed) == "COMPLETED"
        assert remaining.get(fresh_in_progress) == "IN_PROGRESS"

        # Clean up the fresh rows so reruns stay clean.
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM idempotency_keys WHERE idempotency_key::text = ANY(%s)",
                    ([fresh_completed, fresh_in_progress],),
                )
