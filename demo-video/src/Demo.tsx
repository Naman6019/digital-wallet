import { TransitionSeries, linearTiming } from "@remotion/transitions";
import { fade } from "@remotion/transitions/fade";
import { AbsoluteFill } from "remotion";
import type React from "react";
import { FraudScene } from "./scenes/FraudScene";
import { IntroScene } from "./scenes/IntroScene";
import { OutroScene } from "./scenes/OutroScene";
import { QaScene } from "./scenes/QaScene";
import { ReconciliationScene } from "./scenes/ReconciliationScene";
import { RetryScene } from "./scenes/RetryScene";
import { TransferScene } from "./scenes/TransferScene";
import { SCENE_ORDER, TRANSITION_FRAMES, sceneFrames, type SceneKey } from "./timing";
import { Voiceover } from "./Voiceover";

/** One component per scene, keyed by the names in timing.ts. */
export const SCENES: Record<SceneKey, React.FC> = {
  intro: IntroScene,
  transfer: TransferScene,
  retry: RetryScene,
  fraud: FraudScene,
  reconciliation: ReconciliationScene,
  qa: QaScene,
  outro: OutroScene,
};

/**
 * The finished video: scenes joined by short fades. The voiceover sits outside the
 * series, one clip per scene placed at sceneStart(), so it survives retiming.
 */
export const Demo: React.FC = () => (
  <AbsoluteFill>
    <TransitionSeries>
      {SCENE_ORDER.flatMap((key, index) => {
        const Scene = SCENES[key];
        const sequence = (
          <TransitionSeries.Sequence key={key} name={key} durationInFrames={sceneFrames(key)}>
            <Scene />
          </TransitionSeries.Sequence>
        );
        return index === 0
          ? [sequence]
          : [
              <TransitionSeries.Transition
                key={`${key}-transition`}
                presentation={fade()}
                timing={linearTiming({ durationInFrames: TRANSITION_FRAMES })}
              />,
              sequence,
            ];
      })}
    </TransitionSeries>
    <Voiceover />
  </AbsoluteFill>
);
