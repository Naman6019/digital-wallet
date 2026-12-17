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

## Status (2026-12-18)

- R1: accepted after diff review. Full pytest 21 passed on the existing DB and on a fresh scratch DB (`dw_ci_sim`, created/dropped); seed rerun stable; fraud overhead +1.100 ms (3.613 ms -> 4.713 ms); EXPLAIN confirms both new partial indexes are used. Handoff: `agent-docs/handoff/2026-12-18-fraud-rules-and-hardening.md` (ignored).
- Docs updated: `README.md` section 6 / migrations / seed notes, `docs/schema.md` index table, `docs/demo_script.md` Flow 3 + test count.
- Final verification: `docker compose up -d --build` healthy (api, worker, postgres); live API smoke confirmed new-payee FLAG (201), amount-spike HOLD (202, no balance change), RELEASE (200).
- Git: repo `https://github.com/namanmanocha19/digital-wallet`, branch `main`; GitHub Actions CI run 50139566332 succeeded.
- Left intentionally: 5-minute demo video (user deferred).

---

# Phase 2: Remotion demo video (frames now, voiceover sync later)

## Delegation (R2)

| Task | Owner | Run | Scope (files) | Done condition | Why kept / split |
| --- | --- | --- | --- | --- | --- |
| Remotion scaffold, design system, 7 scenes, timing + voiceover sync scripts, stills, silent render | OpenCode | R2 | `demo-video/src/**` (except `src/data/demo.json`), `demo-video/scripts/{prepare_voiceover.py,timing-table.ts}`, `demo-video/README.md`, `out/**` | `npm run lint`, `npm run timing`, `prepare_voiceover.py` no-clip run, stills reviewed, `npm run render:silent` produces ~292.6s 1920x1080 MP4 | Large multi-file UI build; design + data contract settled in brief |
| Scaffold configs, npm install, Remotion browser, capture script + real `src/data/demo.json` | Main agent | - | `demo-video/package.json`, configs, `scripts/capture_demo.py`, `src/data/demo.json` | capture script runs against live compose stack | Ops/API + data contract |
| `VOICEOVER.md`, docs sync, `.dockerignore`, root README pointer, git commit/push | Main agent | - | `demo-video/VOICEOVER.md`, `README.md`, `docs/demo_script.md`, `.dockerignore` | facts match captured run; CI green | Depends on verified output; prose/ops |

## Phase 2 status (2026-12-18)

- R2: accepted after reading all scene/component/script files and inspecting 17 stills. Fixes made by main agent before final render: intro agenda tag `LLM → SQL` -> `JSON INTENT`, intro copy "required on every POST", QA validator label `QueryIntent(BaseModel)` -> `StatementIntent(BaseModel)`. Handoff: `agent-docs/handoff/2026-12-18-remotion-demo-video.md` (ignored).
- Final silent render re-run after fixes: `demo-video/out/digital-wallet-demo-silent.mp4` — 8778 frames, 292.6 s, 1920x1080, 30 fps, H.264, no audio stream, 14.8 MB. Two frames extracted from the encoded MP4 confirmed the copy fixes (`out/stills/final-intro-agenda.png`, `out/stills/final-qa.png`).
- `npm run lint` clean; `npm run timing` = 4:52.6 (8778 frames, ~644 words); `prepare_voiceover.py` zero-clip run writes `export default {};` and lists all 7 missing scenes.
- `demo-video/VOICEOVER.md` written: 7-scene narration (~629 words, ~129 wpm), per-scene timings, and record -> `prepare_voiceover.py` -> `npm run render` sync steps. `docs/demo_script.md` updated to real captured numbers (spike ~343x Rs 175 average; Q&A Rs 60,350 across 3 transfers).
- Data capture: `demo-video/scripts/capture_demo.py` -> `src/data/demo.json` (Asha 9855 / Rahul 9856, wallets 2858 / 2859, transfer 109746, spike 109749 HELD by AMOUNT_SPIKE, release balances 4,065,000 / 6,035,000, recon run 9 PASSED on 219,332 entries, Q&A 6,035,000 paise / 3 transfers, injection rejected).
- Next (user): record per-scene voiceover into `demo-video/vo-source/`, run `prepare_voiceover.py`, then sync beats and `npm run render`.
