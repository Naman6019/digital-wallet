-- Migration 002: System accounts, job locks, and baseline fraud rules.
-- Safe to run once via schema_migrations tracker (idempotent via ON CONFLICT).

INSERT INTO accounts (user_id, account_kind, wallet_type, label, currency, balance, status)
VALUES
    (NULL, 'SYSTEM', 'CASH_IN',     'Platform Cash-In Account',     'INR', 0, 'ACTIVE'),
    (NULL, 'SYSTEM', 'CASH_OUT',    'Platform Cash-Out Account',    'INR', 0, 'ACTIVE'),
    (NULL, 'SYSTEM', 'FEE_REVENUE', 'Platform Fee Revenue Account', 'INR', 0, 'ACTIVE')
ON CONFLICT DO NOTHING;

INSERT INTO job_locks (job_name, locked_at)
VALUES
    ('nightly_reconciliation', NULL),
    ('nightly_risk_explanation', NULL)
ON CONFLICT (job_name) DO NOTHING;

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
ON CONFLICT (rule_code) DO NOTHING;
