import React from "react";
import { AbsoluteFill } from "remotion";
import { C } from "../theme";

/**
 * Static backdrop: near-black canvas, a 60px hairline grid and a soft vignette.
 * Deliberately cheap: no per-frame noise, no animated gradients.
 */
export const Background: React.FC = () => (
  <AbsoluteFill style={{ backgroundColor: C.bg }}>
    <AbsoluteFill
      style={{
        backgroundImage: `linear-gradient(to right, ${C.bgGrid} 1px, transparent 1px), linear-gradient(to bottom, ${C.bgGrid} 1px, transparent 1px)`,
        backgroundSize: "60px 60px",
        backgroundPosition: "-1px -1px",
      }}
    />
    <AbsoluteFill
      style={{
        background:
          "radial-gradient(ellipse 78% 68% at 50% 44%, rgba(8,9,11,0) 40%, rgba(4,5,6,0.62) 100%)",
      }}
    />
  </AbsoluteFill>
);
