import React from 'react';
import { loadFont } from '@remotion/fonts';
import { staticFile } from 'remotion';
import { clamp, rnd } from '../../engine';

// Dusk YT series B, the locked look: a bright civic city in clean daylight, transit cards and signage, crisp flat
// shapes with soft premium shading (gradients, contact shadows, a white sun rim), an optimistic blue / yellow / white
// palette. The shadows are the only dark thing in it. Native 1080 x 1920 (9:16): nothing here is a landscape crop.

export const W = 1080;
export const H = 1920;
export const FPS = 30;
export const TOTAL = 2700; // exactly 90.000 s

// Local fonts (SIL OFL, files in public/cancel/fonts): Overpass, modelled on highway and transit signage, for the
// signs, titles and captions; Public Sans for small print. Local files render the same offline on any machine.
loadFont({ family: 'Overpass', url: staticFile('cancel/fonts/Overpass-Variable.ttf'), weight: '100 900' });
loadFont({ family: 'Public Sans', url: staticFile('cancel/fonts/PublicSans-Variable.ttf'), weight: '100 900' });
export const F = { sign: 'Overpass', body: 'Public Sans' };

export const P = {
  ink: '#0D1B3E',
  navy: '#14296E',
  blueDeep: '#1A47C8',
  blue: '#2563F0',
  blue2: '#3D7DFF',
  sky: '#5FA6FF',
  skyLow: '#CFE5FF',
  haze: '#EAF3FF',
  white: '#FFFFFF',
  off: '#F5F8FE',
  yellow: '#FFC629',
  yellow2: '#FFE07A',
  amber: '#FF9F1C',
  concrete: '#E7EDF7',
  concrete2: '#CDD9EB',
  concrete3: '#AFC0DA',
  tile: '#F2F6FC',
  shadow: '#17133D',
  shadow2: '#0E0B2A',
  glowV: '#7F6CFF',
  coral: '#FF5A4F',
  teal: '#35B99A',
  night: '#0A1D52',
  night2: '#15399A',
  night3: '#2052C4',
};

