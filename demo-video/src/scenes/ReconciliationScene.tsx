import React from "react";
import { useCurrentFrame } from "remotion";
import { phaseStyle, revealStyle } from "../anim";
import { CodeBlock } from "../components/CodeBlock";
import { Panel } from "../components/Panel";
import { SceneShell } from "../components/SceneShell";
import { StatusBadge } from "../components/StatusBadge";
import { ApiCall, JsonView, TerminalBody } from "../components/Terminal";
import demo from "../data/demo";
import { fmtInt, fmtPaise, isoTime } from "../format";
import { C, FONT_MONO, FONT_SANS } from "../theme";
import { sceneFrames } from "../timing";

const SQL_SNAPSHOT = [
  "SET TRANSACTION ISOLATION LEVEL",
  "  REPEATABLE READ;              -- one snapshot",
];

const SQL_LOCK = [
  "SELECT id",
  "FROM job_locks",
  "WHERE job_name = 'nightly_reconciliation'",
  "FOR UPDATE NOWAIT;              -- one runner",
];

const CHECKS = [
  { n: "01", name: "GLOBAL_BALANCE", detail: "Σ debits = Σ credits" },
  { n: "02", name: "TRANSFER_BALANCE", detail: "per transfer GROUP BY · HAVING" },
  { n: "03", name: "STORED_BALANCE_MISMATCH", detail: "accounts.balance = Σ ledger entries" },
  { n: "04", name: "USER_WALLET_OVERDRAFT", detail: "no computed wallet balance < 0" },
  { n: "05", name: "ORPHANED_TRANSFER / ORPHANED_ENTRY", detail: "every transfer ↔ entries" },
];

