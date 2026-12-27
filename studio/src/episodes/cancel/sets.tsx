import React from 'react';
import { rnd, clamp, lerp } from '../../engine';
import { P, F, Sign, LineBadge, Contact } from './theme';

// Places, drawn natively for the tall frame. Every set is flat shapes with soft shading: a lit face and a shade face
// on every building, contact shadows, atmospheric fade with distance, white sun rims, and civic detail (line badges,
// wayfinding, tactile paving, platform edges). Night sets keep the palette (deep blue sky, white light, yellow signs).

// ------------------------------------------------------------------ sky
const Cloud: React.FC<{ x: number; y: number; s: number; o?: number }> = ({ x, y, s, o = 1 }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`} opacity={o}>
    <path d="M -150 30 Q -160 -10 -110 -12 Q -100 -60 -40 -52 Q -10 -96 50 -70 Q 110 -80 116 -24 Q 170 -20 160 30 Z" fill="#FFFFFF" />
    <path d="M -150 30 Q -120 10 -60 18 Q 0 4 60 16 Q 120 6 160 30 Z" fill="#DCEBFF" />
  </g>
);

export const SkyDay: React.FC<{ x0?: number; x1?: number; y0?: number; y1?: number; t: number; sun?: [number, number]; clouds?: number; seed?: number }> = ({ x0 = -400, x1 = 1480, y0 = -600, y1 = 1400, t, sun = [180, 150], clouds = 6, seed = 3 }) => (
  <g>
    <rect x={x0} y={y0} width={x1 - x0} height={y1 - y0} fill="url(#gSkyDay)" />
    <circle cx={sun[0]} cy={sun[1]} r={520} fill="url(#gSun)" opacity={0.9} />
    <circle cx={sun[0]} cy={sun[1]} r={58} fill="#FFFFFF" />
    {Array.from({ length: clouds }).map((_, i) => {
      const span = x1 - x0 + 600;
      const x = x0 - 300 + ((rnd(seed, i) * span + t * (0.25 + rnd(seed + 1, i) * 0.35)) % span);
      const y = y0 + 120 + rnd(seed + 2, i) * (y1 - y0) * 0.42;
      return <Cloud key={i} x={x} y={y} s={0.55 + rnd(seed + 3, i) * 0.8} o={0.92} />;
    })}
  </g>
);

export const SkyNight: React.FC<{ x0?: number; x1?: number; y0?: number; y1?: number; t: number; seed?: number }> = ({ x0 = -400, x1 = 1480, y0 = -600, y1 = 1400, t, seed = 11 }) => (
  <g>
    <rect x={x0} y={y0} width={x1 - x0} height={y1 - y0} fill="url(#gSkyNight)" />
    {Array.from({ length: 70 }).map((_, i) => {
      const tw = 0.55 + 0.45 * Math.sin(t * (0.05 + rnd(seed, i) * 0.08) + i);
      return <circle key={i} cx={x0 + rnd(seed + 1, i) * (x1 - x0)} cy={y0 + rnd(seed + 2, i) * (y1 - y0) * 0.6} r={1.2 + rnd(seed + 3, i) * 2.2} fill="#FFFFFF" opacity={0.25 + 0.55 * tw * rnd(seed + 4, i)} />;
    })}
    <circle cx={x1 - 330} cy={y0 + 420} r={64} fill="#F4F7FF" />
    <circle cx={x1 - 312} cy={y0 + 408} r={58} fill="#0E2466" opacity={0.18} />
    <circle cx={x1 - 330} cy={y0 + 420} r={260} fill="url(#gGlowW)" opacity={0.35} />
  </g>
);

// ------------------------------------------------------------------ skyline
type Bld = { x: number; w: number; h: number; top: number; kind: number };
const buildings = (x0: number, x1: number, seed: number, hMin: number, hMax: number, wMin: number, wMax: number): Bld[] => {
  const out: Bld[] = [];
  let x = x0;
  let i = 0;
  while (x < x1) {
    const w = wMin + rnd(seed, i) * (wMax - wMin);
    out.push({ x, w, h: hMin + rnd(seed + 1, i) * (hMax - hMin), top: Math.floor(rnd(seed + 2, i) * 4), kind: Math.floor(rnd(seed + 3, i) * 3) });
    x += w + 6 + rnd(seed + 4, i) * 18;
    i++;
  }
  return out;
};

const LAYERS_DAY = [
  { body: '#C4DCFF', shade: '#AFCBF6', win: '#DCEAFF', lit: '#E8F2FF', edge: '#E9F3FF' },
  { body: '#86B6FA', shade: '#6C9EEA', win: '#B7D5FF', lit: '#FFE79A', edge: '#CFE4FF' },
  { body: '#3E74E2', shade: '#2E5CC4', win: '#8DB8FF', lit: '#FFD75A', edge: '#9CC3FF' },
];
const LAYERS_NIGHT = [
  { body: '#1C3D93', shade: '#183482', win: '#2A4FAE', lit: '#9DBBFF', edge: '#2B52B4' },
  { body: '#16307A', shade: '#122868', win: '#22409A', lit: '#FFD45A', edge: '#2446A6' },
  { body: '#0E2260', shade: '#0B1B4E', win: '#1A3482', lit: '#FFC93A', edge: '#1E3C92' },
];

/** A row of towers standing on `base` (y). layer 0 far, 1 mid, 2 near. */
export const Skyline: React.FC<{ base: number; layer: 0 | 1 | 2; x0?: number; x1?: number; seed?: number; night?: boolean; hMin?: number; hMax?: number; litRate?: number }> = ({ base, layer, x0 = -300, x1 = 1380, seed = 1, night = false, hMin, hMax, litRate }) => {
  const C = (night ? LAYERS_NIGHT : LAYERS_DAY)[layer];
  const hs = [
    [260, 620],
    [200, 520],
    [160, 420],
  ][layer];
  const ws = [
    [70, 150],
    [90, 180],
    [120, 230],
  ][layer];
  const list = buildings(x0, x1, seed + layer * 17, hMin ?? hs[0], hMax ?? hs[1], ws[0], ws[1]);
  const cw = [16, 22, 30][layer];
  const chh = [22, 30, 40][layer];
  const lr = litRate ?? (night ? 0.55 : 0.12);
  return (
    <g>
      {list.map((b, i) => {
        const y = base - b.h;
        const cols = Math.max(1, Math.floor((b.w - 16) / cw));
        const rows = Math.max(1, Math.floor((b.h - 30) / chh));
        const ox = b.x + (b.w - cols * cw) / 2;
        return (
          <g key={i}>
            <rect x={b.x} y={y} width={b.w} height={b.h + 4} fill={C.body} />
            <rect x={b.x + b.w * 0.72} y={y} width={b.w * 0.28} height={b.h + 4} fill={C.shade} />
            <rect x={b.x} y={y} width={b.w} height={5} fill={C.edge} />
            {b.top === 1 ? <rect x={b.x + b.w * 0.2} y={y - 26} width={b.w * 0.34} height={26} fill={C.shade} /> : null}
            {b.top === 2 ? <path d={`M ${b.x + b.w * 0.5} ${y - 70} L ${b.x + b.w * 0.5} ${y}`} stroke={C.shade} strokeWidth={5} /> : null}
            {b.top === 3 ? <path d={`M ${b.x + 8} ${y} L ${b.x + b.w / 2} ${y - b.w * 0.28} L ${b.x + b.w - 8} ${y} Z`} fill={C.shade} /> : null}
            {layer > 0 || night
              ? Array.from({ length: rows }).map((_, r) =>
                  Array.from({ length: cols }).map((__, c) => {
                    const lit = rnd(seed * 7 + i, r * 31 + c) < lr;
                    if (!lit && layer === 0) return null;
                    return <rect key={`${r}-${c}`} x={ox + c * cw + cw * 0.22} y={y + 18 + r * chh} width={cw * 0.56} height={chh * 0.58} rx={2} fill={lit ? C.lit : C.win} opacity={lit ? 0.95 : b.kind === 1 ? 0.55 : 0.8} />;
                  }),
                )
              : null}
          </g>
        );
      })}
    </g>
  );
};

/** A street tree: trunk and two-tone round canopy. */
export const Tree: React.FC<{ x: number; y: number; s?: number; night?: boolean }> = ({ x, y, s = 1, night = false }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`}>
    <ellipse cx={0} cy={4} rx={70} ry={12} fill="url(#gContact)" />
    <rect x={-9} y={-120} width={18} height={124} rx={6} fill={night ? '#1B2A55' : '#6B5A8E'} />
    <circle cx={0} cy={-170} r={78} fill={night ? '#173E6E' : '#3FB896'} />
    <circle cx={-34} cy={-140} r={52} fill={night ? '#173E6E' : '#3FB896'} />
    <circle cx={36} cy={-142} r={54} fill={night ? '#12335E' : '#2FA283'} />
    <circle cx={-22} cy={-196} r={34} fill={night ? '#1F4C80' : '#6DD3B0'} opacity={0.9} />
  </g>
);

