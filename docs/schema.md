# Digital Wallet — Database Schema & Data Model (Milestone 1)

This document defines the PostgreSQL 15+ relational schema for the Digital Wallet backend before application code is written. All monetary values are stored in whole **paise** (`1 INR = 100 paise`) as `BIGINT`.

---

## 1. Noun Analysis (Requirements -> Tables)

Every domain noun extracted from the requirements was evaluated on whether it carries independent lifecycle, identity, or attributes requiring persistence:

| Noun | Decision | Rationale |
|---|---|---|
| **User** | **Table: `users`** | Owns KYC status, contact info (`name`, `email`, `phone`), and 0..N wallets. |
| **Wallet / System Account** | **Table: `accounts`** | Unified account entity for both user wallets (`MAIN`, `SAVINGS`) and platform system accounts (`CASH_IN`, `CASH_OUT`, `FEE_REVENUE`). Unifying them gives `ledger_entries` one FK target, uniform locking, and uniform balance computation. |
| **Currency** | **Attribute (`currency`)** | INR-only per requirements (`CHECK (currency = 'INR')`). No FX rates or multi-currency metadata exist, so a `currencies` table would add joins with zero value. |
| **Balance** | **Attribute (`accounts.balance`)** | Stored as `BIGINT` paise on `accounts` for $O(1)$ lock-and-check transfers, verified nightly against `SUM(ledger_entries)`. |
| **Transfer** | **Table: `transfers`** | Represents the business event (`TOPUP`, `PEER_TRANSFER`, `WITHDRAWAL`, `FEE`, `REVERSAL`), status, amount, source/destination accounts, optional note, and parent link for reversals. |
| **Ledger Entry** | **Table: `ledger_entries`** | Immutable double-entry lines (`DEBIT` / `CREDIT`) belonging to a transfer and an account. Cannot share a row with `transfers` because one transfer produces 2+ entries. |
| **Direction (Debit/Credit)** | **Attribute (`direction`)** | Two fixed accounting directions enforced by `CHECK (direction IN ('DEBIT', 'CREDIT'))`. |
| **Transfer Status Audit Log** | **Table: `transfer_status_logs`** | Append-only history of every status transition (`from_status`, `to_status`, `changed_by`, `changed_at`, `reason`). |
| **Idempotency Key** | **Table: `idempotency_keys`** | Stores `(user_id, idempotency_key)`, SHA-256 `request_hash`, execution `status`, and cached `response_code` + `response_body` for safe POST retries. |
| **Job Lock** | **Table: `job_locks`** | One row per scheduled job (`nightly_reconciliation`) locked via `SELECT ... FOR UPDATE NOWAIT` to prevent overlapping runs. |
| **Reconciliation Run** | **Table: `reconciliation_runs`** | One summary row per nightly/manual audit execution (`started_at`, `finished_at`, `status`, row counts). |
| **Reconciliation Issue** | **Table: `reconciliation_issues`** | One row per mismatch discovered during a reconciliation run (`check_name`, `entity_type`, `entity_id`, `expected`, `actual`). |
| **Fraud / Risk Rule** | **Table: `risk_rules`** | Stores configurable fraud thresholds and actions (`HOLD` / `FLAG`) in the database rather than hardcoding them in application code. |
| **Risk Flag** | **Table: `risk_flags`** | Records rule triggers on transfers, admin review decisions, and nightly LLM explanations (`llm_explanation`, `llm_label`). |
| **Statement** | **Query / Projection** | Derived on read by paginating `ledger_entries` joined to `transfers`; not materialized as a separate table. |
| **Transfer Note** | **Attribute (`transfers.note`)** | Optional user text attached to a transfer; stored directly on `transfers`. |

---

## 2. Cardinality Decisions & Foreign Key Placement

