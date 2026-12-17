import React from "react";
import { useCurrentFrame } from "remotion";
import { countBetween, phaseStyle, revealStyle } from "../anim";
import { CodeBlock } from "../components/CodeBlock";
import { MoneyFlow } from "../components/MoneyFlow";
import { Panel } from "../components/Panel";
import { SceneShell } from "../components/SceneShell";
import { StatusBadge } from "../components/StatusBadge";
import { ApiCall, KV, TerminalBody } from "../components/Terminal";
import demo from "../data/demo";
import { firstName, fmtInt, fmtPaise, isoTime } from "../format";
import { C, FONT_DISPLAY, FONT_MONO, FONT_SANS } from "../theme";
import { sceneFrames } from "../timing";

const CODE_LINES = [
  'def execute_peer_transfer(conn, *, from_wallet_id: int, to_wallet_id: int,',
  '                          amount: int, note: str | None = None) -> dict[str, Any]:',
  '    """Move money between two user wallets using ascending SELECT ... FOR UPDATE locks."""',
  "    if from_wallet_id == to_wallet_id:",
  '        raise AppError(422, "SAME_ACCOUNT", "Wallets must differ")',
  "",
  "    with conn.transaction():",
  "        with conn.cursor() as cur:",
  "            locked = _lock_accounts_ordered(cur, [from_wallet_id, to_wallet_id])",
  "            src = locked.get(from_wallet_id)",
  "            dst = locked.get(to_wallet_id)",
  "            # ... 404 / INVALID_ACCOUNT / WALLET_INACTIVE checks (elided)",
  '            if src["balance"] < amount:',
  '                raise AppError(422, "INSUFFICIENT_FUNDS", ...)',
  "            decision_status, triggered_rules = evaluate_peer_transfer_risk(...)",
  "            return _record_double_entry(",
  '                cur, transfer_type="PEER_TRANSFER", status=decision_status,',
  '                amount=amount, source_account_id=from_wallet_id, ...)',
];

const LOCK_SQL = [
  "SELECT id, user_id, account_kind, balance",
  "FROM accounts",
  "WHERE id = ANY(%s)",
  "ORDER BY id ASC",
  "FOR UPDATE",
];

const Callout: React.FC<{
  n: string;
  color: string;
  title: string;
  body: string;
  style?: React.CSSProperties;
}> = ({ n, color, title, body, style }) => (
  <div
    style={{
      ...style,
      display: "flex",
      gap: 14,
      padding: "14px 16px",
      border: `1px solid ${C.border}`,
      borderRadius: 8,
      background: C.panelAlt,
    }}
  >
    <div
      style={{
        flex: "none",
        width: 28,
        height: 28,
        borderRadius: 14,
        background: `${color}22`,
        border: `1px solid ${color}88`,
        color,
        fontFamily: FONT_MONO,
        fontWeight: 700,
        fontSize: 18,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
      }}
    >
      {n}
    </div>
    <div style={{ minWidth: 0 }}>
      <div style={{ fontFamily: FONT_MONO, fontSize: 18, color, letterSpacing: 1.2 }}>{title}</div>
      <div style={{ fontFamily: FONT_SANS, fontSize: 18, color: C.muted, lineHeight: 1.4, marginTop: 4 }}>{body}</div>
    </div>
  </div>
);

