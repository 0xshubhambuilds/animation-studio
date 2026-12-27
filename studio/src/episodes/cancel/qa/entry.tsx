// QA only: the burned-in captions alone on black, from the same component and timing code as the film.
// Rendered by episodes/cancel/source/caption_sync.py to check that every word lights up when it is spoken.
import React from 'react';
import { AbsoluteFill, Composition, registerRoot, useCurrentFrame } from 'remotion';
import { Captions } from '../index';
import { W, H, FPS, TOTAL } from '../theme';

const Only: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{ backgroundColor: '#000000' }}>
      <Captions f={f} />
    </AbsoluteFill>
  );
};
registerRoot(() => <Composition id="CancelCaptionsQA" component={Only} durationInFrames={TOTAL} width={W} height={H} fps={FPS} />);
