import React from "react";
import { useCurrentFrame } from "remotion";
import { phaseStyle, revealStyle, useReveal } from "../anim";
import { Panel } from "../components/Panel";
import { SceneShell } from "../components/SceneShell";
import demo from "../data/demo";
import { fmtInt } from "../format";
import { C, FONT_DISPLAY, FONT_MONO, FONT_SANS } from "../theme";
import { sceneFrames } from "../timing";

const HARD_TESTS = [
  "20× stampede · parallel idempotency",
  "10,000-transfer corruption",
  "prompt injection",
  "double-entry invariants",
];

export const OutroScene: React.FC = () => {
  const frame = useCurrentFrame();
  const duration = sceneFrames("outro");
  const tests = demo.tests;
  const passed = useReveal(24, 18);
  const closing = useReveal(540, 20);

  return (
    <SceneShell step="WRAP" kicker="WRAP-UP" duration={duration}>
      <div style={{ position: "absolute", inset: 0, ...phaseStyle(frame, 0, duration + 40) }}>
        <div style={{ display: "flex", gap: 60, height: 600, minWidth: 0 }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div
              style={{
                ...revealStyle(frame, 6, 14),
                fontFamily: FONT_MONO,
                fontSize: 18,
                color: C.accent,
                letterSpacing: 3,
              }}
            >
              TEST SUITE · {tests.command}
            </div>
            <div
              style={{
                ...passed,
                fontFamily: FONT_DISPLAY,
                fontSize: 148,
                fontWeight: 700,
                lineHeight: 0.98,
                letterSpacing: -6,
                color: C.accent,
                marginTop: 14,
                whiteSpace: "nowrap",
              }}
            >
              {tests.passed} passed
            </div>
            <div
              style={{
                ...revealStyle(frame, 52, 16),
                fontFamily: FONT_MONO,
                fontSize: 24,
                color: C.text,
                marginTop: 10,
              }}
            >
              <span style={{ color: C.faint }}>$</span> {tests.command}{" "}
              <span style={{ color: C.faint }}>→</span>{" "}
              <span style={{ color: C.green }}>{tests.passed} passed</span>{" "}
              <span style={{ color: C.faint }}>·</span>{" "}
              <span style={{ color: C.muted }}>{tests.failed} failed</span>
            </div>

            <div
              style={{
                ...revealStyle(frame, 74, 16),
                marginTop: 30,
                display: "flex",
                flexDirection: "column",
                gap: 9,
                width: 720,
              }}
            >
              {HARD_TESTS.map((test, index) => (
                <div
                  key={test}
                  style={{
                    ...revealStyle(frame, [78, 180, 244, 282][index] ?? 78, 12),
                    display: "flex",
                    alignItems: "center",
                    gap: 10,
                    fontFamily: FONT_MONO,
                    fontSize: 18,
                    color: C.muted,
                    minWidth: 0,
                  }}
                >
                  <span
                    style={{
                      flex: "none",
                      width: 22,
                      height: 22,
                      borderRadius: 3,
                      border: `1px solid ${C.accent}88`,
                      background: `${C.accent}18`,
                      color: C.accent,
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      fontSize: 16,
                      fontWeight: 700,
                    }}
                  >
                    ✓
                  </span>
                  <span>{test}</span>
                </div>
              ))}
            </div>

            <div
              style={{
                ...revealStyle(frame, 300, 16),
                marginTop: 34,
                display: "flex",
                alignItems: "center",
                gap: 14,
                fontFamily: FONT_MONO,
                fontSize: 18,
                color: C.faint,
              }}
            >
              <span style={{ color: C.muted }}>the invariant holds</span>
              <div style={{ width: 80, height: 1, background: C.border }} />
              <span>Σ debits = Σ credits, every night</span>
            </div>
          </div>

          <Panel
            title="BUILD IT YOURSELF"
            style={{ width: 760, height: 560, ...revealStyle(frame, 284, 18) }}
            tick
          >
            <div style={{ padding: "24px 26px", display: "flex", flexDirection: "column", height: "100%" }}>
              <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, letterSpacing: 1.6 }}>
                REPOSITORY
              </div>
              <div
                style={{
                  fontFamily: FONT_MONO,
                  fontSize: 27,
                  color: C.accent,
                  marginTop: 8,
                  letterSpacing: -0.4,
                  overflowWrap: "anywhere",
                }}
              >
                github.com/namanmanocha19/digital-wallet
              </div>

              <div style={{ height: 1, background: C.border, margin: "22px 0" }} />

              <div style={{ ...revealStyle(frame, 324, 14), fontFamily: FONT_MONO, fontSize: 18, color: C.faint, letterSpacing: 1.6 }}>
                START
              </div>
              <div
                style={{
                  ...revealStyle(frame, 330, 14),
                  fontFamily: FONT_MONO,
                  fontSize: 21,
                  color: C.text,
                  marginTop: 6,
                }}
              >
                <span style={{ color: C.accent }}>$</span> docker compose up -d --build
              </div>

              <div style={{ height: 1, background: C.border, margin: "22px 0" }} />

              <div style={{ ...revealStyle(frame, 402, 14), fontFamily: FONT_MONO, fontSize: 18, color: C.faint, letterSpacing: 1.6 }}>
                DOCS
              </div>
              <div style={{ fontFamily: FONT_MONO, fontSize: 19, color: C.cyan, marginTop: 6, lineHeight: 1.5 }}>
                <div style={revealStyle(frame, 414, 14)}>docs/schema.md</div>
                <div style={revealStyle(frame, 441, 14)}>docs/isolation.md</div>
                <div style={revealStyle(frame, 489, 14)}>docs/performance.md</div>
              </div>

              <div style={{ flex: 1 }} />

              <div
                style={{
                  ...revealStyle(frame, 528, 14),
                  borderTop: `1px solid ${C.border}`,
                  paddingTop: 14,
                  fontFamily: FONT_MONO,
                  fontSize: 18,
                  color: C.muted,
                  lineHeight: 1.45,
                }}
              >
                seed: 1,000 users · 2,000 wallets
                <br />
                100,000 transfers · {fmtInt(demo.reconciliation.report.total_entries_checked)} entries
              </div>
            </div>
          </Panel>
        </div>

        <div
          style={{
            position: "absolute",
            left: 0,
            right: 0,
            bottom: 0,
            borderTop: `1px solid ${C.borderBright}`,
            paddingTop: 22,
          }}
        >
          <div
            style={{
              ...closing,
              display: "flex",
              alignItems: "baseline",
              justifyContent: "space-between",
              gap: 24,
            }}
          >
            <div
              style={{
                fontFamily: FONT_DISPLAY,
                fontSize: 64,
                fontWeight: 600,
                letterSpacing: -2,
                color: C.text,
              }}
            >
              Money moves once. Never twice<span style={{ color: C.accent }}>.</span>
            </div>
            <div style={{ fontFamily: FONT_SANS, fontSize: 24, color: C.muted }}>Thanks for watching.</div>
          </div>
        </div>
      </div>
    </SceneShell>
  );
};
