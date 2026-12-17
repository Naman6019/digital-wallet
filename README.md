# Digital Wallet — Double-Entry Ledger Backend

A PostgreSQL 16 + FastAPI double-entry digital wallet backend built with explicit raw SQL transactions (`psycopg` v3), row-level locking, idempotency protection, nightly reconciliation, configurable fraud rules, and safe LLM-backed flag explanations and statement Q&A.

---

## Quick Start (One Command)

```bash
docker compose up -d --build
```

This starts:
- `digitalwallet-postgres` (PostgreSQL 16 on port `5432`)
- `digitalwallet-api` (FastAPI on `http://localhost:8000`, auto-applies SQL migrations on startup)
- `digitalwallet-worker` (nightly reconciliation, 24h idempotency-key pruning including stale `IN_PROGRESS` keys, and LLM risk-flag explanation worker)

Health check:
```bash
curl http://localhost:8000/health
```

### Run Tests & Seed Script Locally
```bash
pip install -r requirements.txt
pytest -v
python scripts/seed_data.py
```
The seed script is safe to re-run: users are upserted by deterministic phone, wallets are inserted only if missing, and the 100,000-transfer bulk load is skipped when `Seed transfer #1` already exists.

---

## Architecture & Key Files

- **Migrations:** [001_initial_schema.sql](migrations/001_initial_schema.sql), [002_seed_system_rows.sql](migrations/002_seed_system_rows.sql), [003_align_risk_rules.sql](migrations/003_align_risk_rules.sql), [migrate.py](app/db/migrate.py)
- **Visible Money Path:** [transfers.py](app/services/transfers.py) (explicit `with conn.transaction():`, ascending `SELECT ... FOR UPDATE`, balanced `ledger_entries` + atomic `accounts.balance` update)
- **Idempotency Engine:** [idempotency.py](app/services/idempotency.py)
- **Nightly Reconciliation:** [reconciliation.py](app/services/reconciliation.py) & [worker.py](app/worker.py)
- **Fraud Rules & LLM Explainer:** [risk.py](app/services/risk.py) & [llm.py](app/services/llm.py)
- **Safe Statement Q&A:** [statement_qa.py](app/services/statement_qa.py)
- **Documentation:** [docs/schema.md](docs/schema.md), [docs/isolation.md](docs/isolation.md), [docs/performance.md](docs/performance.md)
- **Demo Video (Remotion):** [demo-video/](demo-video/) — final cut with voiceover `demo-video/out/digital-wallet-demo.mp4` (4:42.2, 1920×1080 @ 30 fps, H.264 + AAC; `npm run render` reproduces it, `npm run render:silent` renders a silent copy); narration script, timing table and re-record/sync workflow in [demo-video/VOICEOVER.md](demo-video/VOICEOVER.md); commands in [demo-video/README.md](demo-video/README.md)

---

## Demo Video (Remotion)

The 5-minute walkthrough is a Remotion project in [demo-video/](demo-video/): 7 scenes (intro, transfer, retry, fraud, reconciliation, qa, outro) rendered from the real captured API run in [demo-video/src/data/demo.json](demo-video/src/data/demo.json), with per-scene voiceover narrated from [demo-video/VOICEOVER.md](demo-video/VOICEOVER.md) (`vo-source/*.m4a` → `prepare_voiceover.py` → `src/voiceoverClips.ts`) and animation beats synced to those recordings. Refresh the run with `python demo-video/scripts/capture_demo.py` while the stack is up, then re-render from `demo-video/` with `npm run render` (voiceover) or `npm run render:silent`. `out/`, `node_modules/`, `vo-source/` and `public/vo/` are git-ignored; the rendered MP4s live locally in `demo-video/out/`.

---

## Design Questions & Trade-offs

### 1. Stored Balance vs Computed Balance vs Both (Milestone 1)
We store `accounts.balance` (in whole paise `BIGINT`) **and** treat `ledger_entries` as the immutable source of truth, verified nightly by reconciliation:
- **Compute-only** avoids stale balances, but forces every transfer to aggregate all historical `ledger_entries` for the account ($O(N)$ per transfer).
- **Store-only** gives $O(1)$ balance checks, but provides no audit trail or way to detect silent corruption.
- **Both (hybrid)** keeps hot-path transfers $O(1)$ while guaranteeing any discrepancy is caught by the nightly `STORED_BALANCE_MISMATCH` check.

### 2. Why Store User Wallets and System Accounts in the Same `accounts` Table? (Milestone 1)
Every transfer moves money between two accounts (`CASH_IN -> wallet`, `wallet -> wallet`, `wallet -> CASH_OUT`). Keeping both in `accounts` gives `ledger_entries.account_id` and `transfers.(source|destination)_account_id` a single foreign key, enables uniform ascending `id` locking to prevent deadlocks, and lets reconciliation query one chart of accounts while still enforcing `CHECK (account_kind = 'SYSTEM' OR balance >= 0)` on user wallets only.

### 3. External/User-Controlled Columns & Primary Keys (Milestone 1)
`users.name`, `users.email`, `users.phone`, `transfers.note`, and `idempotency_keys.idempotency_key` hold external data. None is a primary key because emails/phones can change (and `ledger_entries` is append-only so cascading PK updates are impossible), surrogate `BIGINT GENERATED ALWAYS AS IDENTITY` keys stay compact (8 bytes) in secondary indexes, and PII is not replicated across ledger/audit tables.

