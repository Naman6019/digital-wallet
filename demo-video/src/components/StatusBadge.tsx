import React from "react";
import { C, FONT_MONO } from "../theme";

const COLORS: Record<string, string> = {
  "200": C.green,
  "201": C.green,
  "202": C.amber,
  "409": C.amber,
  "422": C.red,
  COMPLETED: C.green,
  HELD: C.amber,
  FLAGGED: C.amber,
  REJECTED: C.red,
  REVERSED: C.muted,
  PASSED: C.accent,
  TOPUP: C.cyan,
  PEER_TRANSFER: C.cyan,
  DEBIT: C.amber,
  CREDIT: C.green,
  OK: C.green,
};

/** Small square-ish status chip: colour is derived from the code/status word. */
export const StatusBadge: React.FC<{
  value: string | number;
  color?: string;
  size?: number;
  label?: string;
}> = ({ value, color, size = 18, label }) => {
  const text = label ?? String(value);
  const tone = color ?? COLORS[String(value).toUpperCase()] ?? C.muted;
  return (
    <span
      style={{
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "2px 9px",
        borderRadius: 4,
        border: `1px solid ${tone}66`,
        background: `${tone}22`,
        color: tone,
        fontFamily: FONT_MONO,
        fontWeight: 700,
        fontSize: size,
        lineHeight: 1.35,
        letterSpacing: 0.6,
        whiteSpace: "nowrap",
      }}
    >
      {text}
    </span>
  );
};
