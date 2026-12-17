import { loadFont as loadDisplay } from "@remotion/google-fonts/SpaceGrotesk";
import { loadFont as loadInter } from "@remotion/google-fonts/Inter";
import { loadFont as loadMono } from "@remotion/google-fonts/JetBrainsMono";

const display = loadDisplay("normal", {
  weights: ["600", "700"],
  subsets: ["latin"],
});

const inter = loadInter("normal", {
  weights: ["400", "500", "600"],
  subsets: ["latin"],
});

const mono = loadMono("normal", {
  weights: ["400", "500", "700"],
  subsets: ["latin"],
});

export const FONT_DISPLAY = display.fontFamily;
export const FONT_SANS = inter.fontFamily;
export const FONT_MONO = mono.fontFamily;

/** Terminal Modernism: dark ledger, one warm lime accent, one status palette. */
export const C = {
  bg: "#08090b",
  bgGrid: "rgba(255,255,255,0.032)",
  panel: "#0f1216",
  panelAlt: "#141920",
  border: "#222932",
  borderBright: "#36414e",
  text: "#eef1f4",
  muted: "#8d97a3",
  faint: "#5a6470",
  accent: "#c6f24e",
  cyan: "#62d6e8",
  amber: "#ffb454",
  red: "#ff6b6b",
  green: "#7ee787",
} as const;

/** Layout constants for the 1920x1080 canvas. */
export const PAD = 72;
export const HEADER_RULE = 96;
export const CONTENT_TOP = 132;
export const CONTENT_WIDTH = 1920 - PAD * 2;
export const CONTENT_HEIGHT = 848;

/** Mono type metrics used by terminal / code blocks. */
export const MONO_CHAR = 0.6;
