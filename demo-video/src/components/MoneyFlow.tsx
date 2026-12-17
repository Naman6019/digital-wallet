import React from "react";
import { useReveal } from "../anim";
import { C, FONT_MONO } from "../theme";

export type FlowNode = {
  title: string;
  sub: string;
  color?: string;
};

/** Horizontal connector with an optional amount label above it. */
export const FlowArrow: React.FC<{
  label?: string;
  color?: string;
  height?: number;
}> = ({ label, color = C.borderBright, height = 54 }) => (
  <div style={{ flex: 1, minWidth: 54, position: "relative", height, display: "flex", alignItems: "center" }}>
    {label ? (
      <span
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          right: 0,
          textAlign: "center",
          fontFamily: FONT_MONO,
          fontSize: 18,
          color,
          whiteSpace: "nowrap",
        }}
      >
        {label}
      </span>
    ) : null}
    <div style={{ flex: 1, height: 1, background: color, marginTop: label ? 14 : 0 }} />
    <div
      style={{
        width: 0,
        height: 0,
        borderTop: "6px solid transparent",
        borderBottom: "6px solid transparent",
        borderLeft: `10px solid ${color}`,
        marginTop: label ? 14 : 0,
      }}
    />
  </div>
);

/** Node / arrow / node strip used by the intro and transfer scenes. */
export const MoneyFlow: React.FC<{
  nodes: FlowNode[];
  labels?: string[];
  at?: number;
  style?: React.CSSProperties;
}> = ({ nodes, labels = [], at = 0, style }) => {
  const reveal = useReveal(at, 18);
  return (
    <div style={{ ...reveal, display: "flex", alignItems: "center", width: "100%", ...style }}>
      {nodes.map((node, index) => (
        <React.Fragment key={`${node.title}-${index}`}>
          <div
            style={{
              flex: "none",
              minWidth: 200,
              padding: "12px 18px",
              border: `1px solid ${C.borderBright}`,
              borderRadius: 8,
              background: C.panelAlt,
            }}
          >
            <div style={{ fontFamily: FONT_MONO, fontSize: 22, color: node.color ?? C.text, fontWeight: 500 }}>
              {node.title}
            </div>
            <div style={{ fontFamily: FONT_MONO, fontSize: 18, color: C.faint, marginTop: 2 }}>{node.sub}</div>
          </div>
          {index < nodes.length - 1 ? (
            <FlowArrow label={labels[index]} color={index === 0 ? C.cyan : C.accent} />
          ) : null}
        </React.Fragment>
      ))}
    </div>
  );
};
