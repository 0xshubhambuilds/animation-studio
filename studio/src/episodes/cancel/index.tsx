import React from 'react';
import { AbsoluteFill, Img, staticFile, useCurrentFrame } from 'remotion';
import { clamp } from '../../engine';
import { Defs, W, H, FPS, TOTAL, P, F } from './theme';
import * as A from './shotsA';
import * as B from './shotsB';
import type { SP } from './shotsA';
import words from './words.json';
import captionGroups from './captions.json';

// Dusk YT series B, episode 1: CANCEL. 1080 x 1920, 30 fps, 2700 frames (90.000 s).
// The edit is cued on the narration's word times (words.json, from episodes/cancel/source/place_voice.py).

export type ShotDef = { id: string; a: number; b: number; C: React.FC<SP>; night?: boolean; beat: string };
export const SHOTS: ShotDef[] = [
  { id: 'S01', a: 0, b: 40, C: A.S01, beat: 'Hook: the CANCEL card' },
  { id: 'S02', a: 40, b: 150, C: A.S02, beat: "Sol's little brother got a card that cancels powers" },
  { id: 'S03', a: 150, b: 232, C: A.S03, beat: 'Tap it on a hero' },
  { id: 'S04', a: 232, b: 300, C: A.S04, beat: 'and the hero is just a person again' },
  { id: 'S05', a: 300, b: 400, C: A.S05, beat: 'At first it was a party trick' },
  { id: 'S06', a: 400, b: 525, C: A.S06, beat: 'a strongman who could not lift a chair' },
  { id: 'S07', a: 525, b: 690, C: A.S07, beat: 'a flyer who had to take the bus' },
  { id: 'S08', a: 690, b: 790, C: A.S08, beat: 'Then the city noticed' },
  { id: 'S09', a: 790, b: 915, C: A.S09, beat: 'Every hero ... left a shadow behind' },
  { id: 'S10a', a: 915, b: 975, C: A.S10a, beat: 'a shadow with the power' },
  { id: 'S10b', a: 975, b: 1065, C: A.S10b, beat: 'and no one holding the leash' },
  { id: 'S11a', a: 1065, b: 1165, C: B.S11a, beat: 'The shadows started collecting in the underpass' },
  { id: 'S11b', a: 1165, b: 1275, C: B.S11b, beat: 'trading powers like cards' },
  { id: 'S12', a: 1275, b: 1370, C: B.S12, night: true, beat: 'Tonight they are coming up the station stairs' },
  { id: 'S13a', a: 1370, b: 1430, C: B.S13a, night: true, beat: 'the card is burning a hole' },
  { id: 'S13b', a: 1430, b: 1495, C: B.S13b, night: true, beat: 'in his pocket' },
  { id: 'S14', a: 1495, b: 1690, C: B.S14, night: true, beat: 'A: stay on the platform, keep the card' },
  { id: 'S15', a: 1690, b: 1885, C: B.S15, night: true, beat: 'B: step into the shadow, cancel himself' },
  { id: 'S16', a: 1885, b: 1985, C: B.S16, night: true, beat: 'The train is arriving' },
  { id: 'S17', a: 1985, b: 2075, C: B.S17, night: true, beat: 'The shadows are smiling' },
  { id: 'S18', a: 2075, b: 2140, C: B.S18, night: true, beat: 'Brother, choose' },
  { id: 'S19', a: 2140, b: 2325, C: B.S19, night: true, beat: 'Cliffhanger: the doors open' },
  { id: 'S20', a: 2325, b: TOTAL, C: B.S20, beat: 'End card: A or B, comment' },
];

// ------------------------------------------------------------------ transitions: one family, the transit stripe wipe
const WIPES = [690, 1275, 2325];
const Wipe: React.FC<{ f: number }> = ({ f }) => {
  const c = WIPES.find((w) => f >= w - 8 && f < w + 8);
  if (c === undefined) return null;
  const u = (f - (c - 8)) / 16; // 0..1, fully covered at 0.5 (the cut)
  const x = -2300 + u * 4600;
  return (
    <g transform={`translate(540 960) rotate(-24) translate(${x} 0)`}>
      <rect x={-760} y={-1600} width={1520} height={3200} fill={P.navy} />
      <rect x={760} y={-1600} width={90} height={3200} fill={P.yellow} />
      <rect x={850} y={-1600} width={36} height={3200} fill="#FFFFFF" />
      <rect x={-850} y={-1600} width={90} height={3200} fill={P.blue2} />
      <rect x={-886} y={-1600} width={36} height={3200} fill="#FFFFFF" />
    </g>
  );
};
/** One-frame flashes on the beats that need a hit (the taps, the landing, the end-card cut). */
const FLASHES: [number, number, string][] = [
  [190, 0.35, '#FFF6CF'],
  [160, 0.3, '#FFFFFF'],
  [1740, 0.4, '#FFF6CF'],
  [2318, 0.9, '#FFFFFF'],
];
const flashAt = (f: number) => {
  for (const [at, o, c] of FLASHES) {
    if (f === at) return { o, c };
    if (f === at + 1) return { o: o * 0.45, c };
    if (f === at + 2) return { o: o * 0.15, c };
  }
  return null;
};