/** Lamp post with a small banner in line colours. */
export const Lamp: React.FC<{ x: number; y: number; s?: number; on?: number }> = ({ x, y, s = 1, on = 0 }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`}>
    <rect x={-6} y={-420} width={12} height={420} rx={5} fill={P.navy} />
    <path d="M 0 -416 Q 0 -446 46 -446 L 70 -446" stroke={P.navy} strokeWidth={10} fill="none" strokeLinecap="round" />
    <rect x={52} y={-452} width={44} height={14} rx={6} fill={P.navy} />
    <rect x={56} y={-440} width={36} height={6} rx={3} fill={on > 0.5 ? '#FFF6D0' : '#DDE9FF'} />
    {on > 0 ? <circle cx={74} cy={-430} r={90} fill="url(#gGlowW)" opacity={on * 0.7} /> : null}
    <rect x={8} y={-360} width={46} height={92} rx={4} fill={P.yellow} />
    <rect x={8} y={-300} width={46} height={14} fill={P.blue} />
  </g>
);

// ------------------------------------------------------------------ the station concourse (day)
/** A bright concourse: glass wall onto the city, ticket gates with yellow readers, overhead wayfinding. Floor at y=1500. */
export const Concourse: React.FC<{ t: number; id: string }> = ({ t, id }) => (
  <g>
    <SkyDay x0={-300} x1={1380} y0={0} y1={1240} t={t} sun={[860, 260]} clouds={4} seed={8} />
    <Skyline base={1240} layer={0} seed={4} />
    <Skyline base={1240} layer={1} seed={5} hMax={420} />
    {/* the glass curtain wall: mullions and a light reflection band */}
    {Array.from({ length: 8 }).map((_, i) => (
      <rect key={i} x={-300 + i * 230} y={0} width={14} height={1240} fill="#E9F1FF" />
    ))}
    <rect x={-300} y={420} width={1680} height={12} fill="#E9F1FF" />
    <rect x={-300} y={0} width={1680} height={1240} fill="#FFFFFF" opacity={0.08} />
    <path d="M -300 1240 L 80 0 L 260 0 L -120 1240 Z" fill="#FFFFFF" opacity={0.1} />
    {/* ceiling band and signs */}
    <rect x={-300} y={-80} width={1680} height={210} fill="#F3F7FF" />
    <rect x={-300} y={124} width={1680} height={10} fill={P.concrete2} />
    <Sign x={110} y={176} w={520} h={96} text="PLATFORMS" arrow="up" badge="2" />
    <Sign x={660} y={176} w={330} h={96} text="EXIT" arrow="right" dark={false} />
    {/* floor */}
    <rect x={-300} y={1240} width={1680} height={900} fill={P.concrete} />
    <defs>
      <linearGradient id={`${id}fl`} x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor="#FFFFFF" stopOpacity={0.65} />
        <stop offset="100%" stopColor="#FFFFFF" stopOpacity={0} />
      </linearGradient>
    </defs>
    <rect x={-300} y={1240} width={1680} height={260} fill={`url(#${id}fl)`} />
    {Array.from({ length: 15 }).map((_, i) => {
      const x = -500 + i * 150;
      return <path key={i} d={`M ${540 + (x - 540) * 0.45} 1240 L ${x} 2140`} stroke={P.concrete2} strokeWidth={3} />;
    })}
    {[1300, 1390, 1510, 1670, 1880].map((y) => (
      <path key={y} d={`M -300 ${y} L 1380 ${y}`} stroke={P.concrete2} strokeWidth={3} />
    ))}
    {/* the ticket gates */}
    {[-120, 150, 420, 690, 960].map((x, i) => (
      <g key={i}>
        <Contact x={x + 60} y={1452} rx={110} o={0.8} />
        <rect x={x} y={1150} width={120} height={300} rx={18} fill="#FFFFFF" stroke={P.concrete3} strokeWidth={4} />
        <rect x={x + 92} y={1150} width={28} height={300} rx={10} fill={P.concrete2} />
        <rect x={x + 16} y={1132} width={88} height={40} rx={10} fill={P.yellow} stroke="#E0A800" strokeWidth={3} />
        <circle cx={x + 60} cy={1152} r={9} fill="#FFFFFF" opacity={0.9} />
        <rect x={x + 28} y={1196} width={40} height={60} rx={6} fill={P.navy} />
        <rect x={x + 34} y={1204} width={28} height={18} rx={3} fill="#5FE3A1" />
        {i < 4 ? <path d={`M ${x + 120} 1300 L ${x + 270} 1300`} stroke={P.blue2} strokeWidth={16} strokeLinecap="round" opacity={0.85} /> : null}
      </g>
    ))}
  </g>
);

// ------------------------------------------------------------------ the plaza (day)
/** A city plaza: skyline, a paved square in perspective with a horizon at `hz`, planters, bunting. */
export const Plaza: React.FC<{ t: number; id: string; hz?: number; bunting?: boolean; trees?: boolean }> = ({ t, id, hz = 1080, bunting = true, trees = true }) => (
  <g>
    <SkyDay x0={-500} x1={1580} y0={-700} y1={hz + 40} t={t} sun={[200, 180]} clouds={6} seed={2} />
    <Skyline base={hz} layer={0} seed={2} x0={-500} x1={1580} />
    <Skyline base={hz} layer={1} seed={3} x0={-500} x1={1580} hMax={470} />
    <Skyline base={hz} layer={2} seed={6} x0={-500} x1={1580} hMax={300} hMin={120} />
    {/* the square */}
    <rect x={-500} y={hz} width={2080} height={1400} fill={P.concrete} />
    <defs>
      <linearGradient id={`${id}sq`} x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stopColor="#FFFFFF" stopOpacity={0.7} />
        <stop offset="100%" stopColor="#FFFFFF" stopOpacity={0} />
      </linearGradient>
    </defs>
    <rect x={-500} y={hz} width={2080} height={220} fill={`url(#${id}sq)`} />
    {Array.from({ length: 23 }).map((_, i) => {
      const x = -1100 + i * 140;
      return <path key={i} d={`M ${540 + (x - 540) * 0.18} ${hz} L ${x} ${hz + 1400}`} stroke={P.concrete2} strokeWidth={3} />;
    })}
    {[0.035, 0.09, 0.17, 0.29, 0.46, 0.7, 1.02].map((k, i) => (
      <path key={i} d={`M -500 ${hz + k * 1300} L 1580 ${hz + k * 1300}`} stroke={P.concrete2} strokeWidth={3 + i * 0.6} />
    ))}
    {/* a yellow line-colour inlay band across the square */}
    <path d={`M -500 ${hz + 300} L 1580 ${hz + 300} L 1580 ${hz + 340} L -500 ${hz + 340} Z`} fill={P.yellow} opacity={0.9} />
    {trees ? (
      <g>
        <Tree x={-40} y={hz + 40} s={0.8} />
        <Tree x={1120} y={hz + 60} s={0.9} />
        <Lamp x={820} y={hz + 70} s={0.75} />
      </g>
    ) : null}
    {bunting ? (
      <g>
        <path d={`M -200 ${hz - 520} Q 540 ${hz - 380} 1280 ${hz - 520}`} stroke={P.navy} strokeWidth={3} fill="none" />
        {Array.from({ length: 16 }).map((_, i) => {
          const u = (i + 0.5) / 16;
          const x = lerp(-200, 1280, u);
          const y = hz - 520 + 4 * u * (1 - u) * 140 + 2;
          const sw = Math.sin(t * 0.12 + i) * 6;
          return <path key={i} d={`M ${x - 22} ${y} L ${x + 22} ${y} L ${x + sw} ${y + 52} Z`} fill={i % 2 ? P.yellow : '#FFFFFF'} stroke={P.navy} strokeWidth={2} />;
        })}
      </g>
    ) : null}
  </g>
);

/** A café chair (the strongman's nemesis). Front-three-quarter view, feet on y=0. lift lifts it (px). */
export const Chair: React.FC<{ x: number; y: number; s?: number; lift?: number; rot?: number }> = ({ x, y, s = 1, lift = 0, rot = 0 }) => (
  <g transform={`translate(${x} ${y - lift}) scale(${s}) rotate(${rot})`}>
    <ellipse cx={0} cy={4 + lift / s} rx={92} ry={14} fill="url(#gContact)" opacity={clamp(1 - lift / 120)} />
    <path d="M -60 0 L -52 -150 M 60 0 L 52 -150 M -34 -6 L -30 -140 M 34 -6 L 30 -140" stroke={P.navy} strokeWidth={9} strokeLinecap="round" />
    <path d="M -66 -150 L 66 -150 L 56 -176 L -56 -176 Z" fill={P.yellow} stroke={P.ink} strokeWidth={5} strokeLinejoin="round" />
    <path d="M -54 -176 L -60 -330 Q 0 -350 60 -330 L 54 -176" fill="none" stroke={P.navy} strokeWidth={9} strokeLinejoin="round" />
    {[-290, -250, -210].map((yy) => (
      <path key={yy} d={`M -56 ${yy} Q 0 ${yy - 14} 56 ${yy}`} stroke={P.yellow} strokeWidth={12} fill="none" strokeLinecap="round" />
    ))}
  </g>
);

/** A round café table with a cup. */
export const Table: React.FC<{ x: number; y: number; s?: number }> = ({ x, y, s = 1 }) => (
  <g transform={`translate(${x} ${y}) scale(${s})`}>
    <ellipse cx={0} cy={4} rx={90} ry={14} fill="url(#gContact)" />
    <path d="M 0 0 L 0 -190 M -40 0 L 40 0" stroke={P.navy} strokeWidth={10} strokeLinecap="round" />
    <ellipse cx={0} cy={-196} rx={110} ry={24} fill="#FFFFFF" stroke={P.ink} strokeWidth={5} />
    <ellipse cx={0} cy={-200} rx={96} ry={16} fill={P.off} />
    <path d="M 18 -236 L 22 -206 L 50 -206 L 54 -236 Z" fill={P.blue} stroke={P.ink} strokeWidth={4} />
    <path d="M 54 -230 q 14 4 0 16" stroke={P.ink} strokeWidth={4} fill="none" />
  </g>
);

// ------------------------------------------------------------------ bus stop and bus
/** A bus stop on a kerb at `curb` (y), with the shelter at x. */
export const BusStop: React.FC<{ t: number; id: string; curb?: number; x?: number }> = ({ t, id, curb = 1480, x = 120 }) => (
  <g>
    <SkyDay x0={-500} x1={2200} y0={-600} y1={curb - 300} t={t} sun={[960, 200]} clouds={5} seed={12} />
    <Skyline base={curb - 300} layer={0} seed={21} x0={-500} x1={2200} />
    <Skyline base={curb - 300} layer={1} seed={22} x0={-500} x1={2200} hMax={460} />
    {/* low street wall, the pavement and the road */}
    <rect x={-500} y={curb - 300} width={2700} height={300} fill={P.off} />
    <rect x={-500} y={curb - 300} width={2700} height={16} fill={P.concrete2} />
    {Array.from({ length: 20 }).map((_, i) => (
      <rect key={i} x={-500 + i * 140} y={curb - 284} width={6} height={284} fill={P.concrete} />
    ))}
    <rect x={-500} y={curb} width={2700} height={26} fill={P.concrete3} />
    <rect x={-500} y={curb + 26} width={2700} height={700} fill="#56607A" />
    <rect x={-500} y={curb + 26} width={2700} height={40} fill="#47506A" />
    {Array.from({ length: 10 }).map((_, i) => (
      <rect key={i} x={-500 + i * 300} y={curb + 300} width={170} height={16} fill="#FFFFFF" opacity={0.85} />
    ))}
    <rect x={-500} y={curb + 60} width={2700} height={10} fill={P.yellow} opacity={0.9} />
    {/* the shelter */}
    <g transform={`translate(${x} 0)`}>
      <Contact x={260} y={curb + 4} rx={300} o={0.7} />
      <rect x={0} y={curb - 520} width={520} height={30} rx={8} fill={P.navy} />
      <rect x={0} y={curb - 496} width={520} height={10} fill={P.yellow} />
      <rect x={10} y={curb - 486} width={12} height={486} fill={P.navy} />
      <rect x={498} y={curb - 486} width={12} height={486} fill={P.navy} />
      <rect x={22} y={curb - 470} width={476} height={400} fill="#DCEBFF" opacity={0.45} stroke="#FFFFFF" strokeWidth={3} />
      <path d={`M 60 ${curb - 470} L 140 ${curb - 70}`} stroke="#FFFFFF" strokeWidth={14} opacity={0.35} />
      <rect x={300} y={curb - 440} width={170} height={250} rx={6} fill={P.blue} />
      <text x={385} y={curb - 380} textAnchor="middle" fontFamily={F.sign} fontWeight={900} fontSize={44} fill="#FFFFFF">RIDE</text>
      <text x={385} y={curb - 336} textAnchor="middle" fontFamily={F.sign} fontWeight={900} fontSize={44} fill={P.yellow}>THE 7</text>
      <rect x={60} y={curb - 170} width={210} height={20} rx={6} fill={P.navy} />
      <path d={`M 80 ${curb - 150} L 80 ${curb - 90} M 250 ${curb - 150} L 250 ${curb - 90}`} stroke={P.navy} strokeWidth={8} />
    </g>
    {/* the stop sign pole */}
    <g transform={`translate(${x + 620} 0)`}>
      <rect x={-6} y={curb - 560} width={12} height={560} fill={P.navy} />
      <rect x={-70} y={curb - 640} width={140} height={110} rx={14} fill="#FFFFFF" stroke={P.navy} strokeWidth={6} />
      <LineBadge x={-26} y={curb - 585} r={30} label="7" color={P.blue} text="#FFFFFF" />
      <text x={30} y={curb - 573} textAnchor="middle" fontFamily={F.sign} fontWeight={900} fontSize={30} fill={P.ink}>BUS</text>
    </g>
  </g>
);

/** The number 7 bus in side view, nose to the right, wheels on y. door: 0 shut, 1 open. */
export const Bus: React.FC<{ x: number; y: number; s?: number; door?: number; t?: number; bounce?: number }> = ({ x, y, s = 1, door = 0, t = 0, bounce = 0 }) => {
  const L = 1100;
  const Hh = 440;
  const by = -60 - Hh + Math.sin(t * 0.9) * bounce;
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <ellipse cx={L / 2} cy={6} rx={L * 0.55} ry={20} fill="url(#gContact)" />
      <g transform={`translate(0 ${by})`}>
        <rect x={0} y={0} width={L} height={Hh} rx={40} fill="#FFFFFF" stroke={P.ink} strokeWidth={6} />
        <rect x={0} y={Hh - 120} width={L} height={70} fill={P.blue} />
        <rect x={0} y={Hh - 50} width={L} height={14} fill={P.yellow} />
        {/* windows */}
        {Array.from({ length: 5 }).map((_, i) => (
          <rect key={i} x={40 + i * 170} y={50} width={150} height={150} rx={16} fill="#BFDBFF" stroke={P.ink} strokeWidth={4} />
        ))}
        {Array.from({ length: 5 }).map((_, i) => (
          <path key={i} d={`M ${60 + i * 170} 180 L ${120 + i * 170} 70`} stroke="#FFFFFF" strokeWidth={12} opacity={0.5} strokeLinecap="round" />
        ))}
        {/* the door, sliding open */}
        <rect x={880} y={50} width={150} height={Hh - 90} rx={10} fill="#9FC6FF" stroke={P.ink} strokeWidth={4} />
        <rect x={880 + 75 * door} y={50} width={75 * (1 - door * 0.9)} height={Hh - 90} fill="#DCEBFF" stroke={P.ink} strokeWidth={4} />
        <rect x={955 + 75 * door * 0.9 - 75 * door * 0.9} y={50} width={75 * (1 - door * 0.9)} height={Hh - 90} fill="#DCEBFF" stroke={P.ink} strokeWidth={4} transform={`translate(${75 * door * 0.9} 0)`} />
        {/* destination display */}
        <rect x={L - 300} y={14} width={260} height={30} rx={6} fill={P.ink} />
        <text x={L - 170} y={38} textAnchor="middle" fontFamily={F.sign} fontWeight={800} fontSize={24} letterSpacing={2} fill={P.yellow}>7 DOWNTOWN</text>
        {/* nose */}
        <rect x={L - 30} y={60} width={30} height={200} rx={12} fill="#BFDBFF" stroke={P.ink} strokeWidth={4} />
        <circle cx={L - 14} cy={Hh - 80} r={14} fill="#FFF6C8" stroke={P.ink} strokeWidth={4} />
      </g>
      {[200, 860].map((wx) => (
        <g key={wx} transform={`translate(${wx} -34) rotate(${t * 9})`}>
          <circle r={64} fill={P.ink} />
          <circle r={34} fill="#C9D5EA" />
          <path d="M -30 0 L 30 0 M 0 -30 L 0 30" stroke="#8796B4" strokeWidth={6} />
        </g>
      ))}
    </g>
  );
};