export const ReconciliationScene: React.FC = () => {
  const frame = useCurrentFrame();
  const duration = sceneFrames("reconciliation");

  const run = demo.reconciliation.run_response;
  const report = demo.reconciliation.report;
  const summary = report.summary;
  const started = new Date(report.started_at).getTime();
  const finished = new Date(report.finished_at).getTime();
  const elapsed = Number.isFinite(started) && Number.isFinite(finished) ? (finished - started) / 1000 : 0;

  return (
    <SceneShell step="04" kicker="CHECK THE BOOKS EVERY NIGHT" duration={duration}>
      <div style={{ position: "absolute", inset: 0, ...phaseStyle(frame, 0, duration + 40) }}>
        <div style={{ display: "flex", gap: 24, height: 510 }}>
          <Panel
            title="WORKER · NIGHTLY 02:00 UTC"
            style={{ width: 880, height: 510, ...revealStyle(frame, 18, 16) }}
            headerRight={
              <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>run #{run.run_id}</span>
            }
            bodyStyle={{ padding: 0 }}
          >
            <TerminalBody style={{ display: "flex", flexDirection: "column" }}>
              <div
                style={{
                  ...revealStyle(frame, 48, 14),
                  marginBottom: 6,
                  fontFamily: FONT_MONO,
                  fontSize: 18,
                  color: C.muted,
                }}
              >
                <span style={{ color: C.accent }}>$</span> worker · nightly reconciliation · cron 02:00 UTC
              </div>
              <ApiCall
                method="POST"
                path="/admin/reconciliation/run"
                status={demo.reconciliation.run_status_code}
                at={218}
                detail={
                  <span style={{ display: "flex", alignItems: "center", gap: 10 }}>
                    <span>
                      run #{run.run_id} · issues_found {fmtInt(run.issues_found)} · finished {isoTime(report.finished_at)}
                    </span>
                    <StatusBadge value={run.status} />
                  </span>
                }
              />
              <div
                style={{
                  ...revealStyle(frame, 380, 14),
                  marginTop: 16,
                  fontFamily: FONT_MONO,
                  fontSize: 18,
                  color: C.faint,
                }}
              >
                # REPEATABLE READ snapshot spans all five checks
              </div>
              <div
                style={{
                  ...revealStyle(frame, 600, 14),
                  marginTop: 6,
                  fontFamily: FONT_MONO,
                  fontSize: 18,
                  color: C.faint,
                }}
              >
                # one job_locks row held FOR UPDATE NOWAIT for the whole run
              </div>

              <div style={{ display: "flex", gap: 12, marginTop: 18 }}>
                {[
                  ["TRANSFERS", report.total_transfers_checked, C.accent],
                  ["LEDGER ENTRIES", report.total_entries_checked, C.cyan],
                  ["ACCOUNTS", report.total_accounts_checked, C.text],
                ].map(([label, value, color], index) => (
                  <div
                    key={String(label)}
                    style={{
                      ...revealStyle(frame, [1158, 1215, 1248][index] ?? 1158, 14),
                      flex: 1,
                      minWidth: 0,
                      border: `1px solid ${C.border}`,
                      borderRadius: 8,
                      background: C.panelAlt,
                      padding: "14px 16px",
                    }}
                  >
                    <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, letterSpacing: 1.2 }}>
                      {label}
                    </div>
                    <div
                      style={{
                        fontFamily: FONT_MONO,
                        fontSize: 42,
                        color: String(color),
                        lineHeight: 1.15,
                        marginTop: 2,
                      }}
                    >
                      {fmtInt(Number(value))}
                    </div>
                    <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>checked</div>
                  </div>
                ))}
              </div>

              <div style={{ marginTop: 18 }}>
                <ApiCall
                  method="GET"
                  path={`/admin/reconciliation/runs/${run.run_id}`}
                  at={1272}
                  detail={
                    <span style={{ display: "flex", alignItems: "center", gap: 10 }}>
                      <span>status {report.status}</span>
                      <span style={{ color: C.faint }}>·</span>
                      <span>issues {JSON.stringify(report.issues)}</span>
                    </span>
                  }
                >
                  <JsonView
                    compact
                    value={{ issues: report.issues, issues_found: report.issues_found }}
                    at={1288}
                    fontSize={18}
                  />
                </ApiCall>
              </div>

              <div style={{ flex: 1 }} />
              <div
                style={{
                  ...revealStyle(frame, 1300, 14),
                  borderTop: `1px solid ${C.border}`,
                  paddingTop: 12,
                  display: "flex",
                  flexDirection: "column",
                  gap: 4,
                  fontFamily: FONT_MONO,
                  fontSize: 18,
                  color: C.muted,
                }}
              >
                <span>
                  Σ debits <span style={{ color: C.accent }}>{fmtInt(summary.total_debits)}</span> paise{" "}
                  <span style={{ color: C.faint }}>=</span> Σ credits{" "}
                  <span style={{ color: C.accent }}>{fmtInt(summary.total_credits)}</span> paise
                </span>
                <span style={{ color: C.faint }}>
                  {fmtPaise(summary.total_debits)} · started {isoTime(report.started_at)} · finished{" "}
                  {isoTime(report.finished_at)}
                </span>
              </div>
            </TerminalBody>
          </Panel>

          <Panel
            title="HOW IT RUNS"
            style={{ flex: 1, height: 510, ...revealStyle(frame, 312, 16) }}
            headerRight={
              <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>app/services/reconciliation.py</span>
            }
          >
            <div style={{ padding: "14px 20px", display: "flex", flexDirection: "column", flex: 1 }}>
              <CodeBlock
                lines={SQL_SNAPSHOT}
                at={330}
                fontSize={19}
                lineHeight={28}
                highlights={[{ line: 2, color: C.accent }]}
              />
              <div style={{ height: 14 }} />
              <CodeBlock
                lines={SQL_LOCK}
                at={486}
                fontSize={19}
                lineHeight={28}
                highlights={[{ line: 4, color: C.cyan }]}
              />
              <div
                style={{
                  display: "flex",
                  flexDirection: "column",
                  gap: 2,
                  marginTop: 8,
                  fontFamily: FONT_SANS,
                  fontSize: 19,
                  color: C.muted,
                }}
              >
                <span style={{ ...revealStyle(frame, 350, 14) }}>
                  <span style={{ color: C.accent }}>one snapshot</span> for every check
                </span>
                <span style={{ ...revealStyle(frame, 520, 14) }}>
                  <span style={{ color: C.cyan }}>one runner</span> at a time
                </span>
                <span style={{ ...revealStyle(frame, 1284, 14) }}>reports problems, never fixes them</span>
              </div>

              <div style={{ flex: 1 }} />

              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {[
                  ["reconciliation_runs", "1 row per run · status, counters, timestamps"],
                  ["reconciliation_issues", "1 row per problem · check, entity_id, expected, actual"],
                ].map(([table, description], index) => (
                  <div
                    key={table}
                    style={{
                      ...revealStyle(frame, 540 + index * 14, 14),
                      display: "flex",
                      alignItems: "baseline",
                      gap: 12,
                      border: `1px solid ${C.border}`,
                      borderRadius: 6,
                      background: C.panelAlt,
                      padding: "9px 14px",
                      minWidth: 0,
                    }}
                  >
                    <span style={{ fontFamily: FONT_MONO, fontSize: 20, color: C.text }}>{table}</span>
                    <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>{description}</span>
                  </div>
                ))}
              </div>
            </div>
          </Panel>
        </div>

        <Panel
          title="5 INTEGRITY CHECKS · ONE PASS"
          style={{ height: 320, marginTop: 18, ...revealStyle(frame, 648, 16) }}
          headerRight={
            <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>
              read-only · same snapshot
            </span>
          }
        >
          <div style={{ display: "flex", height: "100%", padding: "14px 18px" }}>
            <div style={{ flex: 1, display: "flex", gap: 12, minWidth: 0 }}>
              {CHECKS.map((check, index) => (
                <div
                  key={check.name}
                  style={{
                    ...revealStyle(frame, [696, 780, 846, 918, 1008][index] ?? 696, 16),
                    flex: 1,
                    minWidth: 0,
                    border: `1px solid ${C.border}`,
                    borderRadius: 8,
                    background: C.panelAlt,
                    padding: "12px 13px",
                    display: "flex",
                    flexDirection: "column",
                  }}
                >
                  <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>{check.n}</span>
                  <div
                    style={{
                      fontFamily: FONT_MONO,
                      fontSize: 18,
                      color: C.text,
                      lineHeight: 1.3,
                      marginTop: 8,
                      WebkitLineClamp: 2,
                      display: "-webkit-box",
                      WebkitBoxOrient: "vertical",
                      overflow: "hidden",
                    }}
                  >
                    {check.name}
                  </div>
                  <div
                    style={{
                      fontFamily: FONT_MONO,
                      fontSize: 18,
                      color: C.faint,
                      lineHeight: 1.3,
                      marginTop: 6,
                    }}
                  >
                    {check.detail}
                  </div>
                  <div style={{ flex: 1 }} />
                  <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                    <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>check passed</span>
                    <span
                      style={{
                        width: 26,
                        height: 26,
                        borderRadius: 4,
                        border: `1px solid ${C.accent}88`,
                        background: `${C.accent}1c`,
                        color: C.accent,
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        fontSize: 18,
                        fontWeight: 700,
                      }}
                    >
                      ✓
                    </span>
                  </div>
                </div>
              ))}
            </div>

            <div
              style={{
                ...revealStyle(frame, 1250, 18),
                width: 262,
                flex: "none",
                borderLeft: `1px solid ${C.border}`,
                marginLeft: 18,
                paddingLeft: 22,
                display: "flex",
                flexDirection: "column",
                justifyContent: "center",
              }}
            >
              <div
                style={{
                  fontFamily: FONT_MONO,
                  fontSize: 48,
                  color: C.accent,
                  letterSpacing: -1,
                  lineHeight: 1.1,
                }}
              >
                {report.status}
              </div>
              <div style={{ fontFamily: FONT_MONO, fontSize: 26, color: C.text, marginTop: 4 }}>
                {fmtInt(report.issues_found)} issues
              </div>
              <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, marginTop: 8 }}>
                run #{report.id} · {elapsed.toFixed(2)}s
              </div>
              <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.muted, marginTop: 2 }}>
                {fmtInt(report.total_transfers_checked)} transfers
              </div>
            </div>
          </div>
        </Panel>
      </div>
    </SceneShell>
  );
};
