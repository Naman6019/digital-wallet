import type React from "react";
import { Easing, interpolate, useCurrentFrame } from "remotion";

export const REVEAL_EASE = Easing.bezier(0.16, 1, 0.3, 1);

/** Pure version, for use inside list maps where hooks are not allowed. */
export const revealStyle = (frame: number, atFrame: number, duration = 16): React.CSSProperties => {
  const progress = interpolate(frame, [atFrame, atFrame + duration], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: REVEAL_EASE,
  });
  return {
    opacity: progress,
    transform: `translateY(${interpolate(progress, [0, 1], [14, 0])}px)`,
  };
};

/**
 * Snappy staggered entrance: fade + 14px rise, clamped at both ends.
 * Returns a style object that can be spread on any element.
 */
export const useReveal = (atFrame: number, duration = 16): React.CSSProperties => {
  const frame = useCurrentFrame();
  return revealStyle(frame, atFrame, duration);
};

/** Fade a full section in/out without a layout shift. */
export const phaseStyle = (
  frame: number,
  start: number,
  end: number,
  fadeIn = 12,
  fadeOut = 12,
): React.CSSProperties => {
  const inP = interpolate(frame, [start, start + fadeIn], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: REVEAL_EASE,
  });
  const outP = interpolate(frame, [end - fadeOut, end], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  return { opacity: Math.min(inP, outP) };
};

/** A value that counts up between two frames (used for balance cards). */
export const countBetween = (
  frame: number,
  from: number,
  to: number,
  start: number,
  end: number,
): number =>
  interpolate(frame, [start, end], [from, to], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: REVEAL_EASE,
  });
