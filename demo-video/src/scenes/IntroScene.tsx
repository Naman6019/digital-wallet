import React from "react";
import { useCurrentFrame } from "remotion";
import { phaseStyle, revealStyle, useReveal } from "../anim";
import { MoneyFlow } from "../components/MoneyFlow";
import { Panel } from "../components/Panel";
import { SceneShell } from "../components/SceneShell";
import { StatusBadge } from "../components/StatusBadge";
import { JsonView, ShellLine, TerminalBody } from "../components/Terminal";
import demo from "../data/demo";
import { firstName, fmtInt, fmtPaise } from "../format";
import { C, FONT_DISPLAY, FONT_MONO, FONT_SANS } from "../theme";
import { sceneFrames } from "../timing";

const AGENDA = [
  { n: "01", title: "One transfer, end to end", tag: "POST /transfers" },
  { n: "02", title: "Never charge twice", tag: "Idempotency-Key" },
  { n: "03", title: "Flag suspicious activity", tag: `${demo.fraud.spike_status_code} ${demo.fraud.spike_transfer.status}` },
  { n: "04", title: "Check the books every night", tag: "02:00 UTC" },
  { n: "05", title: "Ask your statement in plain English", tag: "JSON INTENT" },
];

const SERVICE_CARDS = [
  {
    index: "01",
    title: "PostgreSQL 16",
    body: "Raw SQL. Explicit row locks. Every amount is BIGINT paise — never a float.",
    tags: "accounts · ledger_entries · transfers",
  },
  {
    index: "02",
    title: "FastAPI",
    body: "15 endpoints. Idempotency-Key is required on every POST.",
    tags: "psycopg 3 · no ORM",
  },
  {
    index: "03",
    title: "Worker",
    body: "Nightly reconciliation, idempotency-key pruning and an LLM flag explainer.",
    tags: "cron 02:00 UTC · 5 checks",
  },
];

const SchemaNode: React.FC<{ table: string; relation: string }> = ({ table, relation }) => (
  <div
    style={{
      flex: 1,
      minWidth: 0,
      padding: "10px 16px",
      border: `1px solid ${C.border}`,
      borderRadius: 6,
      background: C.panelAlt,
      display: "flex",
      alignItems: "baseline",
      gap: 10,
    }}
  >
    <span style={{ fontFamily: FONT_MONO, fontSize: 20, color: C.text }}>{table}</span>
    <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.accent }}>{relation}</span>
  </div>
);

const SchemaArrow: React.FC = () => (
  <div style={{ flex: "none", width: 26, display: "flex", alignItems: "center", justifyContent: "center" }}>
    <span style={{ fontFamily: FONT_MONO, fontSize: 20, color: C.faint }}>→</span>
  </div>
);