/** Shared gradients and filters for every shot. Mount once per frame. */
export const Defs: React.FC = () => (
  <defs>
    {/* daylight: a crisp white sun rim from the upper left and a soft cool ambient edge */}
    <filter id="rimDay" x="-30%" y="-30%" width="160%" height="160%">
      <feDropShadow dx={-3} dy={-3} stdDeviation={1.2} floodColor="#FFFFFF" floodOpacity={0.95} />
      <feDropShadow dx={0} dy={0} stdDeviation={10} floodColor="#9CC6FF" floodOpacity={0.35} />
    </filter>
    <filter id="rimNight" x="-30%" y="-30%" width="160%" height="160%">
      <feDropShadow dx={3} dy={-2} stdDeviation={1.4} floodColor="#CFE3FF" floodOpacity={0.95} />
      <feDropShadow dx={0} dy={0} stdDeviation={14} floodColor="#4F8BFF" floodOpacity={0.45} />
    </filter>
    <filter id="rimWarm" x="-30%" y="-30%" width="160%" height="160%">
      <feDropShadow dx={0} dy={-3} stdDeviation={1.4} floodColor="#FFE7A0" floodOpacity={1} />
      <feDropShadow dx={0} dy={0} stdDeviation={18} floodColor="#FFB020" floodOpacity={0.55} />
    </filter>
    {/* the shadows' aura: violet-blue, soft, so they read as made of dark light */}
    <filter id="aura" x="-40%" y="-40%" width="180%" height="180%">
      <feDropShadow dx={0} dy={0} stdDeviation={3} floodColor="#A99BFF" floodOpacity={0.9} />
      <feDropShadow dx={0} dy={0} stdDeviation={22} floodColor={P.glowV} floodOpacity={0.6} />
    </filter>
    <filter id="soft" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation={6} />
    </filter>
    {[2, 4, 8, 14, 24, 40].map((b) => (
      <filter key={b} id={`bl${b}`} x="-50%" y="-50%" width="200%" height="200%">
        <feGaussianBlur stdDeviation={b} />
      </filter>
    ))}
    <filter id="drop" x="-30%" y="-30%" width="160%" height="170%">
      <feDropShadow dx={0} dy={16} stdDeviation={14} floodColor="#0D1B3E" floodOpacity={0.22} />
    </filter>
    <filter id="dropHard" x="-30%" y="-30%" width="160%" height="170%">
      <feDropShadow dx={0} dy={8} stdDeviation={6} floodColor="#0D1B3E" floodOpacity={0.3} />
    </filter>
    <filter id="glowY" x="-60%" y="-60%" width="220%" height="220%">
      <feDropShadow dx={0} dy={0} stdDeviation={8} floodColor={P.yellow} floodOpacity={0.9} />
      <feDropShadow dx={0} dy={0} stdDeviation={30} floodColor="#FFB000" floodOpacity={0.6} />
    </filter>
    <filter id="glowW" x="-60%" y="-60%" width="220%" height="220%">
      <feDropShadow dx={0} dy={0} stdDeviation={10} floodColor="#FFFFFF" floodOpacity={0.9} />
      <feDropShadow dx={0} dy={0} stdDeviation={34} floodColor="#9CC8FF" floodOpacity={0.7} />
    </filter>
    <radialGradient id="gSun">
      <stop offset="0%" stopColor="#FFFFFF" stopOpacity={1} />
      <stop offset="18%" stopColor="#FFF6D6" stopOpacity={0.9} />
      <stop offset="45%" stopColor="#FFE9A8" stopOpacity={0.25} />
      <stop offset="100%" stopColor="#FFE9A8" stopOpacity={0} />
    </radialGradient>
    <radialGradient id="gGlowY">
      <stop offset="0%" stopColor="#FFF4C2" stopOpacity={1} />
      <stop offset="30%" stopColor={P.yellow} stopOpacity={0.55} />
      <stop offset="100%" stopColor={P.yellow} stopOpacity={0} />
    </radialGradient>
    <radialGradient id="gGlowW">
      <stop offset="0%" stopColor="#FFFFFF" stopOpacity={1} />
      <stop offset="35%" stopColor="#DCEBFF" stopOpacity={0.45} />
      <stop offset="100%" stopColor="#DCEBFF" stopOpacity={0} />
    </radialGradient>
    <radialGradient id="gGlowV">
      <stop offset="0%" stopColor="#C9C0FF" stopOpacity={0.9} />
      <stop offset="35%" stopColor={P.glowV} stopOpacity={0.4} />
      <stop offset="100%" stopColor={P.glowV} stopOpacity={0} />
    </radialGradient>
    <radialGradient id="gHeat">
      <stop offset="0%" stopColor="#FFF3B0" stopOpacity={1} />
      <stop offset="30%" stopColor="#FFA51F" stopOpacity={0.7} />
      <stop offset="70%" stopColor="#FF5A1F" stopOpacity={0.18} />
      <stop offset="100%" stopColor="#FF5A1F" stopOpacity={0} />
    </radialGradient>
    <radialGradient id="gContact">
      <stop offset="0%" stopColor="#0D1B3E" stopOpacity={0.42} />
      <stop offset="60%" stopColor="#0D1B3E" stopOpacity={0.14} />
      <stop offset="100%" stopColor="#0D1B3E" stopOpacity={0} />
    </radialGradient>
    <radialGradient id="gPool">
      <stop offset="0%" stopColor={P.shadow2} stopOpacity={0.96} />
      <stop offset="62%" stopColor={P.shadow} stopOpacity={0.86} />
      <stop offset="100%" stopColor={P.shadow} stopOpacity={0} />
    </radialGradient>
    <linearGradient id="gSkyDay" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stopColor="#2F7BFF" />
      <stop offset="55%" stopColor="#74B4FF" />
      <stop offset="100%" stopColor="#DDEEFF" />
    </linearGradient>
    <linearGradient id="gSkyNight" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stopColor="#071548" />
      <stop offset="60%" stopColor="#12348F" />
      <stop offset="100%" stopColor="#2A5CC8" />
    </linearGradient>
    <linearGradient id="gCard" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stopColor="#3D86FF" />
      <stop offset="55%" stopColor="#2459E8" />
      <stop offset="100%" stopColor="#1A3FBF" />
    </linearGradient>
    <linearGradient id="gCardHot" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stopColor="#FFB23A" />
      <stop offset="55%" stopColor="#FF7A1F" />
      <stop offset="100%" stopColor="#E0451A" />
    </linearGradient>
    <linearGradient id="gShine" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stopColor="#FFFFFF" stopOpacity={0} />
      <stop offset="50%" stopColor="#FFFFFF" stopOpacity={0.75} />
      <stop offset="100%" stopColor="#FFFFFF" stopOpacity={0} />
    </linearGradient>
    <linearGradient id="gFadeUp" x1="0" y1="1" x2="0" y2="0">
      <stop offset="0%" stopColor="#0D1B3E" stopOpacity={0.35} />
      <stop offset="100%" stopColor="#0D1B3E" stopOpacity={0} />
    </linearGradient>
    <linearGradient id="gFadeDown" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stopColor="#0D1B3E" stopOpacity={0.3} />
      <stop offset="100%" stopColor="#0D1B3E" stopOpacity={0} />
    </linearGradient>
    <linearGradient id="gBeam" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stopColor="#FFFFFF" stopOpacity={0.55} />
      <stop offset="100%" stopColor="#FFFFFF" stopOpacity={0} />
    </linearGradient>
    <linearGradient id="gHeadlight" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stopColor="#FFFBE6" stopOpacity={0.9} />
      <stop offset="100%" stopColor="#FFFBE6" stopOpacity={0} />
    </linearGradient>
  </defs>
);

