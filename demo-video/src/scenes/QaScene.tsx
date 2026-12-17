import React from "react";
import { useCurrentFrame } from "remotion";
import { phaseStyle, revealStyle } from "../anim";
import { CodeBlock } from "../components/CodeBlock";
import { Panel } from "../components/Panel";
import { SceneShell } from "../components/SceneShell";
import { StatusBadge } from "../components/StatusBadge";
import { JsonView } from "../components/Terminal";
import demo from "../data/demo";
import { firstName, fmtInt, fmtPaise, isoDate, plural } from "../format";
import { C, FONT_DISPLAY, FONT_MONO, FONT_SANS } from "../theme";
import { sceneFrames } from "../timing";

const SQL_LINES = [
  "SELECT SUM(t.amount)",
  "FROM transfers t",
  "JOIN accounts src",
  "  ON src.id =",
  "    t.source_account_id",
  "WHERE src.user_id = %s",
  "  AND t.created_at::date BETWEEN",
  "      %s AND %s",
];

const TYPES = ["Total sent to a person", "Total received", "Largest transfer", "Number of transfers"];

export const QaScene: React.FC = () => {
  const frame = useCurrentFrame();
  const duration = sceneFrames("qa");

  const qa = demo.qa;
  const answer = qa.response;
  const injection = qa.injection_response;
  const asha = demo.users.asha;
  const rahul = demo.users.rahul;
  const ashaName = firstName(asha.name);
  const people = [asha, rahul];
  const counterparty = people.find((person) => qa.question.includes(firstName(person.name))) ?? rahul;
  const date = isoDate(demo.captured_at);
  const intent = {
    supported: answer.supported,
    type: answer.query_type,
    counterparty: firstName(counterparty.name),
    from: date,
    to: date,
  };
  const truncatedAnswer =
    injection.answer.length > 178 ? `${injection.answer.slice(0, 178)}…` : injection.answer;

  const step = (
    n: string,
    label: string,
    tone: string,
    at: number,
    children: React.ReactNode,
    width?: number,
  ) => (
    <div
      style={{
        ...revealStyle(frame, at, 16),
        flex: width ? "none" : 1,
        width,
        minWidth: 0,
        border: `1px solid ${C.border}`,
        borderRadius: 10,
        background: C.panel,
        padding: "14px 16px",
        display: "flex",
        flexDirection: "column",
        overflow: "hidden",
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
        <span
          style={{
            width: 26,
            height: 26,
            flex: "none",
            borderRadius: 13,
            background: `${tone}22`,
            border: `1px solid ${tone}88`,
            color: tone,
            fontFamily: FONT_MONO,
            fontSize: 18,
            fontWeight: 700,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          {n}
        </span>
        <span
          style={{
            fontFamily: FONT_MONO,
            fontSize: 18,
            color: tone,
            letterSpacing: 1.2,
            whiteSpace: "nowrap",
            overflow: "hidden",
            textOverflow: "ellipsis",
          }}
        >
          {label}
        </span>
      </div>
      <div style={{ marginTop: 12, flex: 1, minHeight: 0 }}>{children}</div>
    </div>
  );

  return (
    <SceneShell step="05" kicker="ASK YOUR STATEMENT IN PLAIN ENGLISH" duration={duration}>
      <div style={{ position: "absolute", inset: 0, ...phaseStyle(frame, 0, duration + 40) }}>
        <Panel
          title={`QUESTION · POST /users/${asha.id}/statement/ask`}
          style={{ height: 140, ...revealStyle(frame, 6, 16) }}
          headerRight={
            <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint }}>
              {ashaName} · user {asha.id}
            </span>
          }
        >
          <div style={{ display: "flex", alignItems: "center", gap: 24, padding: "8px 24px", flex: 1 }}>
            <div
              style={{
                fontFamily: FONT_DISPLAY,
                fontSize: 40,
                fontWeight: 600,
                letterSpacing: -0.8,
                color: C.text,
                flex: 1,
                minWidth: 0,
              }}
            >
              “{qa.question}”
            </div>
            <span
              style={{
                fontFamily: FONT_MONO,
                fontSize: 18,
                color: C.accent,
                border: `1px solid ${C.accent}55`,
                background: `${C.accent}14`,
                borderRadius: 4,
                padding: "4px 10px",
                whiteSpace: "nowrap",
              }}
            >
              {ashaName} · user {asha.id}
            </span>
          </div>
        </Panel>

        <div style={{ display: "flex", alignItems: "stretch", gap: 0, marginTop: 18, height: 390 }}>
          {step(
            "1",
            "LLM → JSON INTENT",
            C.cyan,
            226,
            <JsonView value={intent} at={238} fontSize={18} lineHeight={1.5} />,
          )}
          <div style={{ width: 34, flex: "none", display: "flex", alignItems: "center", justifyContent: "center" }}>
            <span style={{ color: C.faint, fontSize: 26 }}>→</span>
          </div>
          {step(
            "2",
            "VALIDATE",
            C.amber,
            344,
            <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.muted, lineHeight: 1.55 }}>
              <div style={{ color: C.text }}>StatementIntent(BaseModel)</div>
              <div style={{ color: C.faint, marginTop: 8 }}>supported types</div>
              <div>1 · total sent</div>
              <div>2 · total received</div>
              <div>3 · largest transfer</div>
              <div>4 · count</div>
              <div style={{ marginTop: 10, color: C.cyan, lineHeight: 1.35 }}>
                anything invalid →
                <br />
                “I can only answer…”
              </div>
            </div>,
          )}
          <div style={{ width: 34, flex: "none", display: "flex", alignItems: "center", justifyContent: "center" }}>
            <span style={{ color: C.faint, fontSize: 26 }}>→</span>
          </div>
          {step(
            "3",
            "PARAMETERIZED SQL",
            C.accent,
            434,
            <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
              <CodeBlock
                lines={SQL_LINES}
                at={444}
                fontSize={18}
                lineHeight={25}
                showLineNumbers={false}
                highlights={[{ line: 6, color: C.accent }]}
              />
              <div style={{ flex: 1 }} />
              <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.cyan, lineHeight: 1.4 }}>
                scoped to caller
                <br />
                <span style={{ color: C.faint }}>LLM never writes SQL</span>
              </div>
            </div>,
          )}
          <div style={{ width: 34, flex: "none", display: "flex", alignItems: "center", justifyContent: "center" }}>
            <span style={{ color: C.faint, fontSize: 26 }}>→</span>
          </div>
          {step(
            "4",
            "ANSWER FROM LEDGER ROWS",
            C.green,
            548,
            <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
              <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, letterSpacing: 1.2 }}>
                VALUE (PAISE)
              </div>
              <div style={{ ...revealStyle(frame, 618, 14) }}>
                <div
                  style={{
                    fontFamily: FONT_MONO,
                    fontSize: 62,
                    color: C.accent,
                    letterSpacing: -2,
                    lineHeight: 1.1,
                  }}
                >
                  {fmtPaise(answer.value_paise ?? 0)}
                </div>
                <div style={{ fontFamily: FONT_MONO, fontSize: 20, color: C.text }}>
                  {fmtInt(answer.value_paise ?? 0)} paise
                </div>
              </div>
              <div
                style={{
                  ...revealStyle(frame, 696, 14),
                  fontFamily: FONT_MONO,
                  fontSize: 20,
                  color: C.muted,
                  marginTop: 6,
                }}
              >
                {plural(answer.count ?? 0, "transfer")}
              </div>
              <div style={{ flex: 1 }} />
              <div
                style={{
                  ...revealStyle(frame, 746, 14),
                  fontFamily: FONT_MONO,
                  fontSize: 18,
                  color: C.faint,
                  lineHeight: 1.45,
                }}
              >
                transfer_ids
                <br />
                <span style={{ color: C.cyan }}>[{(answer.transfer_ids ?? []).join(", ")}]</span>
              </div>
            </div>,
          )}
        </div>

        <div
          style={{
            ...revealStyle(frame, 465, 16),
            marginTop: 16,
            height: 46,
            display: "flex",
            alignItems: "center",
            gap: 10,
          }}
        >
          <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, letterSpacing: 1.5, marginRight: 6 }}>
            SUPPORTED TYPES
          </span>
          {TYPES.map((type) => (
            <span
              key={type}
              style={{
                fontFamily: FONT_MONO,
                fontSize: 18,
                color: C.muted,
                border: `1px solid ${C.border}`,
                borderRadius: 4,
                background: C.panel,
                padding: "4px 10px",
              }}
            >
              {type}
            </span>
          ))}
        </div>

        <Panel
          title="INJECTION ATTEMPT · NOTES AND QUESTIONS ARE DATA"
          style={{ height: 202, marginTop: 12, ...revealStyle(frame, 774, 16) }}
          headerRight={<StatusBadge value={200} />}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 26, padding: "12px 24px", flex: 1 }}>
            <div style={{ width: 600, flex: "none" }}>
              <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.red, letterSpacing: 1.2 }}>
                USER INPUT
              </div>
              <div
                style={{
                  fontFamily: FONT_MONO,
                  fontSize: 24,
                  color: C.text,
                  lineHeight: 1.35,
                  marginTop: 4,
                }}
              >
                “{qa.injection_question}”
              </div>
            </div>
            <div style={{ flex: "none", color: C.faint, fontSize: 30 }}>→</div>
            <div style={{ flex: 1, minWidth: 0, ...revealStyle(frame, 930, 14) }}>
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <StatusBadge value="supported: false" color={C.green} />
                <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.cyan }}>
                  transfer_ids {JSON.stringify(injection.transfer_ids)}
                </span>
              </div>
              <div
                style={{
                  fontFamily: FONT_SANS,
                  fontSize: 18,
                  color: C.muted,
                  lineHeight: 1.4,
                  marginTop: 6,
                }}
              >
                {truncatedAnswer}
              </div>
            </div>
          </div>
          <div
            style={{
              ...revealStyle(frame, 972, 14),
              borderTop: `1px solid ${C.border}`,
              padding: "8px 24px",
              fontFamily: FONT_MONO,
              fontSize: 18,
              color: C.faint,
            }}
          >
            hijacked LLM output is still validated and scoped to the caller · the ledger is never exposed
          </div>
        </Panel>
      </div>
    </SceneShell>
  );
};