| Relationship | Cardinality (Both Sides) | Foreign Key Placement |
|---|---|---|
| `users` <-> `accounts` | A user can open 0..N wallets; a user wallet belongs to 1 user, while system accounts belong to 0 users. (**1:M**, optional on user side) | `accounts.user_id` (nullable `BIGINT REFERENCES users(id)`, enforced non-null for `USER_WALLET` and null for `SYSTEM`). |
| `accounts` <-> `transfers` (source) | An account can be the source of 0..N transfers; a transfer has 1 source account. (**1:M**) | `transfers.source_account_id` (`NOT NULL REFERENCES accounts(id)`). |
| `accounts` <-> `transfers` (destination) | An account can be the destination of 0..N transfers; a transfer has 1 destination account. (**1:M**) | `transfers.destination_account_id` (`NOT NULL REFERENCES accounts(id)`). |
| `users` <-> `transfers` (initiator) | A user can initiate 0..N transfers; a transfer has 0..1 initiating user (null for system-initiated jobs). (**1:M**) | `transfers.initiated_by_user_id` (`NULL REFERENCES users(id)`). |
| `transfers` <-> `transfers` (reversal/parent) | A transfer has 0..1 active reversal transfer; a reversal transfer points to 1 original transfer. (**1:1 / self-referencing**) | `transfers.parent_transfer_id` (`NULL REFERENCES transfers(id)`), guarded by a partial unique index for reversals. |
| `transfers` <-> `ledger_entries` | A completed transfer writes 2..N ledger entries; each ledger entry belongs to 1 transfer. (**1:M**) | `ledger_entries.transfer_id` (`NOT NULL REFERENCES transfers(id)`). |
| `accounts` <-> `ledger_entries` | An account accumulates 0..N ledger entries; each ledger entry affects 1 account. (**1:M**) | `ledger_entries.account_id` (`NOT NULL REFERENCES accounts(id)`). |
| `transfers` <-> `transfer_status_logs` | A transfer has 1..N status log records; each log record belongs to 1 transfer. (**1:M**) | `transfer_status_logs.transfer_id` (`NOT NULL REFERENCES transfers(id)`). |
| `users` <-> `idempotency_keys` | A user generates 0..N idempotency keys; a key belongs to 0..1 user (null for unauthenticated/system routes like `POST /users` or `/admin/*`). (**1:M**) | `idempotency_keys.user_id` (`NULL REFERENCES users(id)`). |
| `reconciliation_runs` <-> `reconciliation_issues` | A run records 0..N issues; each issue belongs to 1 run. (**1:M**) | `reconciliation_issues.run_id` (`NOT NULL REFERENCES reconciliation_runs(id)`). |
| `transfers` <-> `risk_flags` | A transfer triggers 0..N risk flags; each flag belongs to 1 transfer. (**1:M**) | `risk_flags.transfer_id` (`NOT NULL REFERENCES transfers(id)`). |
| `risk_rules` <-> `risk_flags` | A risk rule can trigger 0..N flags; each flag references 1 rule. (**1:M**) | `risk_flags.rule_id` (`NOT NULL REFERENCES risk_rules(id)`). |

---