// ------------------------------------------------------------------ the news screens
/** A building face with a big screen showing the news. Draws in a 1080-wide street canyon looking up. */
export const NewsWall: React.FC<{ t: number; on: number; headline: string; sub: string; x: number; y: number; w: number; h: number; card?: boolean }> = ({ t, on, headline, sub, x, y, w, h, card = false }) => (
  <g>
    <rect x={x - 18} y={y - 18} width={w + 36} height={h + 36} rx={12} fill={P.ink} />
    <rect x={x} y={y} width={w} height={h} rx={6} fill={on > 0.02 ? P.blueDeep : '#1B2550'} />
    <g opacity={on}>
      <rect x={x} y={y} width={w} height={h} rx={6} fill={P.blue} />
      <rect x={x} y={y + h * 0.72} width={w} height={h * 0.28} fill={P.yellow} />
      <rect x={x} y={y + h * 0.06} width={w * 0.3} height={h * 0.13} fill={P.coral} />
      <text x={x + w * 0.15} y={y + h * 0.16} textAnchor="middle" fontFamily={F.sign} fontWeight={900} fontSize={h * 0.085} fill="#FFFFFF" letterSpacing={2}>LIVE</text>
      <text x={x + w * 0.06} y={y + h * 0.42} fontFamily={F.sign} fontWeight={900} fontSize={h * 0.15} fill="#FFFFFF">{headline}</text>
      <text x={x + w * 0.06} y={y + h * 0.6} fontFamily={F.sign} fontWeight={700} fontSize={h * 0.09} fill="#DCEBFF">{sub}</text>
      <g transform={`translate(${x + w * 0.06 - ((t * 4) % (w * 1.2))} ${y + h * 0.9})`}>
        <text fontFamily={F.sign} fontWeight={800} fontSize={h * 0.1} fill={P.ink} letterSpacing={2}>
          BREAKING · HEROES POWERLESS ACROSS THE CITY · WHO IS THE CARD KID? · BREAKING · HEROES POWERLESS ACROSS THE CITY
        </text>
      </g>
      {card ? (
        <g transform={`translate(${x + w * 0.8} ${y + h * 0.38}) rotate(-8)`}>
          <rect x={-90} y={-58} width={180} height={116} rx={12} fill={P.blue2} stroke="#FFFFFF" strokeWidth={5} />
          <rect x={-90} y={10} width={180} height={18} fill={P.yellow} />
          <text x={-74} y={-6} fontFamily={F.sign} fontWeight={900} fontSize={34} fill="#FFFFFF">CANCEL</text>
          <text x={0} y={-70} textAnchor="middle" fontFamily={F.sign} fontWeight={900} fontSize={30} fill={P.yellow}>?</text>
        </g>
      ) : null}
      <rect x={x} y={y} width={w} height={h} rx={6} fill="url(#gShine)" opacity={0.08} />
    </g>
  </g>
);