/** Camera for the 1080 x 1920 frame: centre world point (cx, cy) at zoom z. */
export const cam = (cx: number, cy: number, z: number, rot = 0) => `translate(540 960) rotate(${rot}) scale(${z}) translate(${-cx} ${-cy})`;

/** A soft contact shadow where something meets the ground. */
export const Contact: React.FC<{ x: number; y: number; rx: number; ry?: number; o?: number }> = ({ x, y, rx, ry, o = 1 }) => (
  <ellipse cx={x} cy={y} rx={rx} ry={ry ?? rx * 0.18} fill="url(#gContact)" opacity={o} />
);

/** Lightning bolt glyph (the power icon), centred on 0,0, about 1 unit = 1 px at s=1. */
export const boltPath = 'M 8 -46 L -22 6 L -2 6 L -10 46 L 22 -8 L 2 -8 Z';

/**
 * The CANCEL card: a city transit card (ISO 85.6 x 54 mm proportions) with a contactless mark, a chip, the
 * cancel glyph (a bolt in a struck-through ring) and the yellow line stripe. Centred on 0,0; 340 x 214 at s=1.
 * glow: yellow aura (0..1); heat: the card running hot in his pocket (0..1); shine: 0..1 position of the sweep.
 */
export const CancelCard: React.FC<{ s?: number; glow?: number; heat?: number; shine?: number; rot?: number; flip?: number; t?: number }> = ({ s = 1, glow = 0, heat = 0, shine = -1, rot = 0, flip = 1, t = 0 }) => {
  const w = 340;
  const h = 214;
  const id = `cc${Math.round(s * 1000)}${Math.round(rot)}`;
  return (
    <g transform={`rotate(${rot}) scale(${s * flip} ${s})`}>
      {glow > 0.01 ? <ellipse cx={0} cy={0} rx={w * 0.95} ry={h * 1.05} fill="url(#gGlowY)" opacity={glow * 0.85} /> : null}
      {heat > 0.01 ? <ellipse cx={0} cy={0} rx={w * 1.1} ry={h * 1.3} fill="url(#gHeat)" opacity={heat} /> : null}
      <defs>
        <clipPath id={id}>
          <rect x={-w / 2} y={-h / 2} width={w} height={h} rx={22} />
        </clipPath>
      </defs>
      <g filter="url(#dropHard)">
        <rect x={-w / 2} y={-h / 2} width={w} height={h} rx={22} fill="url(#gCard)" />
      </g>
      <g clipPath={`url(#${id})`}>
        {heat > 0.01 ? <rect x={-w / 2} y={-h / 2} width={w} height={h} fill="url(#gCardHot)" opacity={heat * 0.85} /> : null}
        {/* a subtle guilloche: concentric arcs from the lower right, like a printed transit card */}
        {Array.from({ length: 9 }).map((_, i) => (
          <circle key={i} cx={w * 0.42} cy={h * 0.55} r={60 + i * 26} fill="none" stroke="#FFFFFF" strokeOpacity={0.07} strokeWidth={6} />
        ))}
        <rect x={-w / 2} y={h * 0.18} width={w} height={34} fill={P.yellow} />
        <rect x={-w / 2} y={h * 0.18 + 34} width={w} height={8} fill="#FFFFFF" opacity={0.9} />
        {shine >= 0 && shine <= 1 ? <rect x={-w / 2 - 160 + shine * (w + 320)} y={-h} width={90} height={h * 2} fill="url(#gShine)" transform="skewX(-22)" opacity={0.8} /> : null}
      </g>
      {/* chip */}
      <rect x={-w / 2 + 28} y={-h / 2 + 34} width={52} height={40} rx={8} fill="#FFD866" stroke="#C99A1E" strokeWidth={2.5} />
      <path d={`M ${-w / 2 + 28} ${-h / 2 + 54} L ${-w / 2 + 80} ${-h / 2 + 54} M ${-w / 2 + 54} ${-h / 2 + 34} L ${-w / 2 + 54} ${-h / 2 + 74}`} stroke="#C99A1E" strokeWidth={2} />
      {/* contactless mark */}
      {[0, 1, 2].map((i) => (
        <path key={i} d={`M ${-w / 2 + 104 + i * 11} ${-h / 2 + 38} q 9 16 0 32`} stroke="#FFFFFF" strokeWidth={4} fill="none" strokeLinecap="round" opacity={0.9} />
      ))}
      {/* cancel glyph: ring, bolt, slash */}
      <g transform={`translate(${w / 2 - 50} ${-h / 2 + 50})`}>
        <circle r={32} fill="#FFFFFF" />
        <g transform="scale(0.52)">
          <path d={boltPath} fill={heat > 0.5 ? '#FF6A1F' : P.blue} />
        </g>
        <circle r={32} fill="none" stroke={P.coral} strokeWidth={6} />
        <path d="M -23 23 L 23 -23" stroke={P.coral} strokeWidth={6} strokeLinecap="round" />
      </g>
      <text x={-w / 2 + 28} y={h * 0.1} fontFamily={F.sign} fontWeight={900} fontSize={60} letterSpacing={2} fill="#FFFFFF">
        CANCEL
      </text>
      <text x={-w / 2 + 30} y={h * 0.18 + 25} fontFamily={F.sign} fontWeight={800} fontSize={20} letterSpacing={3} fill={P.ink}>
        ONE TAP · ANY POWER
      </text>
      <text x={w / 2 - 26} y={h / 2 - 18} textAnchor="end" fontFamily={F.body} fontWeight={600} fontSize={15} letterSpacing={2} fill="#FFFFFF" opacity={0.8}>
        No. 0001 · CITY TRANSIT
      </text>
      {/* heat: shimmer lines and smoke wisps */}
      {heat > 0.05
        ? Array.from({ length: 6 }).map((_, i) => {
            const ph = (t * 0.035 + rnd(5, i)) % 1;
            const x = -w / 2 + 40 + rnd(9, i) * (w - 80);
            return <path key={i} d={`M ${x} ${-h / 2 - 6 - ph * 150} q 14 -18 0 -36 q -14 -18 0 -36`} stroke="#FFFFFF" strokeOpacity={heat * 0.45 * (1 - ph)} strokeWidth={8} fill="none" strokeLinecap="round" />;
          })
        : null}
    </g>
  );
};

