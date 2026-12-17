import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { C, CONTENT_HEIGHT, CONTENT_TOP, CONTENT_WIDTH, FONT_MONO, PAD } from "../theme";
import { Background } from "./Background";

/**
 * Frame used by every scene: brand header, step/kicker, hairline rule, footer and a
 * 3px progress bar driven by the local frame. `duration` must be the scene's own length
 * (sceneFrames(key)) because inside the TransitionSeries useVideoConfig() reports the
 * whole composition.
 */
export const SceneShell: React.FC<{
  step: string;
  kicker: string;
  duration: number;
  accent?: string;
  children: React.ReactNode;
}> = ({ step, kicker, duration, accent = C.accent, children }) => {
  const frame = useCurrentFrame();
  const progress = Math.min(100, Math.max(0, (frame / Math.max(1, duration)) * 100));

  return (
    <AbsoluteFill style={{ backgroundColor: C.bg, overflow: "hidden" }}>
      <Background />

      <div
        style={{
          position: "absolute",
          left: PAD,
          top: 34,
          display: "flex",
          alignItems: "center",
          gap: 13,
          fontFamily: FONT_MONO,
        }}
      >
        <div style={{ width: 12, height: 12, background: accent, flex: "none" }} />
        <span style={{ fontSize: 18, letterSpacing: 3, color: C.text, fontWeight: 500 }}>DIGITAL WALLET</span>
        <span style={{ fontSize: 18, letterSpacing: 1.6, color: C.muted }}>/ LEDGER BACKEND</span>
      </div>

      <div
        style={{
          position: "absolute",
          right: PAD,
          top: 34,
          display: "flex",
          alignItems: "center",
          gap: 14,
          fontFamily: FONT_MONO,
        }}
      >
        <span style={{ fontSize: 18, letterSpacing: 2, color: accent, fontWeight: 700 }}>{step}</span>
        <div style={{ width: 1, height: 18, background: C.borderBright }} />
        <span style={{ fontSize: 18, letterSpacing: 1.8, color: C.muted }}>{kicker}</span>
      </div>

      <div style={{ position: "absolute", left: PAD, right: PAD, top: 96, height: 1, background: C.border }} />

      <div
        style={{
          position: "absolute",
          left: PAD,
          top: CONTENT_TOP,
          width: CONTENT_WIDTH,
          height: CONTENT_HEIGHT,
          display: "flex",
          flexDirection: "column",
          minWidth: 0,
        }}
      >
        {children}
      </div>

      <div
        style={{
          position: "absolute",
          left: PAD,
          bottom: 52,
          fontFamily: FONT_MONO,
          fontSize: 16,
          color: C.faint,
          letterSpacing: 0.4,
        }}
      >
        FastAPI · PostgreSQL 16 · psycopg 3
      </div>
      <div
        style={{
          position: "absolute",
          right: PAD,
          bottom: 52,
          fontFamily: FONT_MONO,
          fontSize: 16,
          color: C.faint,
          letterSpacing: 0.2,
        }}
      >
        github.com/namanmanocha19/digital-wallet
      </div>

      <div
        style={{
          position: "absolute",
          left: 0,
          bottom: 0,
          height: 3,
          width: `${progress}%`,
          background: accent,
          opacity: 0.55,
        }}
      />
    </AbsoluteFill>
  );
};