export const TransferScene: React.FC = () => {
  const frame = useCurrentFrame();
  const duration = sceneFrames("transfer");

  const asha = demo.users.asha;
  const rahul = demo.users.rahul;
  const ashaWallet = demo.wallets.asha;
  const rahulWallet = demo.wallets.rahul;
  const topup = demo.transfer.topup;
  const peer = demo.transfer.peer;
  const entries = demo.transfer.detail.entries;
  const statusHistory = demo.transfer.detail.status_history;
  const balances = demo.transfer.balances;
  const created = demo.transfer.detail.transfer;
  const ashaName = firstName(asha.name);
  const rahulName = firstName(rahul.name);

  const debitSum = entries.filter((e) => e.direction === "DEBIT").reduce((n, e) => n + e.amount, 0);
  const creditSum = entries.filter((e) => e.direction === "CREDIT").reduce((n, e) => n + e.amount, 0);

  // Narration sync: top-up lands at "one lakh paise" (~9.2 s), Asha's drop at "balance drops to..."
  // (~20 s) and Rahul's rise at "Rahul's rises to..." (~22 s).
  const ashaValue =
    frame < 566
      ? countBetween(frame, 0, balances.after_topup.asha, 218, 276)
      : countBetween(frame, balances.after_topup.asha, balances.after_peer.asha, 566, 600);
  const rahulValue = countBetween(frame, 0, balances.after_peer.rahul, 660, 702);

  const balanceCard = (
    name: string,
    walletId: number,
    userId: number,
    value: number,
    settledPaise: number,
    at: number,
    accent: string,
  ) => (
    <div
      style={{
        ...revealStyle(frame, at, 16),
        border: `1px solid ${C.border}`,
        borderRadius: 10,
        background: C.panel,
        padding: "20px 24px 18px",
        position: "relative",
        overflow: "hidden",
      }}
    >
      <div style={{ position: "absolute", left: 0, top: 0, bottom: 0, width: 3, background: accent }} />
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <span style={{ width: 8, height: 8, borderRadius: 4, background: accent }} />
        <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.muted, letterSpacing: 2 }}>
          {name.toUpperCase()} · WALLET {walletId}
        </span>
        <div style={{ flex: 1 }} />
        <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>user {userId}</span>
      </div>
      <div
        style={{
          fontFamily: FONT_MONO,
          fontSize: 92,
          lineHeight: 1.1,
          color: C.text,
          marginTop: 10,
          letterSpacing: -3,
        }}
      >
        {fmtPaise(value)}
      </div>
      <div style={{ display: "flex", alignItems: "baseline", gap: 10, marginTop: 4 }}>
        <span style={{ fontFamily: FONT_MONO, fontSize: 20, color: accent }}>{fmtInt(settledPaise)} paise</span>
        <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>settled in the ledger</span>
      </div>
    </div>
  );

  return (
    <SceneShell step="01" kicker="ONE TRANSFER, END TO END" duration={duration}>
      {/* -------------------------------------------------------------- Beat A: API + balances */}
      <div style={{ position: "absolute", inset: 0, ...phaseStyle(frame, 0, 752) }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: 16, marginBottom: 14 }}>
          <span
            style={{
              fontFamily: FONT_DISPLAY,
              fontSize: 40,
              fontWeight: 600,
              letterSpacing: -1,
              color: C.text,
              ...revealStyle(frame, 6, 14),
            }}
          >
            A real captured run.
          </span>
          <span style={{ ...revealStyle(frame, 18, 14), fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>
            {demo.captured_at.slice(0, 10)} · {isoTime(demo.captured_at)} · {demo.base_url}
          </span>
        </div>

        <div style={{ display: "flex", gap: 24, flex: 1, minHeight: 0 }}>
          <Panel
            title="API · REAL CAPTURED RUN"
            style={{ width: 930, height: 780, ...revealStyle(frame, 10, 18) }}
            bodyStyle={{ padding: 0 }}
            headerRight={<span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>{demo.retry.replays[0].status_code} Created</span>}
          >
            <TerminalBody style={{ display: "flex", flexDirection: "column" }}>
              <div style={{ marginBottom: 4 }}>
                <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, letterSpacing: 1 }}>
                  $ base_url {demo.base_url}
                </span>
              </div>

              <ApiCall
                method="POST"
                path="/users"
                status={demo.retry.replays[0].status_code}
                at={82}
                detail={
                  <>
                    {asha.name} <span style={{ color: C.faint }}>·</span> id {asha.id}{" "}
                    <span style={{ color: C.faint }}>·</span> kyc {asha.kyc_status}
                  </>
                }
              />
              <ApiCall
                method="POST"
                path="/users"
                status={demo.retry.replays[0].status_code}
                at={112}
                detail={
                  <>
                    {rahul.name} <span style={{ color: C.faint }}>·</span> id {rahul.id}{" "}
                    <span style={{ color: C.faint }}>·</span> kyc {rahul.kyc_status}
                  </>
                }
              />
              <ApiCall
                method="POST"
                path={`/users/${asha.id}/wallets`}
                status={demo.retry.replays[0].status_code}
                at={152}
                detail={
                  <>
                    wallet {ashaWallet.id} <span style={{ color: C.faint }}>·</span> {ashaWallet.wallet_type}{" "}
                    <span style={{ color: C.faint }}>·</span> {ashaWallet.currency}
                  </>
                }
              />
              <ApiCall
                method="POST"
                path={`/users/${rahul.id}/wallets`}
                status={demo.retry.replays[0].status_code}
                at={176}
                detail={
                  <>
                    wallet {rahulWallet.id} <span style={{ color: C.faint }}>·</span> {rahulWallet.wallet_type}{" "}
                    <span style={{ color: C.faint }}>·</span> {rahulWallet.currency}
                  </>
                }
              />
              <ApiCall
                method="POST"
                path="/transfers/topup"
                status={demo.retry.replays[0].status_code}
                at={210}
                detail={
                  <span style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                    <span>
                      wallet {topup.destination_account_id} · {fmtInt(topup.amount)} paise
                    </span>
                    <span style={{ color: C.faint }}>·</span>
                    <StatusBadge value={topup.status} />
                    <span style={{ color: C.faint }}>transfer #{topup.id}</span>
                  </span>
                }
              />
              <ApiCall
                method="POST"
                path="/transfers"
                status={demo.retry.replays[0].status_code}
                at={424}
                idempotencyKey={demo.transfer.idempotency_key}
                detail={
                  <span style={{ display: "flex", alignItems: "center", gap: 10 }}>
                    <span>{peer.type}</span>
                    <StatusBadge value={peer.status} />
                    <span style={{ color: C.faint }}>transfer #{peer.id}</span>
                  </span>
                }
              >
                <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.muted }}>
                  from {peer.source_account_id} <span style={{ color: C.accent }}>→</span> to{" "}
                  {peer.destination_account_id} · <span style={{ color: C.accent }}>{fmtInt(peer.amount)}</span> paise · note
                  "{peer.note}"
                </span>
              </ApiCall>

              <div style={{ flex: 1 }} />
              <div
                style={{
                  ...revealStyle(frame, 620, 14),
                  borderTop: `1px solid ${C.border}`,
                  paddingTop: 14,
                  display: "flex",
                  alignItems: "center",
                  gap: 14,
                  fontFamily: FONT_MONO,
                  fontSize: 18,
                  color: C.muted,
                }}
              >
                <span style={{ color: C.accent }}>6 requests</span>
                <span style={{ color: C.faint }}>·</span>
                <span>two users, two wallets, one top-up, one peer transfer</span>
                <div style={{ flex: 1 }} />
                <StatusBadge value="COMPLETED" />
              </div>
            </TerminalBody>
          </Panel>

          <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 16, minWidth: 0 }}>
            {balanceCard(ashaName, ashaWallet.id, asha.id, ashaValue, Math.round(ashaValue), 150, C.accent)}
            {balanceCard(rahulName, rahulWallet.id, rahul.id, rahulValue, Math.round(rahulValue), 172, C.cyan)}

            <div
              style={{
                ...revealStyle(frame, 520, 16),
                marginTop: "auto",
                border: `1px solid ${C.border}`,
                borderRadius: 10,
                background: C.panel,
                padding: "16px 22px 12px",
              }}
            >
              <div
                style={{
                  fontFamily: FONT_MONO,
                  fontSize: 18,
                  color: C.faint,
                  letterSpacing: 1.6,
                  marginBottom: 4,
                }}
              >
                MONEY FLOW · {fmtPaise(topup.amount)} IN, {fmtPaise(peer.amount)} ACROSS
              </div>
              <MoneyFlow
                at={540}
                nodes={[
                  { title: "CASH_IN", sub: "system account", color: C.cyan },
                  { title: `${ashaName} · #${ashaWallet.id}`, sub: `user ${asha.id}`, color: C.accent },
                  { title: `${rahulName} · #${rahulWallet.id}`, sub: `user ${rahul.id}`, color: C.cyan },
                ]}
                labels={[fmtPaise(topup.amount), fmtPaise(peer.amount)]}
              />
            </div>
          </div>
        </div>
      </div>

      {/* -------------------------------------------------------- Beat C: the code path (narration 25–45 s) */}
      <div style={{ position: "absolute", inset: 0, ...phaseStyle(frame, 744, 1372) }}>
        <Panel
          title="app/services/transfers.py · execute_peer_transfer"
          style={{ height: 838, ...revealStyle(frame, 752, 16) }}
          headerRight={
            <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.muted }}>
              {ashaWallet.id} → {rahulWallet.id} · {fmtInt(peer.amount)} paise
            </span>
          }
        >
          <div style={{ display: "flex", gap: 26, padding: "20px 24px", flex: 1, minHeight: 0 }}>
            <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>
              <CodeBlock
                lines={CODE_LINES}
                at={764}
                fontSize={21}
                lineHeight={31}
                highlights={[
                  { line: 7, color: C.accent, label: "1" },
                  { line: 13, color: C.amber, label: "3" },
                  { line: 16, color: C.accent },
                ]}
              />
              <div style={{ flex: 1 }} />
              <div
                style={{
                  ...revealStyle(frame, 1340, 14),
                  borderTop: `1px solid ${C.border}`,
                  paddingTop: 14,
                  display: "flex",
                  alignItems: "center",
                  gap: 14,
                  fontFamily: FONT_MONO,
                  fontSize: 18,
                  color: C.muted,
                }}
              >
                <span style={{ color: C.accent }}>Read Committed</span>
                <span style={{ color: C.faint }}>+</span>
                <span>explicit row locks</span>
                <span style={{ color: C.faint }}>·</span>
                <span style={{ color: C.cyan }}>lock order = ascending account_id</span>
                <div style={{ flex: 1 }} />
                <span style={{ color: C.faint }}>no lost updates, no deadlocks</span>
              </div>
            </div>

            <div style={{ width: 500, flex: "none", display: "flex", flexDirection: "column", gap: 12 }}>
              <Callout
                n="1"
                color={C.accent}
                title="ALL OR NOTHING"
                body="Transfer row, both ledger entries and both balances commit together — or none of them do."
                style={revealStyle(frame, 800, 16)}
              />
              <Callout
                n="2"
                color={C.cyan}
                title="LOCK IN ID ORDER"
                body="Both account rows are locked in ascending id order, so opposite transfers cannot deadlock."
                style={revealStyle(frame, 852, 16)}
              />
              <Callout
                n="3"
                color={C.amber}
                title="RE-CHECK UNDER THE LOCK"
                body="The balance is re-read after the lock; the insert + DEBIT/CREDIT + UPDATEs happen atomically."
                style={revealStyle(frame, 1002, 16)}
              />

              <div
                style={{
                  ...revealStyle(frame, 890, 16),
                  border: `1px solid ${C.cyan}44`,
                  borderRadius: 8,
                  background: `${C.cyan}0a`,
                  padding: "12px 16px",
                  marginTop: "auto",
                }}
              >
                <div
                  style={{
                    fontFamily: FONT_MONO,
                    fontSize: 18,
                    color: C.cyan,
                    letterSpacing: 1.6,
                    marginBottom: 6,
                  }}
                >
                  _lock_accounts_ordered
                </div>
                <CodeBlock
                  lines={LOCK_SQL}
                  at={898}
                  fontSize={18}
                  lineHeight={24}
                  highlights={[{ line: 4, color: C.cyan, label: "2" }]}
                />
              </div>
            </div>
          </div>
        </Panel>
      </div>

      {/* -------------------------------------------------------- Beat B: ledger + audit (narration 45.5–52 s) */}
      <div style={{ position: "absolute", inset: 0, ...phaseStyle(frame, 1340, duration + 40) }}>
        <Panel
          title={`TRANSFER #${peer.id} · LEDGER + AUDIT`}
          style={{ height: 838, ...revealStyle(frame, 1370, 16) }}
          headerRight={
            <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>
              read from GET /transfers/{peer.id}
            </span>
          }
        >
          <div style={{ display: "flex", gap: 30, padding: "22px 24px 20px", flex: 1, minHeight: 0 }}>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 18 }}>
                {[
                  ["type", created.type],
                  ["note", created.note],
                  ["currency", created.currency],
                  ["initiated_by", `user:${created.initiated_by_user_id}`],
                ].map(([label, value], index) => (
                  <span
                    key={label}
                    style={{
                      ...revealStyle(frame, 1380 + index * 6, 12),
                      fontFamily: FONT_MONO,
                      fontSize: 18,
                      color: C.muted,
                      border: `1px solid ${C.border}`,
                      borderRadius: 4,
                      padding: "3px 10px",
                    }}
                  >
                    {label} <span style={{ color: C.text }}>{String(value)}</span>
                  </span>
                ))}
              </div>

              <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, letterSpacing: 2 }}>
                ledger_entries · append-only
              </div>
              <div
                style={{
                  marginTop: 10,
                  border: `1px solid ${C.border}`,
                  borderRadius: 8,
                  overflow: "hidden",
                }}
              >
                <div
                  style={{
                    display: "flex",
                    padding: "10px 16px",
                    background: C.panelAlt,
                    borderBottom: `1px solid ${C.border}`,
                    fontFamily: FONT_MONO,
                    fontSize: 18,
                    color: C.faint,
                    letterSpacing: 1.2,
                  }}
                >
                  <span style={{ width: 160 }}>DIRECTION</span>
                  <span style={{ flex: 1 }}>ACCOUNT</span>
                  <span style={{ width: 240, textAlign: "right" }}>AMOUNT (PAISE)</span>
                </div>
                {entries.map((entry, index) => (
                  <div
                    key={entry.id}
                    style={{
                      ...revealStyle(frame, 1392 + index * 18, 14),
                      display: "flex",
                      alignItems: "center",
                      padding: "20px 16px",
                      borderBottom: `1px solid ${C.border}`,
                      fontFamily: FONT_MONO,
                      fontSize: 24,
                    }}
                  >
                    <span style={{ width: 160 }}>
                      <StatusBadge value={entry.direction} />
                    </span>
                    <span style={{ flex: 1, color: C.text }}>
                      account {entry.account_id}{" "}
                      <span style={{ color: C.faint, fontSize: 18 }}>entry #{entry.id}</span>
                    </span>
                    <span
                      style={{
                        width: 240,
                        textAlign: "right",
                        color: entry.direction === "DEBIT" ? C.amber : C.green,
                        fontSize: 30,
                      }}
                    >
                      {entry.direction === "DEBIT" ? "−" : "+"}
                      {fmtInt(entry.amount)}
                    </span>
                  </div>
                ))}
                <div
                  style={{
                    ...revealStyle(frame, 1426, 14),
                    display: "flex",
                    alignItems: "center",
                    padding: "16px",
                    fontFamily: FONT_MONO,
                    fontSize: 22,
                    background: C.panelAlt,
                  }}
                >
                  <span style={{ color: C.muted }}>Σ debits {fmtInt(debitSum)}</span>
                  <span style={{ color: C.faint, margin: "0 18px" }}>=</span>
                  <span style={{ color: C.muted }}>Σ credits {fmtInt(creditSum)}</span>
                  <div style={{ flex: 1 }} />
                  <span style={{ color: C.green, fontSize: 18 }}>balanced · 2 entries</span>
                </div>
              </div>

              <div
                style={{
                  ...revealStyle(frame, 1438, 14),
                  marginTop: 22,
                  display: "flex",
                  alignItems: "center",
                  gap: 18,
                  fontFamily: FONT_MONO,
                  fontSize: 18,
                  color: C.muted,
                }}
              >
                <span style={{ color: C.accent }}>POSTED ONCE</span>
                <span style={{ color: C.faint }}>·</span>
                <span>one transfer row, two entries, two balance updates — one transaction</span>
              </div>

              <div
                style={{
                  ...revealStyle(frame, 1430, 16),
                  marginTop: 20,
                  border: `1px solid ${C.border}`,
                  borderRadius: 8,
                  overflow: "hidden",
                }}
              >
                <div
                  style={{
                    display: "flex",
                    padding: "9px 16px",
                    background: C.panelAlt,
                    borderBottom: `1px solid ${C.border}`,
                    fontFamily: FONT_MONO,
                    fontSize: 18,
                    color: C.faint,
                    letterSpacing: 1.4,
                  }}
                >
                  <span style={{ flex: 1 }}>BALANCES AT COMMIT</span>
                  <span style={{ width: 180, textAlign: "right" }}>BEFORE</span>
                  <span style={{ width: 180, textAlign: "right" }}>AFTER</span>
                </div>
                {[
                  {
                    name: `${ashaName} · ${ashaWallet.id}`,
                    before: balances.after_topup.asha,
                    after: balances.after_peer.asha,
                    color: C.accent,
                  },
                  {
                    name: `${rahulName} · ${rahulWallet.id}`,
                    before: balances.after_topup.rahul,
                    after: balances.after_peer.rahul,
                    color: C.cyan,
                  },
                ].map((row, index) => (
                  <div
                    key={row.name}
                    style={{
                      ...revealStyle(frame, 1438 + index * 8, 12),
                      display: "flex",
                      alignItems: "baseline",
                      padding: "12px 16px",
                      borderTop: index === 0 ? undefined : `1px solid ${C.border}`,
                      fontFamily: FONT_MONO,
                      fontSize: 21,
                    }}
                  >
                    <span style={{ flex: 1, color: C.text }}>{row.name}</span>
                    <span style={{ width: 180, textAlign: "right", color: C.faint, fontSize: 19 }}>
                      {fmtInt(row.before)}
                    </span>
                    <span style={{ width: 180, textAlign: "right", color: row.color }}>{fmtInt(row.after)}</span>
                  </div>
                ))}
              </div>
            </div>

            <div style={{ width: 640, flex: "none", display: "flex", flexDirection: "column", gap: 18 }}>
              <div
                style={{
                  ...revealStyle(frame, 1462, 16),
                  border: `1px solid ${C.border}`,
                  borderRadius: 8,
                  background: C.panelAlt,
                  padding: "18px 20px",
                }}
              >
                <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, letterSpacing: 2 }}>
                  transfer_status_logs
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 12, marginTop: 20 }}>
                  <span
                    style={{
                      fontFamily: FONT_MONO,
                      fontSize: 20,
                      color: C.faint,
                      border: `1px dashed ${C.borderBright}`,
                      borderRadius: 4,
                      padding: "2px 10px",
                    }}
                  >
                    NULL
                  </span>
                  <div style={{ flex: 1, height: 1, background: C.accent, opacity: 0.7 }} />
                  <span style={{ color: C.accent, fontFamily: FONT_MONO, fontSize: 28 }}>→</span>
                  <div style={{ flex: 1, height: 1, background: C.accent, opacity: 0.7 }} />
                  <StatusBadge value={statusHistory[0]?.to_status ?? created.status} />
                </div>
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    marginTop: 18,
                    fontFamily: FONT_MONO,
                    fontSize: 18,
                    color: C.muted,
                  }}
                >
                  <span>changed_by user:{created.initiated_by_user_id}</span>
                  <span style={{ color: C.faint }}>{isoTime(statusHistory[0]?.changed_at ?? created.created_at)}</span>
                </div>
              </div>

              <div
                style={{
                  ...revealStyle(frame, 1404, 16),
                  border: `1px solid ${C.border}`,
                  borderRadius: 8,
                  background: C.panelAlt,
                  padding: "18px 20px",
                  display: "flex",
                  flexDirection: "column",
                  gap: 14,
                }}
              >
                <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, letterSpacing: 2 }}>
                  balances after commit
                </div>
                <KV label={`${ashaName.toUpperCase()} · ${ashaWallet.id}`} value={`${fmtInt(balances.after_peer.asha)} paise`} color={C.accent} />
                <KV label={`${rahulName.toUpperCase()} · ${rahulWallet.id}`} value={`${fmtInt(balances.after_peer.rahul)} paise`} color={C.cyan} />
                <div style={{ height: 1, background: C.border }} />
                <KV label="DELTA" value={`${ashaName} −${fmtInt(peer.amount)} · ${rahulName} +${fmtInt(peer.amount)}`} size={18} color={C.muted} />
              </div>

              <div
                style={{
                  ...revealStyle(frame, 1448, 16),
                  border: `1px solid ${C.border}`,
                  borderRadius: 8,
                  background: C.panelAlt,
                  padding: "18px 20px",
                  fontFamily: FONT_MONO,
                  fontSize: 18,
                  color: C.muted,
                  lineHeight: 1.6,
                  marginTop: "auto",
                }}
              >
                <div style={{ color: C.accent, letterSpacing: 2, marginBottom: 6 }}>AUDIT RULE</div>
                every status change is a row.
                <br />
                every row names who changed it.
              </div>
            </div>
          </div>
        </Panel>
      </div>
    </SceneShell>
  );
};
