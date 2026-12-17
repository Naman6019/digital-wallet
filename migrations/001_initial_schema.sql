-- Migration 001: Core double-entry digital wallet schema (PostgreSQL 15+)
-- All monetary values are stored in whole paise as BIGINT.

-- Prevent updates or deletes on append-only tables (ledger_entries, transfer_status_logs).
CREATE OR REPLACE FUNCTION prevent_row_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION '% is append-only and cannot be %d', TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'restrict_violation';
END;
$$ LANGUAGE plpgsql;

-- Maintain updated_at timestamp on mutable tables.
CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Deferred double-entry invariant check at COMMIT time.
CREATE OR REPLACE FUNCTION check_transfer_double_entry()
RETURNS TRIGGER AS $$
DECLARE
    v_transfer_id BIGINT;
    v_status TEXT;
    v_entry_count BIGINT;
    v_debit_sum BIGINT;
    v_credit_sum BIGINT;
BEGIN
    IF TG_TABLE_NAME = 'transfers' THEN
        v_transfer_id := NEW.id;
    ELSE
        v_transfer_id := NEW.transfer_id;
    END IF;

    SELECT status INTO v_status FROM transfers WHERE id = v_transfer_id;

    -- Held/pending/failed/rejected transfers must never hold ledger entries.
    IF v_status NOT IN ('COMPLETED', 'REVERSED') THEN
        IF TG_TABLE_NAME = 'ledger_entries' THEN
            RAISE EXCEPTION 'Cannot post ledger entries to transfer % with status %',
                v_transfer_id, v_status
                USING ERRCODE = 'check_violation';
        END IF;
        RETURN NULL;
    END IF;

    SELECT
        COUNT(*),
        COALESCE(SUM(CASE WHEN direction = 'DEBIT' THEN amount ELSE 0 END), 0),
        COALESCE(SUM(CASE WHEN direction = 'CREDIT' THEN amount ELSE 0 END), 0)
    INTO v_entry_count, v_debit_sum, v_credit_sum
    FROM ledger_entries
    WHERE transfer_id = v_transfer_id;

    IF v_entry_count < 2 THEN
        RAISE EXCEPTION 'Completed transfer % must have at least 2 ledger entries (found %)',
            v_transfer_id, v_entry_count
            USING ERRCODE = 'check_violation';
    END IF;

    IF v_debit_sum <> v_credit_sum OR v_debit_sum <= 0 THEN
        RAISE EXCEPTION 'Transfer % is unbalanced: debits=% credits=%',
            v_transfer_id, v_debit_sum, v_credit_sum
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- 1. Users
CREATE TABLE users (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name        TEXT NOT NULL CHECK (char_length(trim(name)) > 0),
    email       TEXT NOT NULL,
    phone       TEXT NOT NULL,
    kyc_status  TEXT NOT NULL DEFAULT 'PENDING'
                    CHECK (kyc_status IN ('PENDING', 'VERIFIED', 'REJECTED')),
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX uq_users_email_lower ON users (LOWER(email));
CREATE UNIQUE INDEX uq_users_phone ON users (phone);

CREATE TRIGGER trg_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- 2. Accounts (unified user wallets + system accounts)
CREATE TABLE accounts (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id       BIGINT NULL REFERENCES users(id),
    account_kind  TEXT NOT NULL CHECK (account_kind IN ('USER_WALLET', 'SYSTEM')),
    wallet_type   TEXT NOT NULL CHECK (wallet_type IN ('MAIN', 'SAVINGS', 'CASH_IN', 'CASH_OUT', 'FEE_REVENUE')),
    label         TEXT NOT NULL DEFAULT 'Main Wallet',
    currency      CHAR(3) NOT NULL DEFAULT 'INR' CHECK (currency = 'INR'),
    balance       BIGINT NOT NULL DEFAULT 0,
    status        TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'FROZEN', 'CLOSED')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_accounts_owner CHECK (
        (account_kind = 'USER_WALLET' AND user_id IS NOT NULL AND wallet_type IN ('MAIN', 'SAVINGS'))
        OR
        (account_kind = 'SYSTEM' AND user_id IS NULL AND wallet_type IN ('CASH_IN', 'CASH_OUT', 'FEE_REVENUE'))
    ),
    CONSTRAINT chk_accounts_non_negative_wallet CHECK (
        account_kind = 'SYSTEM' OR balance >= 0
    )
);