## 3. Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--o{ accounts : "owns (USER_WALLET)"
    users ||--o{ transfers : "initiates"
    users ||--o{ idempotency_keys : "submits"
    accounts ||--o{ transfers : "source_account"
    accounts ||--o{ transfers : "destination_account"
    accounts ||--o{ ledger_entries : "records"
    transfers ||--o| transfers : "parent_transfer (reversal)"
    transfers ||--|{ ledger_entries : "posts"
    transfers ||--|{ transfer_status_logs : "audits"
    transfers ||--o{ risk_flags : "triggers"
    risk_rules ||--o{ risk_flags : "defines"
    reconciliation_runs ||--o{ reconciliation_issues : "reports"

    users {
        bigint id PK
        text name
        text email UK
        text phone UK
        text kyc_status
        timestamptz created_at
        timestamptz updated_at
    }

    accounts {
        bigint id PK
        bigint user_id FK
        text account_kind
        text wallet_type
        text label
        char currency
        bigint balance
        text status
        timestamptz created_at
        timestamptz updated_at
    }

    transfers {
        bigint id PK
        text type
        text status
        bigint amount
        char currency
        bigint source_account_id FK
        bigint destination_account_id FK
        bigint parent_transfer_id FK
        bigint initiated_by_user_id FK
        text note
        timestamptz created_at
        timestamptz updated_at
    }

    ledger_entries {
        bigint id PK
        bigint transfer_id FK
        bigint account_id FK
        text direction
        bigint amount
        timestamptz created_at
    }

    transfer_status_logs {
        bigint id PK
        bigint transfer_id FK
        text from_status
        text to_status
        text changed_by
        text reason
        timestamptz changed_at
    }

    idempotency_keys {
        bigint id PK
        bigint user_id FK
        uuid idempotency_key
        text endpoint
        char request_hash
        text status
        int response_code
        jsonb response_body
        timestamptz created_at
        timestamptz updated_at
    }

    job_locks {
        bigint id PK
        text job_name UK
        timestamptz locked_at
        timestamptz updated_at
    }

    reconciliation_runs {
        bigint id PK
        timestamptz started_at
        timestamptz finished_at
        text status
        bigint total_transfers_checked
        bigint total_entries_checked
        bigint total_accounts_checked
        bigint issues_found
        jsonb summary
    }

    reconciliation_issues {
        bigint id PK
        bigint run_id FK
        text check_name
        text entity_type
        bigint entity_id
        text expected
        text actual
        jsonb details
        timestamptz created_at
    }

    risk_rules {
        bigint id PK
        text rule_code UK
        text name
        text description
        text action
        bigint threshold_value
        int window_seconds
        boolean enabled
        timestamptz created_at
        timestamptz updated_at
    }

    risk_flags {
        bigint id PK
        bigint transfer_id FK
        bigint rule_id FK
        text action_taken
        jsonb rule_snapshot
        text llm_explanation
        text llm_label
        timestamptz explained_at
        text reviewed_by
        timestamptz reviewed_at
        timestamptz created_at
    }
```

---

## 4. Database-Level Invariants & Constraints

1. **Positive ledger amounts + explicit direction**:
   - `ledger_entries.amount` has `CHECK (amount > 0)`.
   - `ledger_entries.direction` has `CHECK (direction IN ('DEBIT', 'CREDIT'))`.
   - **Why not signed amounts?** Positive integers with an explicit `direction` eliminate sign-flip bugs when aggregating debits vs. credits, allow `CHECK (amount > 0)` to reject zero-value noise rows, and match standard accounting ledgers.
2. **Non-negative user wallet balances**:
   - `accounts` enforces `CHECK (account_kind = 'SYSTEM' OR balance >= 0)`.
   - System accounts (`CASH_IN`, `CASH_OUT`, `FEE_REVENUE`) are permitted to go negative (e.g. `CASH_IN` goes negative as users top up), while any update that would push a `USER_WALLET` below `0` fails at the database layer.
3. **Immutable ledger entries**:
   - A `BEFORE UPDATE OR DELETE` trigger (`trg_ledger_entries_immutable`) raises a PostgreSQL exception on any attempt to modify or remove a row in `ledger_entries`.
   - The same immutability trigger protects `transfer_status_logs` so audit trails cannot be altered.
4. **Per-user unique idempotency key**:
   - `CONSTRAINT uq_idempotency_keys_user_key UNIQUE (user_id, idempotency_key)` prevents duplicate keys per user.
   - A partial unique index `uq_idempotency_keys_system_key ON idempotency_keys (idempotency_key) WHERE user_id IS NULL` covers non-user-scoped POST endpoints (`POST /users`, `POST /admin/*`).
5. **Single reversal per transfer**:
   - Partial unique index `uq_transfers_single_reversal ON transfers (parent_transfer_id) WHERE type = 'REVERSAL' AND parent_transfer_id IS NOT NULL` guarantees an original transfer cannot be reversed twice even under concurrent `POST /transfers/{id}/reverse` requests.
6. **Whole-paise integer math**:
   - All monetary columns (`accounts.balance`, `transfers.amount`, `ledger_entries.amount`, `risk_rules.threshold_value`) are `BIGINT`; `FLOAT`/`DOUBLE PRECISION` are never used.

---

## 5. Indexing Strategy & Write-Cost Trade-offs

Every index speeds up reads at the cost of extra B-tree maintenance on `INSERT`/`UPDATE`. Indexes are limited strictly to real query paths:

| Table | Index | Purpose |
|---|---|---|
| `users` | `uq_users_email`, `uq_users_phone` | Enforce uniqueness and fast lookup during user creation/Q&A counterparty match. |
| `accounts` | `idx_accounts_user_id` (`WHERE user_id IS NOT NULL`), `uq_accounts_system_type` (`WHERE account_kind = 'SYSTEM'`) | Fetch a user's wallets quickly; guarantee singleton system accounts. |
| `transfers` | `idx_transfers_source_created (source_account_id, created_at DESC)` | Statement Q&A and general outbound-transfer lookups on `source_account_id`. |
| `transfers` | `idx_transfers_peer_source_created (source_account_id, created_at DESC) INCLUDE (amount, status) WHERE type = 'PEER_TRANSFER'` | Serves the `VELOCITY_COUNT_LIMIT` count and `AMOUNT_SPIKE` 30-day sum/count as index-only scans; partial so non-peer transfers cost nothing. |
| `transfers` | `idx_transfers_peer_source_dest (source_account_id, destination_account_id, created_at DESC) WHERE type = 'PEER_TRANSFER'` | Serves the `NEW_PAYEE_LARGE_AMOUNT` first-transfer-to-recipient lookup. |
| `transfers` | `idx_transfers_dest_created (destination_account_id, created_at DESC)` | Fast inbound history for statement Q&A. |
| `transfers` | `idx_transfers_status_active (status) WHERE status IN ('HELD', 'PENDING')` | Tiny partial index for `GET /admin/risk/queue`; completed transfers incur zero index overhead. |
| `transfers` | `uq_transfers_single_reversal` | Prevents double reversals atomically. |
| `ledger_entries` | `idx_ledger_entries_account_statement (account_id, created_at DESC, id DESC)` | Serves `GET /wallets/{id}/statement` (newest-first pagination and cursor pagination) directly from an index scan. |
| `ledger_entries` | `idx_ledger_entries_transfer_id (transfer_id)` | Serves `GET /transfers/{id}` and reconciliation orphan/balance checks. |
| `transfer_status_logs` | `idx_transfer_status_logs_transfer_id (transfer_id, changed_at ASC)` | Serves `GET /transfers/{id}` status history in chronological order. |
| `idempotency_keys` | `uq_idempotency_keys_user_key`, `uq_idempotency_keys_system_key`, `idx_idempotency_keys_created_at` | Atomic idempotency conflict detection and optional 24-hour key pruning. |
| `risk_flags` | `idx_risk_flags_transfer_id`, `idx_risk_flags_unexplained (created_at) WHERE llm_explanation IS NULL` | Fast lookup per transfer and partial index for the nightly LLM explanation batch. |

---

## 6. Schema Design Questions

### Do we store each account's balance, compute it from ledger entries, or both? What does each option cost?
We do **both** (a hybrid model):
- `accounts.balance` stores the current balance in paise, updated atomically inside the same transaction that acquires `SELECT ... FOR UPDATE` on the account rows and inserts `ledger_entries`.
- `ledger_entries` remains the canonical source of truth, and the nightly reconciliation job verifies `accounts.balance = SUM(credits) - SUM(debits)` for every account.
- **Cost comparison**:
  - *Compute-only*: Eliminates stale-balance drift, but every transfer must lock the account and scan/sum all historical `ledger_entries` for that account ($O(N)$ per transfer as history grows, plus row-lock contention).
  - *Store-only*: Fast $O(1)$ reads/checks, but without a ledger you lose auditability and cannot detect silent corruption.
  - *Both*: Keeps hot-path transfers and balance checks $O(1)$ while guaranteeing eventual detection of any discrepancy via reconciliation—at the cost of one extra `UPDATE accounts` per entry and mandatory reconciliation.

### Why store user wallets and system accounts in the same table?
Every transfer moves money between two accounts—whether `CASH_IN -> wallet`, `wallet -> wallet`, `wallet -> CASH_OUT`, or `wallet -> FEE_REVENUE`. Storing both in `accounts`:
1. Gives `ledger_entries.account_id` and `transfers.(source|destination)_account_id` a single foreign key without polymorphic columns (`user_wallet_id` vs `system_account_id`).
2. Lets the transfer engine lock all involved accounts uniformly in ascending `accounts.id` order to prevent deadlocks.
3. Lets reconciliation and balance queries run uniformly across the entire chart of accounts while still distinguishing user wallets from system accounts via `account_kind` (`CHECK (account_kind = 'SYSTEM' OR balance >= 0)`).

### Which columns hold data we don't control, and why is none of them a primary key?
Columns holding user/external data include `users.name`, `users.email`, `users.phone`, `transfers.note`, and `idempotency_keys.idempotency_key`. None of them is used as a primary key because:
- **Mutability**: Users change their email, phone number, or name; updating a primary key forces cascading updates across `accounts`, `transfers`, and immutable `ledger_entries` (which is forbidden because `ledger_entries` cannot be updated).
- **Privacy & PII leakage**: Putting phone numbers or emails into foreign keys spreads PII across ledger, audit, and log tables.
- **Size & index bloat**: Variable-length `TEXT` or `UUID` keys make every secondary index (`ledger_entries`, `transfers`) wider and slower than an 8-byte `BIGINT` surrogate key.
- **Uniqueness/ownership risk**: Phone numbers can be recycled by carriers; `BIGINT GENERATED ALWAYS AS IDENTITY` guarantees permanent, immutable identity.