/** A round transit line badge (a yellow or blue disc with a letter or number). */
export const LineBadge: React.FC<{ x: number; y: number; r?: number; label: string; color?: string; text?: string }> = ({ x, y, r = 34, label, color = P.yellow, text = P.ink }) => (
  <g transform={`translate(${x} ${y})`}>
    <circle r={r} fill={color} stroke="#FFFFFF" strokeWidth={r * 0.12} />
    <text y={r * 0.36} textAnchor="middle" fontFamily={F.sign} fontWeight={900} fontSize={r * 1.05} fill={text}>
      {label}
    </text>
  </g>
);

/** A wayfinding sign: a navy panel with white type and an optional arrow and badge. */
export const Sign: React.FC<{ x: number; y: number; w: number; h?: number; text: string; arrow?: 'up' | 'right' | 'left' | 'down'; badge?: string; size?: number; dark?: boolean }> = ({ x, y, w, h = 86, text, arrow, badge, size, dark = true }) => {
  const fs = size ?? h * 0.46;
  const ar = arrow ? { up: 0, right: 90, down: 180, left: 270 }[arrow] : 0;
  return (
    <g transform={`translate(${x} ${y})`}>
      <rect x={0} y={0} width={w} height={h} rx={10} fill={dark ? P.navy : '#FFFFFF'} filter="url(#dropHard)" />
      <rect x={0} y={h - 8} width={w} height={8} fill={P.yellow} />
      {badge ? <LineBadge x={h * 0.55} y={h * 0.46} r={h * 0.3} label={badge} /> : null}
      <text x={badge ? h * 1.05 : 22} y={h * 0.5 + fs * 0.36} fontFamily={F.sign} fontWeight={800} fontSize={fs} letterSpacing={1.5} fill={dark ? '#FFFFFF' : P.ink}>
        {text}
      </text>
      {arrow ? (
        <g transform={`translate(${w - h * 0.5} ${h * 0.46}) rotate(${ar})`}>
          <path d={`M 0 ${-h * 0.26} L ${h * 0.2} ${-h * 0.04} L ${h * 0.08} ${-h * 0.04} L ${h * 0.08} ${h * 0.26} L ${-h * 0.08} ${h * 0.26} L ${-h * 0.08} ${-h * 0.04} L ${-h * 0.2} ${-h * 0.04} Z`} fill={P.yellow} />
        </g>
      ) : null}
    </g>
  );
};