CREATE INDEX idx_accounts_user_id ON accounts (user_id) WHERE user_id IS NOT NULL;
CREATE UNIQUE INDEX uq_accounts_system_type ON accounts (wallet_type) WHERE account_kind = 'SYSTEM';

CREATE TRIGGER trg_accounts_updated_at
    BEFORE UPDATE ON accounts
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- 3. Transfers (business event)
CREATE TABLE transfers (
    id                      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    type                    TEXT NOT NULL CHECK (type IN ('TOPUP', 'PEER_TRANSFER', 'WITHDRAWAL', 'FEE', 'REVERSAL')),
    status                  TEXT NOT NULL CHECK (status IN ('PENDING', 'HELD', 'COMPLETED', 'REVERSED', 'FAILED', 'REJECTED')),
    amount                  BIGINT NOT NULL CHECK (amount > 0),
    currency                CHAR(3) NOT NULL DEFAULT 'INR' CHECK (currency = 'INR'),
    source_account_id       BIGINT NOT NULL REFERENCES accounts(id),
    destination_account_id  BIGINT NOT NULL REFERENCES accounts(id),
    parent_transfer_id      BIGINT NULL REFERENCES transfers(id),
    initiated_by_user_id    BIGINT NULL REFERENCES users(id),
    note                    TEXT NULL,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_transfers_distinct_accounts CHECK (source_account_id <> destination_account_id),
    CONSTRAINT chk_transfers_parent_not_self CHECK (parent_transfer_id IS NULL OR parent_transfer_id <> id),
    CONSTRAINT chk_transfers_reversal_requires_parent CHECK (type <> 'REVERSAL' OR parent_transfer_id IS NOT NULL)
);

CREATE INDEX idx_transfers_source_created ON transfers (source_account_id, created_at DESC);
CREATE INDEX idx_transfers_dest_created ON transfers (destination_account_id, created_at DESC);
CREATE INDEX idx_transfers_status_active ON transfers (status) WHERE status IN ('HELD', 'PENDING');
CREATE UNIQUE INDEX uq_transfers_single_reversal
    ON transfers (parent_transfer_id)
    WHERE type = 'REVERSAL' AND parent_transfer_id IS NOT NULL;

CREATE TRIGGER trg_transfers_updated_at
    BEFORE UPDATE ON transfers
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE CONSTRAINT TRIGGER trg_transfers_balanced_entries
    AFTER INSERT OR UPDATE OF status ON transfers
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION check_transfer_double_entry();

