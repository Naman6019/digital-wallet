# Plan: finish open items (excluding demo video)

Date: 2026-12-18

## Tasks
1. Align fraud rules with brief (Velocity >5/10min HOLD, Amount spike >5x 30-day avg HOLD, New payee >Rs 10,000 FLAG) + migration 003 + indexes + tests + README/docs.
2. Harden idempotency stale IN_PROGRESS cleanup + test.
3. Make seed_data.py re-runnable without duplicates + verify twice.
4. Fixed-JSON / hijacked-LLM statement Q&A tests.
5. Baseline + final verification: docker compose up, full pytest, compose rebuild.
6. Git init, commit, push to GitHub, CI workflow green.

## Delegation (R1)

| Task | Owner | Run | Scope (files) | Done condition | Why kept / split |
| --- | --- | --- | --- | --- | --- |
| 1. Fraud rules (SQL/code/tests/bench) | OpenCode | R1 | `migrations/002_seed_system_rows.sql`, `migrations/003_align_risk_rules.sql`, `app/services/risk.py`, `app/services/transfers.py`, `app/services/llm.py`, `tests/test_milestone5_risk_and_qa.py`, `scripts/measure_fraud_overhead.py` | `pytest -q` passes; measure script prints overhead | Design settled in brief; multi-file code change |
| 2. Idempotency cleanup + test | OpenCode | R1 | `app/services/reconciliation.py`, `tests/test_milestone3_idempotency.py` | `pytest -q` passes | Fits same brief |
| 3. Seed idempotency | OpenCode | R1 | `scripts/seed_data.py` | Run seed twice, counts stable | Fits same brief |
| 4. Fixed-JSON LLM tests | OpenCode | R1 | `tests/test_milestone5_risk_and_qa.py` | `pytest -q` passes | Fits same brief |
| 5. README / docs updates | Main agent | - | `README.md`, `docs/schema.md`, `docs/demo_script.md` | Docs match measured behaviour | Depends on verified worker output; small prose edits |
| 6. Git repo, commit, push, CI watch | Main agent | - | `.gitignore`, `agent-docs/`, GitHub repo | `gh run view` green | Commits/pushes are user-approved main-agent actions |
| 7. Final compose rebuild + verification | Main agent | - | containers only | `docker compose up -d --build` + pytest + health | Environment/ops |