// ------------------------------------------------------------------ the underpass
/**
 * A pedestrian underpass in one-point perspective, vanishing at (vx, vy). Bright white tiles, a blue band, a yellow
 * guide line, strip lights. `flick` dims lights for a flicker.
 */
export const Underpass: React.FC<{ t: number; vx?: number; vy?: number; flick?: number }> = ({ t, vx = 540, vy = 860, flick = 1 }) => {
  const k = (z: number) => 1 / z; // z: 1 at the frame, larger further in
  const box = (z: number) => {
    const s = k(z);
    return { l: vx + (-760 - vx) * s, r: vx + (1840 - vx) * s, t: vy + (-120 - vy) * s, b: vy + (2160 - vy) * s };
  };
  const zs = [1, 1.25, 1.6, 2.1, 2.8, 3.8, 5.2, 7.4, 11, 18];
  const far = box(26);
  return (
    <g>
      <rect x={-400} y={-400} width={1900} height={2800} fill="#DCE7F6" />
      {/* walls: left and right planes, ceiling, floor */}
      <path d={`M ${box(1).l} ${box(1).t} L ${far.l} ${far.t} L ${far.l} ${far.b} L ${box(1).l} ${box(1).b} Z`} fill="#EEF3FB" />
      <path d={`M ${box(1).r} ${box(1).t} L ${far.r} ${far.t} L ${far.r} ${far.b} L ${box(1).r} ${box(1).b} Z`} fill="#E3EBF7" />
      <path d={`M ${box(1).l} ${box(1).t} L ${box(1).r} ${box(1).t} L ${far.r} ${far.t} L ${far.l} ${far.t} Z`} fill="#F7FAFF" />
      <path d={`M ${box(1).l} ${box(1).b} L ${box(1).r} ${box(1).b} L ${far.r} ${far.b} L ${far.l} ${far.b} Z`} fill="#C9D5E8" />
      {/* tile joints on the walls: rows (lines toward the VP) and columns (verticals per depth) */}
      {Array.from({ length: 14 }).map((_, i) => {
        const u = i / 13;
        const y0 = lerp(box(1).t, box(1).b, u);
        const y1 = lerp(far.t, far.b, u);
        return (
          <g key={i}>
            <path d={`M ${box(1).l} ${y0} L ${far.l} ${y1}`} stroke="#D2DDEE" strokeWidth={2} />
            <path d={`M ${box(1).r} ${y0} L ${far.r} ${y1}`} stroke="#C8D4E8" strokeWidth={2} />
          </g>
        );
      })}
      {zs.concat([1.1, 1.4, 1.8, 2.4, 3.3, 4.5, 6.2, 9, 14]).map((z, i) => {
        const b = box(z);
        return (
          <g key={i}>
            <path d={`M ${b.l} ${b.t} L ${b.l} ${b.b}`} stroke="#D2DDEE" strokeWidth={2.5 / Math.sqrt(z)} />
            <path d={`M ${b.r} ${b.t} L ${b.r} ${b.b}`} stroke="#C8D4E8" strokeWidth={2.5 / Math.sqrt(z)} />
          </g>
        );
      })}
      {/* the blue band and yellow line on both walls */}
      {[
        [0.42, 0.5, P.blue],
        [0.53, 0.555, P.yellow],
      ].map(([a, c, col], i) => (
        <g key={i}>
          <path d={`M ${box(1).l} ${lerp(box(1).t, box(1).b, a as number)} L ${far.l} ${lerp(far.t, far.b, a as number)} L ${far.l} ${lerp(far.t, far.b, c as number)} L ${box(1).l} ${lerp(box(1).t, box(1).b, c as number)} Z`} fill={col as string} />
          <path d={`M ${box(1).r} ${lerp(box(1).t, box(1).b, a as number)} L ${far.r} ${lerp(far.t, far.b, a as number)} L ${far.r} ${lerp(far.t, far.b, c as number)} L ${box(1).r} ${lerp(box(1).t, box(1).b, c as number)} Z`} fill={col as string} opacity={0.92} />
        </g>
      ))}
      {/* floor guide line (tactile, yellow) */}
      <path d={`M ${vx - 60} ${box(1).b} L ${vx + 60} ${box(1).b} L ${vx + 3} ${far.b} L ${vx - 3} ${far.b} Z`} fill={P.yellow} opacity={0.95} />
      {/* strip lights on the ceiling */}
      {zs.slice(0, 9).map((z, i) => {
        const b = box(z);
        const b2 = box(z * 1.12);
        const on = flick * (0.85 + 0.15 * Math.sin(t * 0.5 + i));
        return (
          <g key={i}>
            <path d={`M ${vx - 180 * k(z)} ${b.t + 40 * k(z)} L ${vx + 180 * k(z)} ${b.t + 40 * k(z)} L ${vx + 180 * k(z * 1.12)} ${b2.t + 40 * k(z * 1.12)} L ${vx - 180 * k(z * 1.12)} ${b2.t + 40 * k(z * 1.12)} Z`} fill="#FFFFFF" opacity={0.6 + 0.4 * on} />
            <ellipse cx={vx} cy={b.t + 60 * k(z)} rx={420 * k(z)} ry={160 * k(z)} fill="url(#gGlowW)" opacity={0.3 * on} />
          </g>
        );
      })}
      {/* the far opening: bright daylight */}
      <rect x={far.l} y={far.t} width={far.r - far.l} height={far.b - far.t} fill="#FFFFFF" />
      <ellipse cx={vx} cy={(far.t + far.b) / 2} rx={240} ry={200} fill="url(#gGlowW)" opacity={0.9} />
      {/* wayfinding: hanging sign */}
      <g transform={`translate(${vx - 250} ${box(1.9).t + 120})`}>
        <path d="M 120 -120 L 120 0 M 380 -120 L 380 0" stroke={P.navy} strokeWidth={6} />
        <Sign x={0} y={0} w={500} h={92} text="PLATFORMS" arrow="right" badge="2" />
      </g>
      {/* soft vignette of the tunnel mouth */}
      <rect x={-400} y={-400} width={1900} height={2800} fill="url(#gFadeDown)" opacity={0.25} />
    </g>
  );
};