-- 4. Ledger Entries (immutable double-entry lines)
CREATE TABLE ledger_entries (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    transfer_id  BIGINT NOT NULL REFERENCES transfers(id),
    account_id   BIGINT NOT NULL REFERENCES accounts(id),
    direction    TEXT NOT NULL CHECK (direction IN ('DEBIT', 'CREDIT')),
    amount       BIGINT NOT NULL CHECK (amount > 0),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_ledger_entries_account_statement
    ON ledger_entries (account_id, created_at DESC, id DESC);
CREATE INDEX idx_ledger_entries_transfer_id
    ON ledger_entries (transfer_id);

CREATE TRIGGER trg_ledger_entries_immutable
    BEFORE UPDATE OR DELETE ON ledger_entries
    FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

CREATE CONSTRAINT TRIGGER trg_ledger_entries_balanced_transfer
    AFTER INSERT ON ledger_entries
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION check_transfer_double_entry();

-- 5. Transfer Status Audit Logs (append-only)
CREATE TABLE transfer_status_logs (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    transfer_id  BIGINT NOT NULL REFERENCES transfers(id),
    from_status  TEXT NULL CHECK (from_status IS NULL OR from_status IN ('PENDING', 'HELD', 'COMPLETED', 'REVERSED', 'FAILED', 'REJECTED')),
    to_status    TEXT NOT NULL CHECK (to_status IN ('PENDING', 'HELD', 'COMPLETED', 'REVERSED', 'FAILED', 'REJECTED')),
    changed_by   TEXT NOT NULL,
    reason       TEXT NULL,
    changed_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_transfer_status_logs_transfer_id
    ON transfer_status_logs (transfer_id, changed_at ASC);

CREATE TRIGGER trg_transfer_status_logs_immutable
    BEFORE UPDATE OR DELETE ON transfer_status_logs
    FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

-- 6. Idempotency Keys
CREATE TABLE idempotency_keys (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id          BIGINT NULL REFERENCES users(id),
    idempotency_key  UUID NOT NULL,
    endpoint         TEXT NOT NULL,
    request_hash     CHAR(64) NOT NULL,
    status           TEXT NOT NULL CHECK (status IN ('IN_PROGRESS', 'COMPLETED', 'FAILED')),
    response_code    INTEGER NULL,
    response_body    JSONB NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_idempotency_keys_user_key UNIQUE (user_id, idempotency_key)
);

CREATE UNIQUE INDEX uq_idempotency_keys_system_key
    ON idempotency_keys (idempotency_key)
    WHERE user_id IS NULL;
CREATE INDEX idx_idempotency_keys_created_at
    ON idempotency_keys (created_at);

CREATE TRIGGER trg_idempotency_keys_updated_at
    BEFORE UPDATE ON idempotency_keys
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- 7. Job Locks (single-instance background execution via SELECT ... FOR UPDATE NOWAIT)
CREATE TABLE job_locks (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_name    TEXT NOT NULL UNIQUE,
    locked_at   TIMESTAMPTZ NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TRIGGER trg_job_locks_updated_at
    BEFORE UPDATE ON job_locks
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- 8. Reconciliation Runs
CREATE TABLE reconciliation_runs (
    id                       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    started_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at              TIMESTAMPTZ NULL,
    status                   TEXT NOT NULL CHECK (status IN ('RUNNING', 'PASSED', 'FAILED')),
    total_transfers_checked  BIGINT NOT NULL DEFAULT 0,
    total_entries_checked    BIGINT NOT NULL DEFAULT 0,
    total_accounts_checked   BIGINT NOT NULL DEFAULT 0,
    issues_found             BIGINT NOT NULL DEFAULT 0,
    summary                  JSONB NULL
);

-- 9. Reconciliation Issues
CREATE TABLE reconciliation_issues (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id       BIGINT NOT NULL REFERENCES reconciliation_runs(id),
    check_name   TEXT NOT NULL,
    entity_type  TEXT NOT NULL,
    entity_id    BIGINT NULL,
    expected     TEXT NOT NULL,
    actual       TEXT NOT NULL,
    details      JSONB NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_reconciliation_issues_run_id ON reconciliation_issues (run_id);

-- 10. Risk Rules (DB-configured thresholds)
CREATE TABLE risk_rules (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    rule_code        TEXT NOT NULL UNIQUE,
    name             TEXT NOT NULL,
    description      TEXT NOT NULL,
    action           TEXT NOT NULL CHECK (action IN ('HOLD', 'FLAG')),
    threshold_value  BIGINT NOT NULL CHECK (threshold_value > 0),
    window_seconds   INTEGER NULL CHECK (window_seconds IS NULL OR window_seconds > 0),
    enabled          BOOLEAN NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TRIGGER trg_risk_rules_updated_at
    BEFORE UPDATE ON risk_rules
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- 11. Risk Flags
CREATE TABLE risk_flags (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    transfer_id      BIGINT NOT NULL REFERENCES transfers(id),
    rule_id          BIGINT NOT NULL REFERENCES risk_rules(id),
    action_taken     TEXT NOT NULL CHECK (action_taken IN ('HELD', 'FLAGGED', 'RELEASED', 'REVERSED')),
    rule_snapshot    JSONB NOT NULL,
    llm_explanation  TEXT NULL,
    llm_label        TEXT NULL CHECK (llm_label IS NULL OR llm_label IN ('likely_ok', 'review', 'likely_fraud')),
    explained_at     TIMESTAMPTZ NULL,
    reviewed_by      TEXT NULL,
    reviewed_at      TIMESTAMPTZ NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_risk_flags_transfer_id ON risk_flags (transfer_id);
CREATE INDEX idx_risk_flags_unexplained
    ON risk_flags (created_at)
    WHERE llm_explanation IS NULL;