// ------------------------------------------------------------------ captions: word by word, on the voice
type Word = { i: number; w: string; p: string; s: number; e: number; line: number };
type Group = { words: Word[]; a: number; b: number; joinPrev: boolean; joinNext: boolean };
const WORDS = words as Word[];
// groups are split by measured width in episodes/cancel/source/captions.py, so every caption is one line
const groups: Group[] = (() => {
  const out: Group[] = (captionGroups as { words: number[] }[]).map((g) => {
    const ws = g.words.map((i) => WORDS.find((w) => w.i === i)!);
    return { words: ws, a: Math.round(ws[0].s * FPS) - 2, b: 0, joinPrev: false, joinNext: false };
  });
  out.forEach((g, k) => {
    const next = out[k + 1];
    const last = g.words[g.words.length - 1];
    g.b = Math.min(next ? next.a : 1e9, Math.round(last.e * FPS) + 9);
  });
  // groups that follow each other inside a phrase hand over on one frame: no fade out and in between them,
  // so the captions never blink off while a sentence is still being spoken
  out.forEach((g, k) => {
    const next = out[k + 1];
    if (next && next.a - g.b <= 2) {
      g.b = next.a;
      g.joinNext = true;
      next.joinPrev = true;
    }
  });
  return out;
})();
export const CAPTION_GROUPS = groups;

export const Captions: React.FC<{ f: number }> = ({ f }) => {
  const g = groups.find((x) => f >= x.a && f < x.b);
  if (!g) return null;
  const tIn = g.joinPrev ? 1 : clamp((f - g.a + 1) / 3);
  const tOut = g.joinNext ? 1 : clamp((g.b - f) / 3);
  const sec = f / FPS;
  const activeIdx = (() => {
    let k = -1;
    g.words.forEach((w, j) => {
      if (sec >= w.s - 0.05) k = j;
    });
    return k;
  })();
  return (
    <div
      style={{
        position: 'absolute',
        left: 100,
        width: 840,
        top: 1318,
        display: 'flex',
        flexWrap: 'wrap',
        justifyContent: 'center',
        alignItems: 'center',
        columnGap: 22,
        rowGap: 0,
        opacity: Math.min(tIn, tOut),
        transform: `translateY(${(1 - tIn) * 14}px)`,
      }}
    >
      {g.words.map((w, j) => {
        const seen = j <= activeIdx;
        const active = j === activeIdx && sec < w.e + 0.12;
        const pop = clamp((sec - (w.s - 0.05)) / 0.12);
        const scale = active ? 1 + 0.12 * Math.min(1, pop * 1.4) - 0.04 * clamp((pop - 0.7) / 0.3) : 1;
        const text = (w.w + (/[?!]/.test(w.p) ? w.p.replace(/[^?!]/g, '') : '')).toUpperCase();
        const common: React.CSSProperties = { fontFamily: F.sign, fontWeight: 900, fontSize: 84, lineHeight: '104px', letterSpacing: 1 };
        return (
          <span key={w.i} style={{ position: 'relative', display: 'inline-block', opacity: seen ? 1 : 0, transform: `scale(${scale}) translateY(${seen ? 0 : 10}px)`, transformOrigin: '50% 60%' }}>
            <span style={{ ...common, position: 'absolute', left: 0, top: 0, color: P.ink, WebkitTextStroke: `16px ${P.ink}`, filter: 'drop-shadow(0 6px 10px rgba(13,27,62,0.45))' }}>{text}</span>
            <span style={{ ...common, position: 'relative', color: active ? P.yellow : '#FFFFFF' }}>{text}</span>
          </span>
        );
      })}
    </div>
  );
};

// ------------------------------------------------------------------ finish: vignette and grain
const Vignette: React.FC<{ night?: boolean }> = ({ night }) => (
  <g pointerEvents="none">
    <defs>
      <radialGradient id="vig" cx="50%" cy="46%" r="72%">
        <stop offset="58%" stopColor={P.ink} stopOpacity={0} />
        <stop offset="100%" stopColor={P.ink} stopOpacity={night ? 0.42 : 0.2} />
      </radialGradient>
    </defs>
    <rect x={0} y={0} width={W} height={H} fill="url(#vig)" />
  </g>
);
const Grain: React.FC<{ f: number }> = ({ f }) => (
  <Img
    src={staticFile(`cancel/grain/g${Math.floor(f / 2) % 8}.png`)}
    style={{ position: 'absolute', left: 0, top: 0, width: W, height: H, opacity: 0.06, mixBlendMode: 'overlay', imageRendering: 'auto' }}
  />
);

export const CancelMain: React.FC = () => {
  const f = useCurrentFrame();
  const shot = SHOTS.find((s) => f >= s.a && f < s.b) ?? SHOTS[SHOTS.length - 1];
  const Shot = shot.C;
  const fl = flashAt(f);
  return (
    <AbsoluteFill style={{ backgroundColor: '#FFFFFF' }}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ position: 'absolute', inset: 0 }}>
        <Defs />
        <Shot t={f - shot.a} len={shot.b - shot.a} f={f} />
        <Vignette night={shot.night} />
        <Wipe f={f} />
        {fl ? <rect x={0} y={0} width={W} height={H} fill={fl.c} opacity={fl.o} /> : null}
      </svg>
      <Grain f={f} />
      <Captions f={f} />
    </AbsoluteFill>
  );
};

export const CANCEL = { id: 'Cancel', width: W, height: H, fps: FPS, durationInFrames: TOTAL };