// ------------------------------------------------------------------ the night stairs (looking down)
/** A station stairway seen from the top at night. Steps recede toward (540, topY). Returns geometry via stepAt. */
export const stairStep = (i: number) => {
  // i = 0 nearest (bottom of frame) .. 16 furthest (top). Perspective: depth grows by a ratio per step.
  const z = Math.pow(1.13, i);
  const y = 380 + 1540 / z; // screen y of the step's nosing
  const half = 640 / z; // half width
  return { y, half, z };
};
export const StairsNight: React.FC<{ t: number; flick?: number }> = ({ t, flick = 1 }) => {
  const N = 22;
  return (
    <g>
      <rect x={-300} y={-300} width={1700} height={2600} fill="#0B1B4E" />
      {/* the bottom of the stairs: the concourse below, a lit opening */}
      <rect x={340} y={250} width={400} height={170} fill="#2A5CC8" />
      <ellipse cx={540} cy={330} rx={300} ry={160} fill="url(#gGlowW)" opacity={0.7} />
      {Array.from({ length: N }).map((_, k) => {
        const i = N - 1 - k; // draw far first
        const a = stairStep(i);
        const b = stairStep(i + 1);
        const lit = 0.75 + 0.25 * Math.sin(i * 0.9);
        return (
          <g key={i}>
            {/* tread (between this nosing and the next one up the frame) */}
            <path d={`M ${540 - a.half} ${a.y} L ${540 + a.half} ${a.y} L ${540 + b.half} ${b.y} L ${540 - b.half} ${b.y} Z`} fill={i % 2 ? '#D7E2F4' : '#CFDAEE'} opacity={lit} />
            {/* yellow nosing strip */}
            <path d={`M ${540 - a.half} ${a.y} L ${540 + a.half} ${a.y} L ${540 + a.half * 0.985} ${a.y - 22 / a.z} L ${540 - a.half * 0.985} ${a.y - 22 / a.z} Z`} fill={P.yellow} />
          </g>
        );
      })}
      {/* side walls with tiles and the handrails */}
      {[-1, 1].map((sd) => {
        const a = stairStep(0);
        const b = stairStep(N);
        const x0 = 540 + sd * a.half;
        const x1 = 540 + sd * b.half;
        return (
          <g key={sd}>
            <path d={`M ${x0} ${a.y} L ${x1} ${b.y} L ${540 + sd * 900} ${-300} L ${540 + sd * 900} ${2200} Z`} fill={sd < 0 ? '#E8EFFA' : '#DDE7F6'} />
            <path d={`M ${x0} ${a.y} L ${x1} ${b.y} L ${540 + sd * 900} ${-300} L ${540 + sd * 900} ${2200} Z`} fill={P.blue} opacity={0.12} />
            {Array.from({ length: 9 }).map((_, j) => {
              const u = j / 8;
              return <path key={j} d={`M ${x0 + sd * (60 + u * 340)} ${a.y - 120 - u * 900} L ${x1 + sd * (10 + u * 40)} ${b.y - 40 - u * 90}`} stroke="#C4D1E6" strokeWidth={3} />;
            })}
            <path d={`M ${x0 - sd * 30} ${a.y - 260} L ${x1 - sd * 4} ${b.y - 26}`} stroke={P.yellow} strokeWidth={22} strokeLinecap="round" />
            <path d={`M ${x0 - sd * 30} ${a.y - 270} L ${x1 - sd * 4} ${b.y - 30}`} stroke="#FFF1B8" strokeWidth={6} strokeLinecap="round" opacity={0.9} />
          </g>
        );
      })}
      {/* ceiling lights over the stairs */}
      {[0, 1, 2, 3, 4].map((j) => {
        const s = stairStep(j * 3 + 1);
        const on = flick * (0.9 + 0.1 * Math.sin(t * 0.4 + j));
        return <ellipse key={j} cx={540} cy={s.y - 300 / s.z} rx={360 / s.z} ry={120 / s.z} fill="url(#gGlowW)" opacity={0.55 * on} />;
      })}
      <g transform="translate(270 140)">
        <Sign x={0} y={0} w={540} h={96} text="PLATFORM 2" arrow="up" badge="2" />
      </g>
    </g>
  );
};