### 4. Transfer Isolation Level: Read Committed + `SELECT ... FOR UPDATE` vs `SERIALIZABLE` (Milestone 2)
Transfers run at **Read Committed** with `SELECT ... FOR UPDATE` acquired in **ascending `accounts.id` order**:
- `SELECT ... FOR UPDATE` blocks concurrent transactions touching the same accounts and re-reads the latest committed row before checking `balance >= amount`.
- Ascending `id` order eliminates deadlocks on opposite-direction transfers (`A -> B` and `B -> A`).
- `SERIALIZABLE` aborts concurrent readers/writers with `40001` (`could not serialize access due to concurrent update`), requiring retry loops and reducing throughput under hot-wallet contention. Read Committed + row locks serializes only conflicting accounts with zero false-positive aborts.

### 5. Nightly Reconciliation: Table Scan vs Index (Milestone 4)
Measured on **1,000,000 ledger entries** (500,000 transfers) in [docs/performance.md](docs/performance.md):
- **Global Balance (`67.6 ms`)**, **Stored vs Computed (`60.8 ms`)**, and **Overdrafts (`235.3 ms`)** intentionally use sequential/parallel scans because every row must be aggregated anyway.
- **Per-Transfer Balance (`426.1 ms`)** and **Orphaned Transfers (`552.9 ms`)** benefit from `idx_ledger_entries_transfer_id` and `transfers_pkey` to stream grouped/joined rows without huge sort/hash spills.

### 6. Fraud Rules: Indexes & Latency Overhead (Milestone 5)
All rules are configured in `risk_rules` (no thresholds hardcoded in Python; migration `003_align_risk_rules.sql` also disables the two legacy rules `HIGH_VALUE_TRANSFER` and `DAILY_CUMULATIVE_FLAG` and keeps their rows for audit history) and evaluated inside the transfer transaction before commit. A `HOLD` transfer posts no ledger entries and moves no money until an admin releases it; a `FLAG` rule lets the transfer complete and records the flag:

| Rule code | Fires when | Action | Serving index |
|---|---|---|---|
| `VELOCITY_COUNT_LIMIT` | More than 5 outgoing peer transfers from one wallet in 10 minutes (600 s), i.e. the 6th outgoing transfer is held | `HOLD` | `idx_transfers_peer_source_created (source_account_id, created_at DESC) INCLUDE (amount, status) WHERE type = 'PEER_TRANSFER'` — index-only scan for the count |
| `AMOUNT_SPIKE` | Peer-transfer amount is more than 5× the wallet's 30-day average completed outgoing peer transfer (2,592,000 s), compared with exact integer math `amount * prior_count > threshold * prior_sum`; skipped when the wallet has no prior completed outgoing peer transfer in the window | `HOLD` | Same `idx_transfers_peer_source_created` index-only scan for `COUNT(*)` + `SUM(amount)` |
| `NEW_PAYEE_LARGE_AMOUNT` | First peer transfer from this wallet to this recipient and amount strictly above ₹10,000 (1,000,000 paise) | `FLAG` (allow) | `idx_transfers_peer_source_dest (source_account_id, destination_account_id, created_at DESC) WHERE type = 'PEER_TRANSFER'` — index scan for prior transfers to the payee |

- **Measured overhead** ([measure_fraud_overhead.py](scripts/measure_fraud_overhead.py)): `3.613 ms` average per transfer with rules disabled vs `4.713 ms` enabled across 50 transfers per phase (10 fresh wallets × 5 transfers each, warm-up pass first) — **about 1.0–1.1 ms extra per transfer** across repeated runs. `EXPLAIN ANALYZE` on the local database confirms `Index Only Scan using idx_transfers_peer_source_created` for velocity (~0.07 ms) and amount spike (~0.05 ms) and `Index Scan using idx_transfers_peer_source_dest` for the new-payee check (~0.20 ms).
- **Write cost:** the two new partial indexes only cover `PEER_TRANSFER` rows; non-peer transfers (top-ups, withdrawals) pay nothing for them, and top-ups/withdrawals do not count toward the velocity or average calculations.
- **Prompt safety:** the LLM is behind the `LLMProvider` interface in [llm.py](app/services/llm.py); `LLM_PROVIDER=mock` is deterministic and offline. Statement Q&A sends the question to the LLM only to obtain a JSON intent, validates it with Pydantic, and then runs parameterized SQL scoped to `user_id`, so injected transfer notes or extra keys from the LLM cannot widen the query; a hijacked-LLM test in `tests/test_milestone5_risk_and_qa.py` covers this with a fixed-JSON stub.

### 7. Statement Pagination: `OFFSET 100000` vs Keyset Cursor (Section 9)
Measured on a wallet with 500,000 entries in [docs/performance.md](docs/performance.md):
- `OFFSET 100000` reads and discards `100,020` index entries (`1,433` buffers, `11.423 ms`).
- Keyset cursor pagination on `(created_at DESC, id DESC)` seeks directly to the page (`4` buffers, `0.140 ms`, **~81× faster**) and is available via `?cursor=<opaque_cursor>` alongside `?offset=`.

---

## Assumptions
- Single currency (`INR`) stored in whole paise (`BIGINT`), no FX conversion.
- Admin endpoints (`/admin/*`) and `POST /users/{id}/statement/ask` assume upstream API-gateway authentication; `user_id` scoping is enforced in SQL from the request path/account owner.
- `LLM_PROVIDER=mock` runs offline deterministically; setting `LLM_PROVIDER=openai` + `OPENAI_API_KEY` switches to live OpenAI JSON mode behind the same `LLMProvider` interface.

## What I Would Do Next
- Add JWT/mTLS authentication middleware to bind `user_id` and `admin` roles from verified tokens rather than path/header context.
- Partition `ledger_entries` and `transfers` by month on `created_at` once table sizes exceed tens of millions of rows.
- Add fee-split posting (`FEE` ledger lines to `FEE_REVENUE`) and multi-worker queue partitioning for high-volume nightly LLM explanations.
