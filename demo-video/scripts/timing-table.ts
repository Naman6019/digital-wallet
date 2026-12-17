/**
 * Prints when each scene starts and ends (mm:ss) plus a word budget for the voiceover.
 *
 *   npm run timing
 *
 * Reads src/timing.ts, so it stays correct after clips retime the scenes. Needs Node 22.18+
 * (runs TypeScript directly).
 */
import { FPS, SCENE_ORDER, TRANSITION_FRAMES, TOTAL_FRAMES, sceneFrames } from "../src/timing.ts";

const WORDS_PER_SECOND = 2.2; // ~132 words/min, a calm narration pace

const mmss = (frames: number): string => {
  const seconds = frames / FPS;
  const minutes = Math.floor(seconds / 60);
  return `${minutes}:${(seconds - minutes * 60).toFixed(1).padStart(4, "0")}`;
};

let start = 0;
const rows = SCENE_ORDER.map((key, index) => {
  const frames = sceneFrames(key);
  // Scenes overlap by TRANSITION_FRAMES (cross-fade); the visible "own" time is the span
  // between this scene's start and the next scene's start.
  const own = index < SCENE_ORDER.length - 1 ? frames - TRANSITION_FRAMES : frames;
  const row = {
    key,
    start,
    end: start + frames,
    seconds: own / FPS,
    words: Math.round((own / FPS) * WORDS_PER_SECOND),
  };
  start += own;
  return row;
});

console.log("scene".padEnd(16), "starts".padEnd(8), "ends".padEnd(8), "secs".padEnd(6), "~words");
console.log("-".repeat(52));
for (const row of rows) {
  console.log(
    row.key.padEnd(16),
    mmss(row.start).padEnd(8),
    mmss(row.end).padEnd(8),
    row.seconds.toFixed(1).padEnd(6),
    row.words,
  );
}
console.log("-".repeat(52));
console.log(
  `total ${mmss(TOTAL_FRAMES)}  (${TOTAL_FRAMES} frames @ ${FPS} fps)  ~${Math.round(
    (TOTAL_FRAMES / FPS) * WORDS_PER_SECOND,
  )} words`,
);