export const IntroScene: React.FC = () => {
  const frame = useCurrentFrame();
  const duration = sceneFrames("intro");

  const ashaWallet = demo.wallets.asha;
  const rahulWallet = demo.wallets.rahul;
  const peer = demo.transfer.peer;
  const entries = demo.transfer.detail.entries;
  const debits = entries
    .filter((entry) => entry.direction === "DEBIT")
    .reduce((sum, entry) => sum + entry.amount, 0);
  const credits = entries
    .filter((entry) => entry.direction === "CREDIT")
    .reduce((sum, entry) => sum + entry.amount, 0);
  const report = demo.reconciliation.report;
  const asha = firstName(demo.users.asha.name);
  const rahul = firstName(demo.users.rahul.name);

  const titleReveal = useReveal(10, 22);
  const subtitleReveal = useReveal(34, 18);
  const monoReveal = useReveal(48, 18);

  return (
    <SceneShell step="INTRO" kicker="DOUBLE-ENTRY LEDGER BACKEND" duration={duration}>
      {/* ---------------------------------------------------------- title lockup */}
      <div style={{ position: "absolute", inset: 0, ...phaseStyle(frame, 0, 206) }}>
        <div style={{ ...titleReveal, position: "absolute", left: 0, top: 88, width: 1250 }}>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 14,
              fontFamily: FONT_MONO,
              fontSize: 18,
              letterSpacing: 3,
              color: C.muted,
              marginBottom: 26,
            }}
          >
            <div style={{ width: 10, height: 10, background: C.accent }} />
            DOUBLE-ENTRY LEDGER BACKEND
          </div>
          <div
            style={{
              fontFamily: FONT_DISPLAY,
              fontWeight: 700,
              fontSize: 146,
              lineHeight: 0.94,
              letterSpacing: -6,
              color: C.text,
            }}
          >
            Digital Wallet<span style={{ color: C.accent }}>.</span>
          </div>
          <div
            style={{
              fontFamily: FONT_SANS,
              fontSize: 44,
              color: C.muted,
              marginTop: 30,
              letterSpacing: -0.5,
            }}
          >
            Money moves once. Never twice.
          </div>
        </div>

        <div
          style={{
            ...subtitleReveal,
            position: "absolute",
            left: 0,
            top: 520,
            display: "flex",
            alignItems: "center",
            gap: 18,
          }}
        >
          <div style={{ width: 54, height: 3, background: C.accent }} />
          <div style={{ fontFamily: FONT_MONO, fontSize: 24, color: C.text }}>
            Double-entry ledger backend <span style={{ color: C.faint }}>·</span> FastAPI{" "}
            <span style={{ color: C.faint }}>·</span> PostgreSQL 16
          </div>
        </div>

        <div
          style={{
            ...monoReveal,
            position: "absolute",
            left: 0,
            bottom: 26,
            fontFamily: FONT_MONO,
            fontSize: 18,
            color: C.faint,
            letterSpacing: 1,
          }}
        >
          LEDGER SNAPSHOT · {report.status} · {fmtInt(report.issues_found)} ISSUES
        </div>

        <div
          style={{
            ...subtitleReveal,
            position: "absolute",
            right: 0,
            top: 110,
            width: 400,
            borderTop: `1px solid ${C.border}`,
          }}
        >
          {[
            ["ACCOUNTS", fmtInt(report.total_accounts_checked)],
            ["TRANSFERS", fmtInt(report.total_transfers_checked)],
            ["ENTRIES", fmtInt(report.total_entries_checked)],
            ["CHECKS", "5 · 0 issues"],
          ].map(([label, value]) => (
            <div
              key={label}
              style={{
                display: "flex",
                alignItems: "baseline",
                justifyContent: "space-between",
                padding: "14px 0",
                borderBottom: `1px solid ${C.border}`,
              }}
            >
              <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, letterSpacing: 1.5 }}>
                {label}
              </span>
              <span style={{ fontFamily: FONT_MONO, fontSize: 34, color: C.text }}>{value}</span>
            </div>
          ))}
        </div>
      </div>

      {/* ------------------------------------------------------ one command, 3 services */}
      <div style={{ position: "absolute", inset: 0, ...phaseStyle(frame, 196, 514) }}>
        <div
          style={{
            fontFamily: FONT_DISPLAY,
            fontSize: 42,
            fontWeight: 600,
            letterSpacing: -1,
            color: C.text,
            marginBottom: 16,
            ...useReveal(204, 14),
          }}
        >
          One command. Three services.
        </div>
        <div style={{ display: "flex", gap: 24, flex: 1, minHeight: 0 }}>
          <Panel
            title="ONE COMMAND"
            style={{ width: 930, height: 742, ...useReveal(212, 18) }}
            bodyStyle={{ padding: 0 }}
          >
            <TerminalBody style={{ display: "flex", flexDirection: "column" }}>
              <div style={{ marginTop: 2 }}>
                <ShellLine command="docker compose up -d --build" at={242} />
              </div>
              <div style={{ marginTop: 18, display: "flex", flexDirection: "column", gap: 2 }}>
                {[
                  ["postgres", "postgres:16", "healthy", C.green],
                  ["api", "FastAPI :8000", "up", C.green],
                  ["worker", "nightly 02:00 UTC", "up", C.green],
                ].map(([name, detail, state, color], index) => {
                  const style = revealStyle(frame, 300 + index * 14, 12);
                  return (
                    <div
                      key={name}
                      style={{
                        ...style,
                        display: "flex",
                        alignItems: "center",
                        gap: 12,
                        fontSize: 20,
                        lineHeight: 1.7,
                        padding: "2px 0",
                      }}
                    >
                      <span style={{ width: 8, height: 8, borderRadius: 4, background: color, flex: "none" }} />
                      <span style={{ width: 122, color: C.text }}>{name}</span>
                      <span style={{ flex: 1, color: C.muted }}>{detail}</span>
                      <span style={{ color, fontSize: 18 }}>{state}</span>
                    </div>
                  );
                })}
              </div>

              <div style={{ marginTop: 24, borderTop: `1px solid ${C.border}`, paddingTop: 20 }}>
                <ShellLine command="curl localhost:8000/health" at={400} />
                <div
                  style={{
                    ...useReveal(414, 14),
                    marginTop: 10,
                    display: "flex",
                    alignItems: "flex-start",
                    gap: 14,
                    marginLeft: 24,
                  }}
                >
                  <JsonView value={{ status: "ok" }} at={414} fontSize={20} lineHeight={1.5} />
                  <StatusBadge value={200} />
                </div>
              </div>

              <div
                style={{
                  ...useReveal(440, 14),
                  marginTop: 22,
                  paddingTop: 18,
                  borderTop: `1px solid ${C.border}`,
                  display: "flex",
                  flexDirection: "column",
                  gap: 6,
                  fontFamily: FONT_MONO,
                  fontSize: 18,
                  color: C.faint,
                  lineHeight: 1.5,
                }}
              >
                <span># compose project digital-wallet · 3 services up</span>
                <span># every POST that moves money carries an Idempotency-Key</span>
                <span># ledger invariant Σ debits = Σ credits, enforced at COMMIT</span>
              </div>

              <div
                style={{
                  ...useReveal(446, 14),
                  marginTop: "auto",
                  paddingTop: 18,
                  borderTop: `1px solid ${C.border}`,
                  display: "flex",
                  gap: 10,
                  flexWrap: "wrap",
                }}
              >
                {["psycopg 3", "no ORM", "Docker Compose"].map((chip) => (
                  <span
                    key={chip}
                    style={{
                      fontFamily: FONT_MONO,
                      fontSize: 18,
                      color: C.cyan,
                      border: `1px solid ${C.cyan}44`,
                      background: `${C.cyan}12`,
                      borderRadius: 4,
                      padding: "3px 10px",
                    }}
                  >
                    {chip}
                  </span>
                ))}
              </div>
            </TerminalBody>
          </Panel>

          <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 14, minWidth: 0 }}>
            {SERVICE_CARDS.map((card, index) => {
              const style = revealStyle(frame, [330, 384, 456][index] ?? 330, 16);
              return (
                <div
                  key={card.index}
                  style={{
                    ...style,
                    border: `1px solid ${C.border}`,
                    borderRadius: 10,
                    background: C.panel,
                    padding: "18px 22px",
                    flex: 1,
                    minHeight: 0,
                    display: "flex",
                    flexDirection: "column",
                    justifyContent: "center",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "baseline", gap: 14 }}>
                    <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.accent }}>{card.index}</span>
                    <span
                      style={{
                        fontFamily: FONT_DISPLAY,
                        fontSize: 32,
                        fontWeight: 600,
                        color: C.text,
                        letterSpacing: -0.5,
                      }}
                    >
                      {card.title}
                    </span>
                  </div>
                  <div style={{ fontFamily: FONT_SANS, fontSize: 20, color: C.muted, marginTop: 8, lineHeight: 1.4 }}>
                    {card.body}
                  </div>
                  <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, marginTop: 8 }}>{card.tags}</div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* --------------------------------------------------------- double-entry anatomy */}
      <div style={{ position: "absolute", inset: 0, ...phaseStyle(frame, 504, 898) }}>
        <div
          style={{
            fontFamily: FONT_DISPLAY,
            fontSize: 42,
            fontWeight: 600,
            letterSpacing: -1,
            color: C.text,
            marginBottom: 16,
            ...useReveal(512, 14),
          }}
        >
          Double-entry, in one picture.
        </div>

        <div style={{ height: 110, display: "flex", alignItems: "center" }}>
          <MoneyFlow
            at={530}
            nodes={[
              { title: `${asha} · #${ashaWallet.id}`, sub: `wallet · user ${demo.users.asha.id}` },
              { title: `${rahul} · #${rahulWallet.id}`, sub: `wallet · user ${demo.users.rahul.id}` },
            ]}
            labels={[fmtPaise(peer.amount)]}
          />
        </div>

        <Panel
          title="ledger_entries"
          style={{ marginTop: 14, height: 256, ...useReveal(592, 16) }}
          headerRight={
            <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>
              transfer #{peer.id} · {peer.type} · note "{peer.note}"
            </span>
          }
        >
          <div style={{ padding: "12px 22px 0" }}>
            <div
              style={{
                display: "flex",
                fontFamily: FONT_MONO,
                fontSize: 18,
                color: C.faint,
                letterSpacing: 1.4,
                padding: "0 0 10px",
                borderBottom: `1px solid ${C.border}`,
              }}
            >
              <span style={{ width: 150 }}>DIRECTION</span>
              <span style={{ width: 360 }}>ACCOUNT</span>
              <span style={{ flex: 1 }}>AMOUNT (PAISE)</span>
              <span style={{ width: 170, textAlign: "right" }}>ENTRY</span>
            </div>
            {entries.map((entry, index) => {
              const style = revealStyle(frame, 660 + index * 36, 12);
              const name = entry.account_id === ashaWallet.id ? asha : entry.account_id === rahulWallet.id ? rahul : "account";
              return (
                <div
                  key={entry.id}
                  style={{
                    ...style,
                    display: "flex",
                    alignItems: "center",
                    fontFamily: FONT_MONO,
                    fontSize: 22,
                    padding: "12px 0",
                    borderBottom: `1px solid ${C.border}`,
                  }}
                >
                  <span style={{ width: 150 }}>
                    <StatusBadge value={entry.direction} />
                  </span>
                  <span style={{ width: 360, color: C.text }}>
                    {entry.account_id} <span style={{ color: C.faint }}>· {name}</span>
                  </span>
                  <span style={{ flex: 1, color: C.accent, fontSize: 26 }}>{fmtInt(entry.amount)}</span>
                  <span style={{ width: 170, textAlign: "right", color: C.faint, fontSize: 18 }}>#{entry.id}</span>
                </div>
              );
            })}
            <div
              style={{
                ...useReveal(730, 14),
                display: "flex",
                alignItems: "center",
                fontFamily: FONT_MONO,
                fontSize: 20,
                paddingTop: 12,
              }}
            >
              <span style={{ color: C.muted }}>Σ debits</span>
              <span style={{ color: C.accent, marginLeft: 12, fontSize: 24 }}>{fmtInt(debits)}</span>
              <span style={{ color: C.faint, margin: "0 22px" }}>=</span>
              <span style={{ color: C.muted }}>Σ credits</span>
              <span style={{ color: C.accent, marginLeft: 12, fontSize: 24 }}>{fmtInt(credits)}</span>
              <div style={{ flex: 1 }} />
              <span style={{ color: C.green, fontSize: 18 }}>balanced at COMMIT</span>
            </div>
          </div>
        </Panel>

        <div
          style={{
            ...useReveal(760, 14),
            marginTop: 14,
            height: 62,
            display: "flex",
            alignItems: "center",
            gap: 14,
            padding: "0 20px",
            background: `${C.accent}0d`,
            border: `1px solid ${C.accent}33`,
            borderRadius: 8,
            fontFamily: FONT_MONO,
          }}
        >
          <div style={{ width: 4, height: 32, background: C.accent }} />
          <span style={{ fontSize: 34, color: C.text }}>
            Σ debits <span style={{ color: C.accent }}>{fmtInt(debits)}</span>
            <span style={{ color: C.faint, margin: "0 20px" }}>=</span>Σ credits{" "}
            <span style={{ color: C.accent }}>{fmtInt(credits)}</span>
          </span>
          <div style={{ flex: 1 }} />
          <span style={{ fontSize: 18, color: C.muted }}>the invariant every check defends</span>
        </div>

        <div style={{ ...useReveal(800, 12), marginTop: 12, display: "flex", gap: 10 }}>
          {["BIGINT paise", "append-only (DB trigger)", "CHECK balance >= 0", "balanced at COMMIT"].map((chip) => (
            <span
              key={chip}
              style={{
                fontFamily: FONT_MONO,
                fontSize: 18,
                color: C.muted,
                border: `1px solid ${C.border}`,
                background: C.panel,
                borderRadius: 4,
                padding: "3px 10px",
              }}
            >
              {chip}
            </span>
          ))}
        </div>

        <div style={{ ...useReveal(840, 14), marginTop: 14, display: "flex", alignItems: "center", gap: 0 }}>
          <SchemaNode table="users" relation="1—N" />
          <SchemaArrow />
          <SchemaNode table="accounts" relation="1—N" />
          <SchemaArrow />
          <SchemaNode table="ledger_entries" relation="" />
          <div style={{ width: 22 }} />
          <SchemaNode table="transfers" relation="1—N" />
          <SchemaArrow />
          <SchemaNode table="ledger_entries" relation="" />
          <div style={{ width: 22 }} />
          <SchemaNode table="accounts" relation="1—N" />
          <SchemaArrow />
          <SchemaNode table="transfers" relation="" />
        </div>
      </div>

      {/* ---------------------------------------------------------------- five flows */}
      <div style={{ position: "absolute", inset: 0, ...phaseStyle(frame, 884, duration + 40) }}>
        <div style={{ display: "flex", height: "100%", minWidth: 0 }}>
          <div style={{ width: 600, flex: "none", paddingRight: 46, ...useReveal(892, 18) }}>
            <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.accent, letterSpacing: 3 }}>AGENDA</div>
            <div
              style={{
                fontFamily: FONT_DISPLAY,
                fontSize: 76,
                fontWeight: 600,
                lineHeight: 0.98,
                letterSpacing: -3,
                color: C.text,
                marginTop: 20,
              }}
            >
              Five flows.
              <br />
              One ledger.
            </div>
            <div style={{ fontFamily: FONT_SANS, fontSize: 21, color: C.muted, lineHeight: 1.5, marginTop: 26 }}>
              Every id, amount and balance in this video was captured from a real run against the running stack.
            </div>
            <div style={{ marginTop: 36, fontFamily: FONT_MONO, fontSize: 18, color: C.faint, lineHeight: 1.7 }}>
              <div>$ python scripts/capture_demo.py</div>
              <div style={{ color: C.faint }}>→ src/data/demo.json</div>
            </div>
          </div>

          <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>
            {AGENDA.map((row, index) => {
              const style = revealStyle(frame, [948, 978, 1008, 1044, 1092][index] ?? 948, 16);
              return (
                <div
                  key={row.n}
                  style={{
                    ...style,
                    flex: 1,
                    minHeight: 0,
                    display: "flex",
                    alignItems: "center",
                    borderTop: index === 0 ? `1px solid ${C.borderBright}` : `1px solid ${C.border}`,
                    borderBottom: index === AGENDA.length - 1 ? `1px solid ${C.borderBright}` : undefined,
                    gap: 24,
                  }}
                >
                  <span
                    style={{
                      fontFamily: FONT_MONO,
                      fontSize: 22,
                      color: index === 0 ? C.accent : C.faint,
                      width: 52,
                      flex: "none",
                    }}
                  >
                    {row.n}
                  </span>
                  <span
                    style={{
                      fontFamily: FONT_DISPLAY,
                      fontSize: 38,
                      fontWeight: 600,
                      color: C.text,
                      letterSpacing: -0.8,
                      flex: 1,
                      minWidth: 0,
                    }}
                  >
                    {row.title}
                  </span>
                  <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>{row.tag}</span>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </SceneShell>
  );
};
