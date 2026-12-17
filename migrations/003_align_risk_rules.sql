-- Migration 003: Align fraud rules with the product brief (three configurable rules).
-- Safe on both the existing local DB (001/002 already recorded) and fresh DBs.

-- 1. Disable legacy rules but keep their rows for audit history.
UPDATE risk_rules
SET enabled = FALSE
WHERE rule_code IN ('HIGH_VALUE_TRANSFER', 'DAILY_CUMULATIVE_FLAG');

-- 2. Upsert the three required rules (also corrects a pre-existing VELOCITY window).
INSERT INTO risk_rules (rule_code, name, description, action, threshold_value, window_seconds, enabled)
VALUES
    (
        'VELOCITY_COUNT_LIMIT',
        'Outbound Transfer Velocity Limit',
        'Hold a peer transfer when a wallet initiates more than threshold_value outgoing peer transfers within window_seconds (5 transfers in 600 seconds).',
        'HOLD',
        5,
        600,
        TRUE
    ),
    (
        'AMOUNT_SPIKE',
        'Incoming Amount Spike vs 30-Day Average',
        'Hold an incoming peer transfer when its amount is more than threshold_value times the source wallet''s average completed outgoing peer transfer over window_seconds (5x the 30-day average).',
        'HOLD',
        5,
        2592000,
        TRUE
    ),
    (
        'NEW_PAYEE_LARGE_AMOUNT',
        'First Transfer to New Payee Above Limit',
        'Flag (allow) the first peer transfer from a wallet to a new payee when the amount is strictly above threshold_value paise (default Rs 10,000 = 1,000,000 paise).',
        'FLAG',
        1000000,
        NULL,
        TRUE
    )
ON CONFLICT (rule_code) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    action = EXCLUDED.action,
    threshold_value = EXCLUDED.threshold_value,
    window_seconds = EXCLUDED.window_seconds,
    enabled = TRUE,
    updated_at = now();

-- 3. Indexes serving the new rules (existing 001 indexes stay untouched).
-- Serves VELOCITY_COUNT_LIMIT counts and AMOUNT_SPIKE sums as index-only scans.
CREATE INDEX IF NOT EXISTS idx_transfers_peer_source_created
    ON transfers (source_account_id, created_at DESC)
    INCLUDE (amount, status)
    WHERE type = 'PEER_TRANSFER';

-- Serves the NEW_PAYEE_LARGE_AMOUNT first-transfer-to-payee lookup.
CREATE INDEX IF NOT EXISTS idx_transfers_peer_source_dest
    ON transfers (source_account_id, destination_account_id, created_at DESC)
    WHERE type = 'PEER_TRANSFER';