// ------------------------------------------------------------------ the night platform (side view)
/** An elevated platform at night. The edge is at y=edge; track bed below; canopy above; the city beyond. */
export const PlatformNight: React.FC<{ t: number; edge?: number; x0?: number; x1?: number; light?: number; sign?: boolean; display?: string; displayOn?: number }> = ({ t, edge = 1420, x0 = -900, x1 = 2000, light = 1, sign = true, display = '2  DOWNTOWN   2 MIN', displayOn = 1 }) => (
  <g>
    <SkyNight x0={x0} x1={x1} y0={-700} y1={edge - 330} t={t} />
    <Skyline base={edge - 330} layer={0} seed={31} night x0={x0} x1={x1} />
    <Skyline base={edge - 330} layer={1} seed={32} night x0={x0} x1={x1} hMax={520} />
    <Skyline base={edge - 330} layer={2} seed={33} night x0={x0} x1={x1} hMax={300} hMin={120} litRate={0.6} />
    {/* the far track and parapet */}
    <rect x={x0} y={edge - 330} width={x1 - x0} height={70} fill="#27406F" />
    <rect x={x0} y={edge - 330} width={x1 - x0} height={10} fill="#5B7FBF" />
    <rect x={x0} y={edge - 260} width={x1 - x0} height={260} fill="#1A2E5A" />
    <rect x={x0} y={edge - 150} width={x1 - x0} height={12} fill="#8EA2C8" />
    <rect x={x0} y={edge - 110} width={x1 - x0} height={12} fill="#8EA2C8" />
    {/* the platform slab */}
    <rect x={x0} y={edge} width={x1 - x0} height={900} fill="#C9D5EA" />
    <rect x={x0} y={edge} width={x1 - x0} height={60} fill="#B4C3DD" />
    <rect x={x0} y={edge + 6} width={x1 - x0} height={44} fill={P.yellow} />
    {Array.from({ length: Math.ceil((x1 - x0) / 34) }).map((_, i) => (
      <circle key={i} cx={x0 + 17 + i * 34} cy={edge + 28} r={6} fill="#E0A800" />
    ))}
    <rect x={x0} y={edge + 50} width={x1 - x0} height={260} fill="url(#gFadeDown)" opacity={0.25} />
    {/* canopy columns and roof */}
    {Array.from({ length: Math.ceil((x1 - x0) / 620) }).map((_, i) => {
      const cx = x0 + 500 + i * 620;
      return (
        <g key={i}>
          <rect x={cx - 16} y={-700} width={32} height={edge + 700 + 420} fill="#E8EEF8" />
          <rect x={cx + 6} y={-700} width={10} height={edge + 700 + 420} fill="#BCC9DF" />
          <Contact x={cx} y={edge + 420} rx={80} o={0.6} />
        </g>
      );
    })}
    <rect x={x0} y={-700} width={x1 - x0} height={330} fill="#EEF3FB" />
    <rect x={x0} y={-380} width={x1 - x0} height={14} fill={P.blue} />
    {Array.from({ length: Math.ceil((x1 - x0) / 310) }).map((_, i) => {
      const lx = x0 + 100 + i * 310;
      const on = light * (0.92 + 0.08 * Math.sin(t * 0.3 + i * 1.7));
      return (
        <g key={i}>
          <rect x={lx - 90} y={-366} width={180} height={16} rx={6} fill="#FFFFFF" opacity={0.7 + 0.3 * on} />
          <path d={`M ${lx - 90} -350 L ${lx + 90} -350 L ${lx + 260} ${edge + 200} L ${lx - 260} ${edge + 200} Z`} fill="url(#gBeam)" opacity={0.12 * on} />
        </g>
      );
    })}
    {/* station name sign and the departures display */}
    {sign ? (
      <g>
        <g transform="translate(150 -250)">
          <rect x={0} y={0} width={560} height={130} rx={14} fill={P.navy} />
          <rect x={0} y={110} width={560} height={20} fill={P.yellow} />
          <LineBadge x={74} y={56} r={40} label="2" />
          <text x={140} y={84} fontFamily={F.sign} fontWeight={900} fontSize={72} letterSpacing={3} fill="#FFFFFF">CENTRAL</text>
        </g>
        <g transform="translate(250 -60)">
          <rect x={0} y={0} width={580} height={110} rx={10} fill="#0B1236" stroke="#2B3C77" strokeWidth={6} />
          <text x={26} y={72} fontFamily={F.sign} fontWeight={800} fontSize={46} letterSpacing={3} fill={P.yellow} opacity={displayOn}>{display}</text>
        </g>
      </g>
    ) : null}
  </g>
);

