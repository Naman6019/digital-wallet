import React from "react";
import { useCurrentFrame } from "remotion";
import { phaseStyle, revealStyle } from "../anim";
import { Panel } from "../components/Panel";
import { SceneShell } from "../components/SceneShell";
import { StatusBadge } from "../components/StatusBadge";
import { ApiCall, JsonView } from "../components/Terminal";
import demo from "../data/demo";
import { firstName, fmtInt, fmtPaise } from "../format";
import { C, FONT_DISPLAY, FONT_MONO, FONT_SANS } from "../theme";
import { sceneFrames } from "../timing";

const CONSTRAINT_ROWS = [
  { condition: "new key", outcome: "201 Created · run transfer", tone: C.green },
  { condition: "same key + same body · completed", outcome: "original status + saved body", tone: C.green },
  { condition: "same key + same body · still running", outcome: "409 Conflict", tone: C.amber },
  { condition: "same key + different body", outcome: "422 Unprocessable", tone: C.red },
];

export const RetryScene: React.FC = () => {
  const frame = useCurrentFrame();
  const duration = sceneFrames("retry");

  const asha = firstName(demo.users.asha.name);
  const peer = demo.transfer.peer;
  const retry = demo.retry;
  const firstStatus = retry.replays[0]?.status_code ?? 201;
  const mismatch = retry.mismatch;

  // Narration sync: key/body 2.4–6.5 s, constraint 6.5–13.5 s, retries 14–23 s,
  // balance unchanged 23–27 s, mismatch 28–35 s.
  const attempts = [
    { label: "first attempt", at: 456, code: firstStatus, id: peer.id, note: "fresh key" },
    {
      label: "retry · same body",
      at: 556,
      code: retry.replays[0]?.status_code ?? firstStatus,
      id: retry.replays[0]?.body.id ?? peer.id,
      note: "replayed",
    },
    {
      label: "retry · same body",
      at: 624,
      code: retry.replays[1]?.status_code ?? firstStatus,
      id: retry.replays[1]?.body.id ?? peer.id,
      note: "replayed",
    },
  ];

  return (
    <SceneShell step="02" kicker="NEVER CHARGE TWICE" duration={duration}>
      <div style={{ position: "absolute", inset: 0, ...phaseStyle(frame, 0, duration + 40) }}>
        {/* request card */}
        <Panel
          title="REQUEST · POST /transfers"
          style={{ height: 188, ...revealStyle(frame, 6, 16) }}
          headerRight={
            <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>
              the client may retry on timeout
            </span>
          }
          bodyStyle={{ padding: "4px 22px 0" }}
        >
          <ApiCall
            method="POST"
            path="/transfers"
            status={firstStatus}
            at={72}
            idempotencyKey={retry.idempotency_key}
            detail={
              <JsonView
                compact
                value={retry.request}
                at={195}
                fontSize={20}
                lineHeight={1.4}
                style={{ marginTop: 2 }}
              />
            }
          />
        </Panel>

        <div style={{ display: "flex", gap: 24, marginTop: 18, flex: 1, minHeight: 0 }}>
          {/* attempts */}
          <Panel
            title="THREE ATTEMPTS · ONE TRANSFER"
            style={{ width: 980, height: 408, ...revealStyle(frame, 420, 16) }}
            headerRight={
              <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>
                Idempotency-Key: {retry.idempotency_key.slice(0, 8)}…
              </span>
            }
          >
            <div style={{ padding: "10px 22px 0", display: "flex", flexDirection: "column" }}>
              {attempts.map((attempt, index) => (
                <div
                  key={attempt.label + index}
                  style={{
                    ...revealStyle(frame, attempt.at, 14),
                    display: "flex",
                    alignItems: "center",
                    gap: 16,
                    padding: "12px 0",
                    borderBottom: `1px solid ${C.border}`,
                    minWidth: 0,
                  }}
                >
                  <span style={{ fontFamily: FONT_MONO, fontSize: 24, color: C.faint, width: 44 }}>
                    #{index + 1}
                  </span>
                  <StatusBadge value={attempt.code} />
                  <span style={{ fontFamily: FONT_MONO, fontSize: 22, color: C.text }}>
                    transfer {attempt.id}
                  </span>
                  <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>{attempt.label}</span>
                  <div style={{ flex: 1 }} />
                  <span
                    style={{
                      fontFamily: FONT_MONO,
                      fontSize: 18,
                      color: index === 0 ? C.faint : C.cyan,
                      border: `1px solid ${index === 0 ? C.border : `${C.cyan}44`}`,
                      borderRadius: 4,
                      padding: "2px 8px",
                    }}
                  >
                    {attempt.note}
                  </span>
                </div>
              ))}

              <div
                style={{
                  ...revealStyle(frame, 702, 16),
                  marginTop: 14,
                  display: "flex",
                  alignItems: "center",
                  gap: 20,
                  padding: "14px 18px",
                  border: `1px solid ${C.accent}44`,
                  borderRadius: 8,
                  background: `${C.accent}0a`,
                }}
              >
                <span style={{ fontFamily: FONT_DISPLAY, fontSize: 34, fontWeight: 600, color: C.text }}>
                  3 requests <span style={{ color: C.accent }}>→</span> 1 transfer
                </span>
                <div style={{ flex: 1 }} />
                <div style={{ textAlign: "right" }}>
                  <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>
                    {asha.toUpperCase()} BALANCE
                  </div>
                  <div style={{ fontFamily: FONT_MONO, fontSize: 26, color: C.accent }}>
                    {fmtInt(retry.balance_after)} paise <span style={{ color: C.muted, fontSize: 20 }}>· unchanged</span>
                  </div>
                </div>
              </div>
            </div>
          </Panel>

          {/* constraint table */}
          <Panel
            title="HOW THE UNIQUE CONSTRAINT DECIDES"
            style={{ flex: 1, height: 408, ...revealStyle(frame, 196, 16) }}
          >
            <div style={{ padding: "8px 22px 0", display: "flex", flexDirection: "column", flex: 1 }}>
              {CONSTRAINT_ROWS.map((row, index) => (
                <div
                  key={row.condition}
                  style={{
                    ...revealStyle(frame, 228 + index * 16, 12),
                    display: "flex",
                    alignItems: "center",
                    gap: 12,
                    padding: "12px 0",
                    borderBottom: `1px solid ${C.border}`,
                    minWidth: 0,
                  }}
                >
                  <span
                    style={{
                      width: 7,
                      height: 7,
                      borderRadius: 4,
                      background: row.tone,
                      flex: "none",
                    }}
                  />
                  <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.muted, flex: 1, minWidth: 0 }}>
                    {row.condition}
                  </span>
                  <span
                    style={{
                      fontFamily: FONT_MONO,
                      fontSize: 18,
                      color: row.tone,
                      textAlign: "right",
                      whiteSpace: "nowrap",
                    }}
                  >
                    {row.outcome}
                  </span>
                </div>
              ))}
              <div style={{ flex: 1 }} />
              <div
                style={{
                  ...revealStyle(frame, 372, 14),
                  borderTop: `1px solid ${C.border}`,
                  padding: "12px 0 14px",
                  fontFamily: FONT_MONO,
                  fontSize: 18,
                  color: C.cyan,
                  lineHeight: 1.5,
                }}
              >
                UNIQUE (user_id, idempotency_key)
                <br />
                <span style={{ color: C.faint }}>+</span> SHA-256(request body)
              </div>
            </div>
          </Panel>
        </div>

        {/* mismatch */}
        <Panel
          title="SAME KEY · DIFFERENT AMOUNT"
          style={{ height: 214, marginTop: 18, ...revealStyle(frame, 846, 16) }}
          headerRight={
            <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.red }}>
              request body fingerprint changed
            </span>
          }
        >
          <div style={{ display: "flex", alignItems: "center", gap: 26, padding: "14px 24px", flex: 1 }}>
            <div style={{ width: 360, flex: "none" }}>
              <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, letterSpacing: 1.5 }}>
                SAME KEY · NEW AMOUNT
              </div>
              <div style={{ display: "flex", alignItems: "baseline", gap: 16, marginTop: 4 }}>
                <span
                  style={{
                    fontFamily: FONT_MONO,
                    fontSize: 40,
                    color: C.muted,
                    textDecoration: "line-through",
                    textDecorationColor: C.red,
                    textDecorationThickness: 3,
                  }}
                >
                  {fmtInt(retry.request.amount)}
                </span>
                <span style={{ fontFamily: FONT_MONO, fontSize: 30, color: C.faint }}>→</span>
                <span
                  style={{
                    fontFamily: FONT_MONO,
                    fontSize: 44,
                    color: C.amber,
                    border: `1px solid ${C.amber}66`,
                    background: `${C.amber}14`,
                    borderRadius: 6,
                    padding: "0 12px",
                  }}
                >
                  {fmtInt(mismatch.request.amount)}
                </span>
              </div>
              <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, marginTop: 4 }}>
                amount paise · everything else identical
              </div>
            </div>

            <div style={{ flex: 1, minWidth: 0, ...revealStyle(frame, 948, 14) }}>
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <StatusBadge value={mismatch.status_code} />
                <span style={{ fontFamily: FONT_MONO, fontSize: 26, color: C.red, letterSpacing: -0.3 }}>
                  {mismatch.body.code}
                </span>
              </div>
              <div style={{ fontFamily: FONT_SANS, fontSize: 20, color: C.muted, marginTop: 8, lineHeight: 1.4 }}>
                {mismatch.body.message}
              </div>
            </div>

            <div
              style={{
                ...revealStyle(frame, 1014, 14),
                width: 330,
                flex: "none",
                borderLeft: `1px solid ${C.border}`,
                paddingLeft: 24,
              }}
            >
              <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, letterSpacing: 1.5 }}>
                BALANCE AFTER
              </div>
              <div style={{ fontFamily: FONT_MONO, fontSize: 38, color: C.text, marginTop: 2 }}>
                {fmtInt(mismatch.balance_after)} <span style={{ fontSize: 20, color: C.muted }}>paise</span>
              </div>
              <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.green, marginTop: 2 }}>
                no money moved
              </div>
              <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, marginTop: 2 }}>
                {fmtPaise(mismatch.balance_after)} · {asha.toLowerCase()}
              </div>
            </div>
          </div>
        </Panel>
      </div>
    </SceneShell>
  );
};
