import React from "react";
import { C, FONT_MONO } from "../theme";

/**
 * Bordered ledger card with a compact mono header strip. Width/height come from
 * `style`; the body is a flex column so children can fill or wrap cleanly.
 */
export const Panel: React.FC<{
  title?: string;
  accent?: string;
  tick?: boolean;
  headerRight?: React.ReactNode;
  children: React.ReactNode;
  style?: React.CSSProperties;
  bodyStyle?: React.CSSProperties;
}> = ({ title, accent = C.accent, tick = false, headerRight, children, style, bodyStyle }) => (
  <div
    style={{
      position: "relative",
      display: "flex",
      flexDirection: "column",
      minWidth: 0,
      minHeight: 0,
      border: `1px solid ${C.border}`,
      borderRadius: 10,
      background: C.panel,
      overflow: "hidden",
      boxSizing: "border-box",
      ...style,
    }}
  >
    {title ? (
      <div
        style={{
          flex: "none",
          height: 46,
          display: "flex",
          alignItems: "center",
          gap: 12,
          padding: "0 18px 0 20px",
          borderBottom: `1px solid ${C.border}`,
          background: C.panelAlt,
          minWidth: 0,
        }}
      >
        <div style={{ width: 8, height: 8, background: accent, flex: "none" }} />
        <span
          style={{
            fontFamily: FONT_MONO,
            fontSize: 18,
            letterSpacing: 2,
            color: C.muted,
            whiteSpace: "nowrap",
            overflow: "hidden",
            textOverflow: "ellipsis",
            minWidth: 0,
          }}
        >
          {title}
        </span>
        <div style={{ flex: 1 }} />
        {headerRight}
        {tick ? <div style={{ width: 8, height: 8, background: accent, opacity: 0.85 }} /> : null}
      </div>
    ) : null}
    <div
      style={{
        position: "relative",
        flex: 1,
        minHeight: 0,
        minWidth: 0,
        display: "flex",
        flexDirection: "column",
        ...bodyStyle,
      }}
    >
      {children}
    </div>
  </div>
);
