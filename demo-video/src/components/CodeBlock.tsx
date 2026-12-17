import React from "react";
import { interpolate, useCurrentFrame } from "remotion";
import { C, FONT_MONO } from "../theme";

export type CodeHighlight = {
  /** 1-based line number. */
  line: number;
  color?: string;
  label?: string;
};

/**
 * Monospace code with line numbers, optional highlighted lines (accent bar + tint)
 * and a numbered label at the end of the line. Lines reveal in quick sequence.
 */
export const CodeBlock: React.FC<{
  lines: string[];
  highlights?: CodeHighlight[];
  at?: number;
  fontSize?: number;
  lineHeight?: number;
  showLineNumbers?: boolean;
  style?: React.CSSProperties;
  padRight?: number;
}> = ({
  lines,
  highlights = [],
  at = 0,
  fontSize = 20,
  lineHeight = 30,
  showLineNumbers = true,
  style,
  padRight = 0,
}) => {
  const frame = useCurrentFrame();
  const byLine = new Map(highlights.map((h) => [h.line, h]));
  const hasLabels = highlights.some((h) => h.label !== undefined);

  return (
    <div
      style={{
        fontFamily: FONT_MONO,
        fontSize,
        lineHeight: `${lineHeight}px`,
        color: C.text,
        whiteSpace: "pre",
        ...style,
      }}
    >
      {lines.map((line, index) => {
        const lineNo = index + 1;
        const highlight = byLine.get(lineNo);
        const color = highlight?.color ?? C.accent;
        const progress = interpolate(frame, [at + index * 1.1, at + index * 1.1 + 7], [0, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        });
        return (
          <div
            key={lineNo}
            style={{
              position: "relative",
              display: "flex",
              alignItems: "center",
              minHeight: lineHeight,
              opacity: progress,
              background: highlight ? `${color}14` : undefined,
              boxShadow: highlight ? `inset 3px 0 0 ${color}` : undefined,
              paddingLeft: showLineNumbers ? 10 : 0,
              paddingRight: padRight || (hasLabels ? 74 : 8),
              marginLeft: highlight ? (showLineNumbers ? -13 : -10) : 0,
              boxSizing: "border-box",
            }}
          >
            {showLineNumbers ? (
              <span
                style={{
                  flex: "none",
                  width: 34,
                  marginRight: 14,
                  textAlign: "right",
                  color: highlight ? color : C.faint,
                  fontSize: Math.max(18, fontSize - 2),
                  opacity: 0.9,
                  userSelect: "none",
                }}
              >
                {lineNo}
              </span>
            ) : null}
            <span style={{ flex: "none", color: highlight ? C.text : "#c3cad2" }}>{line || " "}</span>
            {highlight?.label ? (
              <span
                style={{
                  position: "absolute",
                  right: 10,
                  width: 26,
                  height: 26,
                  borderRadius: 13,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  background: `${color}22`,
                  border: `1px solid ${color}88`,
                  color,
                  fontSize: 16,
                  fontWeight: 700,
                  lineHeight: 1,
                }}
              >
                {highlight.label}
              </span>
            ) : null}
          </div>
        );
      })}
    </div>
  );
};
