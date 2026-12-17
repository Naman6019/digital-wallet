import React from "react";
import { interpolate, useCurrentFrame } from "remotion";
import { useReveal } from "../anim";
import { C, FONT_MONO } from "../theme";
import { StatusBadge } from "./StatusBadge";

const tokenize = (line: string): React.ReactNode[] => {
  const tokenPattern = /("(?:\\.|[^"\\])*")(\s*:)?|(-?\d+(?:\.\d+)?)|(true|false|null)|([{}[\],:])/g;
  const nodes: React.ReactNode[] = [];
  let last = 0;
  let key = 0;
  for (const match of line.matchAll(tokenPattern)) {
    const index = match.index ?? 0;
    if (index > last) {
      nodes.push(<span key={key++}>{line.slice(last, index)}</span>);
    }
    if (match[1] !== undefined) {
      nodes.push(
        <span key={key++} style={{ color: match[2] ? C.cyan : C.text }}>
          {match[1]}
        </span>,
      );
      if (match[2]) {
        nodes.push(
          <span key={key++} style={{ color: C.faint }}>
            {match[2]}
          </span>,
        );
      }
    } else if (match[3] !== undefined) {
      nodes.push(
        <span key={key++} style={{ color: C.accent }}>
          {match[3]}
        </span>,
      );
    } else if (match[4] !== undefined) {
      nodes.push(
        <span key={key++} style={{ color: C.cyan }}>
          {match[4]}
        </span>,
      );
    } else {
      nodes.push(
        <span key={key++} style={{ color: C.faint }}>
          {match[5]}
        </span>,
      );
    }
    last = index + match[0].length;
  }
  if (last < line.length) nodes.push(<span key={key++}>{line.slice(last)}</span>);
  return nodes;
};

/**
 * Pretty JSON with terminal-style syntax colouring and a per-line reveal.
 * Long strings wrap instead of pushing the panel wider.
 */
export const JsonView: React.FC<{
  value: unknown;
  at: number;
  stagger?: number;
  fontSize?: number;
  lineHeight?: number;
  compact?: boolean;
  style?: React.CSSProperties;
}> = ({ value, at, stagger = 1.6, fontSize = 18, lineHeight = 1.55, compact = false, style }) => {
  const frame = useCurrentFrame();
  const text =
    typeof value === "string" ? value : JSON.stringify(value, null, compact ? 0 : 2);
  return (
    <div
      style={{
        fontFamily: FONT_MONO,
        fontSize,
        lineHeight,
        color: C.text,
        whiteSpace: "pre-wrap",
        overflowWrap: "anywhere",
        ...style,
      }}
    >
      {text.split("\n").map((line, index) => {
        const progress = interpolate(frame, [at + index * stagger, at + index * stagger + 6], [0, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        });
        return (
          <div key={index} style={{ opacity: progress }}>
            {tokenize(line)}
          </div>
        );
      })}
    </div>
  );
};

/** Terminal body wrapper: mono, slightly darker than the panel, padded. */
export const TerminalBody: React.FC<{
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({ children, style }) => (
  <div
    style={{
      flex: 1,
      minHeight: 0,
      minWidth: 0,
      overflow: "hidden",
      background: "#0b0d10",
      padding: "16px 22px 18px",
      fontFamily: FONT_MONO,
      ...style,
    }}
  >
    {children}
  </div>
);

/** A shell command line with a lime prompt. */
export const ShellLine: React.FC<{
  command: string;
  at?: number;
  color?: string;
}> = ({ command, at, color = C.accent }) => {
  const reveal = useReveal(at ?? 0, 12);
  return (
    <div style={{ ...reveal, display: "flex", gap: 10, fontSize: 20, lineHeight: 1.5, whiteSpace: "pre-wrap" }}>
      <span style={{ color, fontWeight: 700 }}>$</span>
      <span style={{ color: C.text }}>{command}</span>
    </div>
  );
};

/** One API request + compact result, revealed by `at` (local frames). */
export const ApiCall: React.FC<{
  method: "GET" | "POST" | "PUT" | "DELETE";
  path: string;
  status?: string | number;
  statusLabel?: string;
  at: number;
  idempotencyKey?: string;
  detail?: React.ReactNode;
  children?: React.ReactNode;
  style?: React.CSSProperties;
}> = ({ method, path, status, statusLabel, at, idempotencyKey, detail, children, style }) => {
  const reveal = useReveal(at, 14);
  const color = method === "GET" ? C.cyan : C.amber;
  return (
    <div
      style={{
        ...reveal,
        padding: "11px 0 12px",
        borderBottom: `1px solid ${C.border}`,
        minWidth: 0,
        ...style,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
        <span
          style={{
            flex: "none",
            display: "inline-flex",
            alignItems: "center",
            padding: "1px 7px",
            borderRadius: 4,
            background: `${color}1f`,
            border: `1px solid ${color}66`,
            color,
            fontWeight: 700,
            fontSize: 18,
            letterSpacing: 0.5,
            lineHeight: 1.4,
          }}
        >
          {method}
        </span>
        <span
          style={{
            flex: 1,
            minWidth: 0,
            fontSize: 20,
            color: C.text,
            whiteSpace: "nowrap",
            overflow: "hidden",
            textOverflow: "ellipsis",
            letterSpacing: -0.2,
          }}
        >
          {path}
        </span>
        {status !== undefined ? <StatusBadge value={status} /> : null}
      </div>

      {idempotencyKey ? (
        <div style={{ marginTop: 8, display: "flex", alignItems: "center", gap: 8, minWidth: 0 }}>
          <span style={{ fontSize: 18, color: C.faint, letterSpacing: 0.6 }}>IDEMPOTENCY-KEY</span>
          <span
            style={{
              fontSize: 18,
              color: C.amber,
              background: `${C.amber}14`,
              border: `1px solid ${C.amber}44`,
              borderRadius: 4,
              padding: "1px 7px",
              overflow: "hidden",
              textOverflow: "ellipsis",
              whiteSpace: "nowrap",
              minWidth: 0,
            }}
          >
            {idempotencyKey}
          </span>
        </div>
      ) : null}

      {detail ? (
        <div style={{ marginTop: 6, fontSize: 18, color: C.muted, lineHeight: 1.5, minWidth: 0 }}>{detail}</div>
      ) : null}

      {children ? <div style={{ marginTop: 8, minWidth: 0 }}>{children}</div> : null}

      {statusLabel ? (
        <div style={{ marginTop: 8 }}>
          <StatusBadge value={statusLabel} label={statusLabel} />
        </div>
      ) : null}
    </div>
  );
};

/** Label/value row used in summaries. */
export const KV: React.FC<{
  label: string;
  value: React.ReactNode;
  color?: string;
  size?: number;
}> = ({ label, value, color = C.text, size = 20 }) => (
  <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", gap: 16, minWidth: 0 }}>
    <span style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, letterSpacing: 0.8, whiteSpace: "nowrap" }}>
      {label}
    </span>
    <span
      style={{
        fontFamily: FONT_MONO,
        fontSize: size,
        color,
        fontWeight: 500,
        minWidth: 0,
        textAlign: "right",
        overflowWrap: "anywhere",
      }}
    >
      {value}
    </span>
  </div>
);