/** A metro car in side view: white body, blue window band, yellow stripe. x is the car's left end, y the rail. */
export const TrainCar: React.FC<{ x: number; y: number; len?: number; door?: number; nose?: boolean; s?: number; lit?: number }> = ({ x, y, len = 1500, door = 0, nose = true, s = 1, lit = 1 }) => {
  const Hh = 520;
  const doors = [300, 900];
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <g transform={`translate(0 ${-Hh - 40})`}>
        <rect x={0} y={0} width={len} height={Hh} rx={nose ? 30 : 6} fill="#F7FAFF" stroke={P.ink} strokeWidth={6} />
        <rect x={0} y={70} width={len} height={200} fill={P.navy} />
        {Array.from({ length: Math.floor(len / 200) }).map((_, i) => (
          <rect key={i} x={40 + i * 200} y={86} width={160} height={168} rx={14} fill={lit > 0.5 ? '#FFF6D6' : '#5D79B8'} opacity={0.95} />
        ))}
        <rect x={0} y={300} width={len} height={30} fill={P.blue} />
        <rect x={0} y={330} width={len} height={14} fill={P.yellow} />
        {doors.map((dx) => (
          <g key={dx}>
            <rect x={dx - 4} y={60} width={188} height={Hh - 70} fill={door > 0.02 ? '#FFF3C4' : '#E3EBF8'} stroke={P.ink} strokeWidth={4} />
            <rect x={dx - 4 - 90 * door} y={60} width={94} height={Hh - 70} fill="#E3EBF8" stroke={P.ink} strokeWidth={4} />
            <rect x={dx + 90 + 90 * door} y={60} width={94} height={Hh - 70} fill="#E3EBF8" stroke={P.ink} strokeWidth={4} />
            <rect x={dx + 16 - 90 * door} y={90} width={54} height={150} rx={8} fill="#BFD6FF" />
            <rect x={dx + 110 + 90 * door} y={90} width={54} height={150} rx={8} fill="#BFD6FF" />
          </g>
        ))}
        {nose ? (
          <g>
            <path d={`M ${len} 0 Q ${len + 210} 30 ${len + 230} ${Hh * 0.6} L ${len + 230} ${Hh} L ${len} ${Hh} Z`} fill="#F7FAFF" stroke={P.ink} strokeWidth={6} />
            <path d={`M ${len + 10} 60 Q ${len + 170} 80 ${len + 196} 250 L ${len + 10} 250 Z`} fill={P.navy} />
            <circle cx={len + 190} cy={Hh * 0.72} r={22} fill="#FFFBE6" stroke={P.ink} strokeWidth={4} />
            <circle cx={len + 190} cy={Hh * 0.72} r={150} fill="url(#gGlowW)" opacity={0.6} />
          </g>
        ) : null}
      </g>
      {[220, len - 220].map((wx) => (
        <g key={wx}>
          <rect x={wx - 120} y={-44} width={240} height={34} rx={10} fill={P.ink} />
          <circle cx={wx - 60} cy={-14} r={26} fill="#3A4566" />
          <circle cx={wx + 60} cy={-14} r={26} fill="#3A4566" />
        </g>
      ))}
    </g>
  );
};