/** Sparkle star (4-point) for pops and the card's flash. */
export const Spark: React.FC<{ x: number; y: number; r: number; o?: number; color?: string; rot?: number }> = ({ x, y, r, o = 1, color = '#FFFFFF', rot = 0 }) => (
  <path transform={`translate(${x} ${y}) rotate(${rot})`} d={`M 0 ${-r} Q ${r * 0.14} ${-r * 0.14} ${r} 0 Q ${r * 0.14} ${r * 0.14} 0 ${r} Q ${-r * 0.14} ${r * 0.14} ${-r} 0 Q ${-r * 0.14} ${-r * 0.14} 0 ${-r} Z`} fill={color} opacity={o} />
);

/** A ring pulse (the tap's beep made visible): grows from r0 and fades. p = 0..1. */
export const Pulse: React.FC<{ x: number; y: number; p: number; r0?: number; r1?: number; color?: string; w?: number }> = ({ x, y, p, r0 = 20, r1 = 220, color = P.yellow, w = 14 }) =>
  p <= 0 || p >= 1 ? null : <circle cx={x} cy={y} r={r0 + (r1 - r0) * (1 - Math.pow(1 - p, 3))} fill="none" stroke={color} strokeWidth={w * (1 - p)} opacity={clamp(1.2 - p)} />;
