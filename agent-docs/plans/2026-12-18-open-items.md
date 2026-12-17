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
- Git: repo `https://github.com/Naman6019/digital-wallet` (personal account; originally pushed to the work account by mistake and moved), branch `main`; GitHub Actions CI succeeded.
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

---

# Phase 3: voiceover sync + final cut (main agent)

- User saved seven clips in `demo-video/vo-source/` (`intro`, `transfer`, `retry`, `fraud`, `reconciliation`, `qa`, `outro` as `.m4a`).
- `prepare_voiceover.py` processed all seven: trimmed 0.45 s lead / 0.5 s tail, normalised -16 LUFS, wrote `public/vo/*.m4a` (~5.0 MB) and regenerated `src/voiceoverClips.ts` (7 clips, 35.92–51.31 s after trim). New cut: **4:42.2** = 8466 frames @ 30 fps.
- Sync pass (main agent; frame-accurate edits in all seven `src/scenes/*Scene.tsx`):
  - `intro`: title holds through greeting to ~6.5 s; services 6.5–17.1 s as "docker compose up" is described; anatomy 16.8–29.9 s with DEBIT/CREDIT rows on "every transfer writes balanced debit and credit rows"; agenda rows land on each of "a transfer / a safe retry / a fraud hold / nightly reconciliation / plain-English statement Q&A" (30.6–36.4 s).
  - `transfer`: reordered beats to match narration: API + balance story (0–24.9 s; balances count on the top-up / "balance drops" / "Rahul's rises" lines), code path (24.8–45.7 s; callouts on "we open a transaction", "lock both account rows", "re-check Asha's balance", lock SQL inset on "SELECT ... FOR UPDATE"), ledger + audit detail (45.5–52.1 s) last, as narrated. Balance sub-label now tracks the animated value.
  - `retry`: request key at 2.4 s, body at 6.5 s, unique constraint panel 6.5–13.5 s, attempts 15.2 / 18.5 / 20.8 s, "3 requests -> 1 transfer" 23.4 s, mismatch panel 28.2 s, 422 at 31.6 s, "no money moved" block at 33.8 s.
  - `fraud`: added a `risk_rules · LIVE CONFIG` table (fills 0.5–27 s) while the narrator explains thresholds; each of the three rules highlights as named (9.9 / 16.6 / 21.0 s); story panels at 27.9 s, spike row at 31.2 s, comparison at 33.4 s, queue at 39.2 s, balances unchanged at 41.2 s; admin panel visible with "waiting for decision" from 28.0 s, release at 44.0 s, audit 44.5 s, released balances 46.6 s.
  - `reconciliation`: worker panel 0.6 s, POST trigger 7.3 s; HOW IT RUNS at 10.4 s with REPEATABLE READ block at 11.0 s and FOR UPDATE NOWAIT block at 16.2 s; checks panel 21.6 s with five checks at 23.2 / 26.0 / 28.2 / 30.6 / 33.6 s; stats at 38.6 / 40.5 / 41.6 s; PASSED at 41.7 s; GET report + totals 42.4–43.3 s.
  - `qa`: question panel from start; step cards at 7.5 / 11.5 / 14.5 / 18.3 s; answer value at 20.6 s, "3 transfers" at 23.2 s, transfer IDs at 24.9 s; injection panel at 25.8 s, rejected response at 31.0 s, caption at 32.4 s.
  - `outro`: 21 passed at 0.8 s, checklist items at 2.6 / 6.0 / 8.1 / 9.4 s, repo panel at 9.5 s, docker compose line at 11.0 s, docs lines at 13.8 / 14.7 / 16.3 s, seed stats 17.6 s, closing lockup at 18.0 s.
- `src/timing.ts`: `MIN_SECONDS` set to the synced lengths (39.6 / 52.1 / 36.7 / 49.1 / 46.6 / 39.3 / 21.2) so shorter re-recordings never cut a reveal; longer ones extend + hold.
- Processed voiceover (`public/vo/*.m4a`, 5.0 MB) and `src/voiceoverClips.ts` are now tracked so a fresh clone runs `npm run render` with voiceover; raw `vo-source/` stays ignored. `VOICEOVER.md`, `demo-video/README.md`, root `README.md` updated.
- Final render: `npm run render` -> `demo-video/out/digital-wallet-demo.mp4` (25.2 MB) — ffprobe: video h264 1920x1080 30 fps, **8466 frames**, 282.219 s; audio aac 48 kHz stereo (317 kbps), mean -19.1 dB / max -5.2 dB (no clipping). Frames extracted at 125 s and 175 s confirm synced content. Stale pre-sync silent MP4 removed; regenerate with `npm run render:silent` if needed.
- Voiceover sync pass done (main agent; not delegated): seven scene files edited, `timing.ts` floors updated, `public/vo/*.m4a` + `voiceoverClips.ts` tracked so fresh clones render with voiceover; `vo-source/` stays ignored.

## Repo moved to the personal GitHub account (2026-12-18)

- The first push went to the work account by mistake. Active `gh` account switched to `Naman6019`; new public repo created at `https://github.com/Naman6019/digital-wallet`; `origin` now points there; `main` pushed (commit 4301239); CI run 50162763650 succeeded. Work-account repo left untouched for the user to delete.
- On-screen repo URLs in `SceneShell` footer and `OutroScene` card, plus `VOICEOVER.md`, changed to `github.com/Naman6019/digital-wallet`; final video re-rendered from the updated source.