/** The train coming out of the dark: a front view, growing with `p` (0 far .. 1 filling the frame). */
export const TrainFront: React.FC<{ p: number; cx?: number; cy?: number }> = ({ p, cx = 540, cy = 980 }) => {
  const s = 0.22 + 1.25 * Math.pow(p, 1.7);
  return (
    <g transform={`translate(${cx} ${cy}) scale(${s})`}>
      <ellipse cx={0} cy={0} rx={1200} ry={900} fill="url(#gGlowW)" opacity={0.5} />
      <path d="M -420 360 L -420 -260 Q -420 -420 -260 -440 L 260 -440 Q 420 -420 420 -260 L 420 360 Z" fill="#F7FAFF" stroke={P.ink} strokeWidth={10} />
      <path d="M -340 -340 L 340 -340 L 320 -60 L -320 -60 Z" fill={P.navy} />
      <path d="M -300 -320 L -120 -320 L -150 -90 L -300 -90 Z" fill="#FFFFFF" opacity={0.12} />
      <rect x={-420} y={40} width={840} height={60} fill={P.blue} />
      <rect x={-420} y={100} width={840} height={26} fill={P.yellow} />
      <rect x={-150} y={-420} width={300} height={56} rx={8} fill={P.ink} />
      <text x={0} y={-378} textAnchor="middle" fontFamily={F.sign} fontWeight={900} fontSize={44} letterSpacing={3} fill={P.yellow}>2 DOWNTOWN</text>
      {[-260, 260].map((x) => (
        <g key={x}>
          <circle cx={x} cy={220} r={56} fill="#FFFBE6" stroke={P.ink} strokeWidth={8} />
          <circle cx={x} cy={220} r={300} fill="url(#gGlowW)" opacity={0.95} />
        </g>
      ))}
    </g>
  );
};
