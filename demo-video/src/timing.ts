/**
 * Timing for the whole video.
 *
 * Scene lengths come from the recorded voiceover (src/voiceoverClips.ts, written by
 * scripts/prepare_voiceover.py): each scene lasts as long as its narration plus a short
 * hold. A scene with no recording falls back to DEFAULT_SECONDS. Scenes are joined with
 * cross-fades that overlap by TRANSITION_FRAMES, so the total length is derived.
 *
 * Every scene is authored so that all of its content is on screen by MIN_SECONDS. A
 * shorter narration (down to MIN_SECONDS) therefore never cuts anything off; a longer
 * narration extends the scene and its finished composition simply holds.
 */
import voiceover from "./voiceoverClips.ts";

export const FPS = 30;
export const WIDTH = 1920;
export const HEIGHT = 1080;
export const TRANSITION_FRAMES = 12;

export const SCENE_ORDER = [
  "intro",
  "transfer",
  "retry",
  "fraud",
  "reconciliation",
  "qa",
  "outro",
] as const;

export type SceneKey = (typeof SCENE_ORDER)[number];

export const DEFAULT_SECONDS: Record<SceneKey, number> = {
  intro: 42,
  transfer: 56,
  retry: 42,
  fraud: 48,
  reconciliation: 45,
  qa: 42,
  outro: 20,
};

/** Floor when a short voiceover clip comes in. All content is revealed by this point. */
export const MIN_SECONDS: Record<SceneKey, number> = {
  intro: 30,
  transfer: 42,
  retry: 30,
  fraud: 36,
  reconciliation: 34,
  qa: 30,
  outro: 14,
};

/** Picture held after the last spoken word, before the cross-fade to the next scene. */
export const HOLD_SECONDS = 0.8;

type Clip = {
  file: string;
  seconds: number;
  speechStart: number;
  speechEnd: number;
  pauses: [number, number][];
  loudnessBefore: number;
};

const clips = voiceover as unknown as Partial<Record<SceneKey, Clip>>;

export const hasClip = (key: SceneKey): boolean => clips[key] !== undefined;

export const SCENE_SECONDS: Record<SceneKey, number> = Object.fromEntries(
  SCENE_ORDER.map((key) => {
    const clip = clips[key];
    return [
      key,
      clip
        ? Math.max(MIN_SECONDS[key], Math.round((clip.seconds + HOLD_SECONDS) * 10) / 10)
        : DEFAULT_SECONDS[key],
    ];
  }),
) as Record<SceneKey, number>;

export const sceneFrames = (key: SceneKey): number => Math.round(SCENE_SECONDS[key] * FPS);

/** Frames of content that must be fully revealed even when the narration is short. */
export const minFrames = (key: SceneKey): number => Math.round(MIN_SECONDS[key] * FPS);

/** Sum of all scenes minus the cross-fade overlaps between them. */
export const TOTAL_FRAMES =
  SCENE_ORDER.reduce((sum, key) => sum + sceneFrames(key), 0) -
  TRANSITION_FRAMES * (SCENE_ORDER.length - 1);

/** Frame at which a scene starts on the main timeline (scenes overlap by TRANSITION_FRAMES). */
export const sceneStart = (key: SceneKey): number => {
  let frame = 0;
  for (const k of SCENE_ORDER) {
    if (k === key) return frame;
    frame += sceneFrames(k) - TRANSITION_FRAMES;
  }
  return frame;
};

/** One clip per scene, each starting exactly when its scene starts (from voiceoverClips.ts). */
export const SCENE_VOICEOVERS: Partial<Record<SceneKey, string>> = Object.fromEntries(
  SCENE_ORDER.flatMap((key) => (clips[key] ? [[key, clips[key].file]] : [])),
);

/** Optional single file for the whole video instead (saved as public/<name>), played from frame 0. */
export const VOICEOVER_FILE: string | null = null;
