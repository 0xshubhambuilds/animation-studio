import React from 'react';
import { clamp, lerp, easeInOut, easeOut, easeIn, backOut, rnd, poseAt, faceAt, walkPose, toWorld, Pose, LEG_LEN, Hero } from '../../engine';
import { P, F, cam, CancelCard, Pulse, Spark, Contact, LineBadge, boltPath } from './theme';
import { Underpass, StairsNight, stairStep, PlatformNight, TrainCar, TrainFront, Skyline, SkyNight } from './sets';
import { SOL, BRO, SHADOW, stand, ShadowGuy, ShadowFace, Person, handAt, headAt } from './cast';
import type { SP } from './shotsA';

const btw = (t: number, a: number, b: number) => clamp((t - a) / (b - a));
const POWERS = [
  { c: P.yellow, icon: 'bolt' },
  { c: '#FFFFFF', icon: 'wing' },
  { c: P.coral, icon: 'fist' },
  { c: '#8FD0FF', icon: 'eye' },
] as const;

/** A power card: what the shadows trade. Dark face, a glowing icon in the power's colour. Centred, 200 x 128 at s=1. */
const PowerCard: React.FC<{ k: number; s?: number; rot?: number; glow?: number; face?: number }> = ({ k, s = 1, rot = 0, glow = 1, face = 1 }) => {
  const pw = POWERS[k % POWERS.length];
  return (
    <g transform={`rotate(${rot}) scale(${s * Math.max(0.04, face)} ${s})`}>
      <rect x={-130} y={-90} width={260} height={180} rx={40} fill={pw.c} opacity={0.22 * glow} />
      <rect x={-100} y={-64} width={200} height={128} rx={16} fill="#1C1850" stroke={pw.c} strokeWidth={6} />
      <rect x={-100} y={22} width={200} height={14} fill={pw.c} opacity={0.85} />
      <g transform="translate(0 -12)" fill={pw.c}>
        {pw.icon === 'bolt' ? <path d={boltPath} transform="scale(0.62)" /> : null}
        {pw.icon === 'wing' ? <path d="M -34 14 Q -20 -30 34 -26 Q 12 -14 16 0 Q 2 -8 -34 14 Z M -30 22 Q -4 6 26 8 Q 6 18 -30 22 Z" /> : null}
        {pw.icon === 'fist' ? <path d="M -26 -18 L 22 -18 Q 32 -18 32 -6 L 32 18 Q 32 30 20 30 L -18 30 Q -30 30 -30 18 L -30 -14 Q -30 -18 -26 -18 Z M -30 -2 L 32 -2" stroke="#1C1850" strokeWidth={4} /> : null}
        {pw.icon === 'eye' ? <g><path d="M -36 0 Q 0 -34 36 0 Q 0 34 -36 0 Z" /><circle r={11} fill="#1C1850" /></g> : null}
      </g>
    </g>
  );
};

/** A shadow's hand (a big dark mitten with the violet aura) for inserts, entering from angle `a` toward (x, y). */
const ShadowHand: React.FC<{ x: number; y: number; a: number; s?: number }> = ({ x, y, a, s = 1 }) => (
  <g transform={`translate(${x} ${y}) rotate(${a}) scale(${s})`} filter="url(#aura)">
    <path d="M -60 0 L -60 1200 L 60 1200 L 60 0 Z" fill={P.shadow} />
    <ellipse cx={0} cy={-30} rx={78} ry={92} fill={P.shadow} />
    <ellipse cx={-70} cy={10} rx={26} ry={44} transform="rotate(-30 -70 10)" fill={P.shadow} />
  </g>
);

// ------------------------------------------------------------------ S11a: the shadows gather in the underpass
const VX = 540;
const VY = 860;
const floorAt = (X: number, z: number) => ({ x: VX + (X - VX) / z, y: VY + 1300 / z });
export const S11a: React.FC<SP> = ({ t }) => {
  const ring: [number, number][] = [
    [40, 2.1],
    [1050, 2.15],
    [250, 3.0],
    [840, 3.05],
    [545, 3.9],
  ];
  const figs = ring.map(([X, z], i) => {
    const arrive = 34 + i * 7;
    const u = easeOut(btw(t, i * 6, arrive));
    const zz = lerp(16 + i * 2, z, u);
    const XX = lerp(VX + (i % 2 ? 160 : -160), X, u);
    const p = floorAt(XX, zz);
    const s = 2.9 / zz;
    const walking = u < 1;
    const facing: 1 | -1 = X < 540 ? 1 : -1;
    const pose: Pose = walking
      ? { ...walkPose(p.x, t * 0.5 + i, p.y, s, {}, facing), yaw: facing * 0.3 }
      : { ...stand(p.x, p.y, s), yaw: facing * 0.55, facing, armL: { a: 40, b: -50 }, armR: { a: 48 + 12 * Math.sin(t * 0.2 + i), b: -60 } };
    return { pose, z: zz, i };
  });
  figs.sort((a, b) => b.z - a.z);
  const flick = 0.8 + 0.2 * (Math.sin(t * 1.7) > 0.3 ? 1 : 0.6);
  // cards passing between neighbours after they arrive
  return (
    <g transform={cam(540, 1000, 1.0 + t * 0.0012)}>
      <Underpass t={t} vx={VX} vy={VY} flick={flick} />
      {figs.map(({ pose, i }) => (
        <g key={i}>
          <ellipse cx={pose.x} cy={pose.y + LEG_LEN * pose.scale + 6 * pose.scale} rx={90 * pose.scale} ry={18 * pose.scale} fill="url(#gPool)" opacity={0.75} />
          <ShadowGuy pose={pose} grin={0.15 + 0.2 * btw(t, 70, 90)} />
        </g>
      ))}
      {[0, 1, 2, 3].map((k) => {
        const u = btw(t, 62 + k * 9, 80 + k * 9);
        if (u <= 0 || u >= 1) return null;
        const A = figs.find((g) => g.i === k)!.pose;
        const B = figs.find((g) => g.i === (k + 1) % 5)!.pose;
        const a = handAt(A, A.facing === 1 ? 'R' : 'L');
        const b = handAt(B, B.facing === 1 ? 'R' : 'L');
        const x = lerp(a.x, b.x, u);
        const y = lerp(a.y, b.y, u) - Math.sin(u * Math.PI) * 120;
        return (
          <g key={k} transform={`translate(${x} ${y})`}>
            <PowerCard k={k} s={0.32} rot={u * 360} />
          </g>
        );
      })}
    </g>
  );
};

// ------------------------------------------------------------------ S11b: trading powers like cards (top-down insert)
export const S11b: React.FC<SP> = ({ t }) => {
  const cards = [0, 1, 2, 3].map((k) => {
    const start = k * 6;
    const u = easeOut(btw(t, start, start + 16));
    const from = [
      [-200, 300],
      [1280, 500],
      [-200, 1500],
      [1280, 1300],
    ][k];
    const to = [
      [430, 820],
      [650, 860],
      [470, 1060],
      [660, 1080],
    ][k];
    return { k, x: lerp(from[0], to[0], u), y: lerp(from[1], to[1], u), rot: lerp(k % 2 ? 140 : -160, (k - 1.5) * 9, u), face: k === 0 ? Math.abs(Math.cos(btw(t, 22, 32) * Math.PI)) : 1 };
  });
  // a hand gathers them into a fan
  const fan = easeInOut(btw(t, 44, 62));
  const fanC = { x: 560, y: 900 };
  return (
    <g transform={cam(540, 960, 1.0 + t * 0.0015, -4)}>
      <rect x={-400} y={-400} width={1900} height={2800} fill="#C9D5E8" />
      {Array.from({ length: 12 }).map((_, i) => (
        <path key={i} d={`M ${-400 + i * 180} -400 L ${-400 + i * 180} 2400`} stroke="#B8C6DD" strokeWidth={4} />
      ))}
      {Array.from({ length: 16 }).map((_, i) => (
        <path key={i} d={`M -400 ${-400 + i * 180} L 1500 ${-400 + i * 180}`} stroke="#B8C6DD" strokeWidth={4} />
      ))}
      <rect x={500} y={-400} width={80} height={2800} fill={P.yellow} opacity={0.9} />
      {Array.from({ length: 30 }).map((_, i) => (
        <circle key={i} cx={520 + (i % 2) * 40} cy={-380 + i * 95} r={9} fill="#E0A800" />
      ))}
      <ellipse cx={540} cy={960} rx={620} ry={560} fill="url(#gPool)" opacity={0.55} />
      {/* hands around the circle */}
      <ShadowHand x={300} y={560} a={140} s={1.1} />
      <ShadowHand x={860} y={640} a={-130} s={1.05} />
      <ShadowHand x={260} y={1330} a={50} s={1.1} />
      {cards.map((c) => {
        const fx = fanC.x + (c.k - 1.5) * 70;
        const fy = fanC.y + Math.abs(c.k - 1.5) * 18;
        const x = lerp(c.x, fx, fan);
        const y = lerp(c.y, fy, fan);
        const rot = lerp(c.rot, (c.k - 1.5) * 16, fan);
        return (
          <g key={c.k} transform={`translate(${x} ${y})`}>
            <PowerCard k={c.k} s={1.35} rot={rot} face={c.face} glow={0.8 + 0.2 * Math.sin(t * 0.4 + c.k)} />
          </g>
        );
      })}
      {fan > 0.05 ? <ShadowHand x={lerp(1100, 610, fan)} y={lerp(1500, 1010, fan)} a={-40} s={1.2} /> : null}
      {/* the bolt card, flipped face up, glints */}
      {t > 30 && t < 46 ? <Spark x={cards[0].x + 60} y={cards[0].y - 50} r={36 * Math.sin(btw(t, 30, 46) * Math.PI)} color={P.yellow2} /> : null}
    </g>
  );
};

// ------------------------------------------------------------------ S12: tonight, up the station stairs
export const S12: React.FC<SP> = ({ t }) => {
  const climbers = [
    [10.5, -300, 0],
    [12.2, 260, 1],
    [14.0, -60, 2],
    [15.6, 380, 3],
    [17.2, -420, 4],
    [18.6, 120, 5],
  ];
  const flick = t > 40 ? (rnd(Math.floor(t / 2), 3) > 0.75 ? 0.55 : 1) : 1;
  return (
    <g transform={cam(540, 960 + t * 0.4, 1.0 + t * 0.0012)}>
      <StairsNight t={t} flick={flick} />
      {climbers
        .map(([i0, X, k]) => {
          const i = i0 - t * 0.085;
          const st = stairStep(i);
          const s = 1.55 / st.z;
          const ph = t * 0.32 + k * 1.3;
          const bob = Math.abs(Math.sin(ph)) * 12 * s;
          const x = 540 + (X * st.half) / 640;
          const pose: Pose = {
            ...stand(x, st.y - bob, s),
            yaw: 0,
            legL: { a: 14 * Math.max(0, Math.sin(ph)), b: -40 * Math.max(0, Math.sin(ph)) },
            legR: { a: 14 * Math.max(0, -Math.sin(ph)), b: -40 * Math.max(0, -Math.sin(ph)) },
            armL: { a: 18 + 10 * Math.sin(ph), b: -16 },
            armR: { a: 18 - 10 * Math.sin(ph), b: -16 },
          };
          return { pose, z: st.z, k };
        })
        .sort((a, b) => b.z - a.z)
        .map(({ pose, k }) => (
          <g key={k}>
            <ellipse cx={pose.x} cy={pose.y + LEG_LEN * pose.scale + 4} rx={80 * pose.scale} ry={16 * pose.scale} fill="url(#gPool)" opacity={0.6} />
            <ShadowGuy pose={pose} grin={0.25} eyes={1} />
          </g>
        ))}
    </g>
  );
};

// ------------------------------------------------------------------ S13a: the card burning a hole in his pocket
export const S13a: React.FC<SP> = ({ t }) => {
  const heat = 0.62 + 0.38 * easeIn(btw(t, 4, 40));
  const hole = easeOut(btw(t, 40, 50));
  const breathe = Math.sin(t * 0.12) * 6;
  return (
    <g transform={cam(540, 960 + breathe, 1.0 + t * 0.002)}>
      {/* the hoodie front, filling the frame */}
      <rect x={-300} y={-300} width={1700} height={2600} fill={P.blue} />
      <path d="M -300 300 Q 540 220 1400 300" stroke={P.blueDeep} strokeWidth={10} fill="none" />
      <path d="M 540 -300 L 540 360" stroke={P.blueDeep} strokeWidth={8} />
      {[-1, 1].map((sd) => (
        <g key={sd}>
          <path d={`M ${540 + sd * 70} -300 Q ${540 + sd * 90} 0 ${540 + sd * 76 + Math.sin(t * 0.1 + sd) * 8} 260`} stroke={P.yellow} strokeWidth={22} fill="none" strokeLinecap="round" />
          <ellipse cx={540 + sd * 76 + Math.sin(t * 0.1 + sd) * 8} cy={276} rx={20} ry={26} fill={P.yellow} stroke={P.ink} strokeWidth={4} />
        </g>
      ))}
      {/* the kangaroo pocket */}
      <path d="M 80 1500 L 180 820 Q 540 760 900 820 L 1000 1500 Z" fill="#2A5AE0" stroke={P.ink} strokeWidth={8} strokeLinejoin="round" />
      <path d="M 180 820 Q 160 1080 80 1500" stroke={P.blueDeep} strokeWidth={34} fill="none" />
      <path d="M 900 820 Q 920 1080 1000 1500" stroke={P.blueDeep} strokeWidth={34} fill="none" />
      {Array.from({ length: 22 }).map((_, i) => (
        <path key={i} d={`M ${190 + i * 32} 836 l 14 0`} stroke="#9CC0FF" strokeWidth={4} opacity={0.6} />
      ))}
      {/* the glow through the fabric, shaped like the card */}
      <g opacity={heat}>
        <ellipse cx={540} cy={1140} rx={520} ry={420} fill="url(#gHeat)" opacity={0.85} />
        <rect x={330} y={1010} width={420} height={264} rx={30} fill="#FFB23A" opacity={0.5 + 0.25 * Math.sin(t * 0.7)} filter="url(#bl14)" />
        <rect x={340} y={1020} width={400} height={244} rx={28} fill="none" stroke="#FFE7A0" strokeWidth={10} opacity={0.45 + 0.2 * Math.sin(t * 0.9)} filter="url(#bl4)" />
        <rect x={340} y={1170} width={400} height={30} fill="#FFE07A" opacity={0.35} filter="url(#bl8)" />
      </g>
      {/* the hole: a scorched ring with the hot card showing through */}
      {hole > 0 ? (
        <g transform={`translate(560 1120) scale(${hole})`}>
          <circle r={96} fill="#3A2A5A" />
          <circle r={84} fill="#FF7A1F" />
          <g transform="translate(-6 4) rotate(-8)">
            <rect x={-120} y={-70} width={240} height={150} rx={18} fill="url(#gCardHot)" />
            <rect x={-120} y={18} width={240} height={22} fill={P.yellow} />
            <circle cx={10} cy={-22} r={26} fill="#FFFFFF" />
            <path d="M -8 -4 L 28 -40" stroke={P.coral} strokeWidth={6} strokeLinecap="round" />
            <circle cx={10} cy={-22} r={26} fill="none" stroke={P.coral} strokeWidth={6} />
          </g>
          <circle r={84} fill="none" stroke="#FFD27A" strokeWidth={10} />
          <circle r={98} fill="none" stroke="#24163E" strokeWidth={14} strokeDasharray="10 8" />
        </g>
      ) : null}
      {/* smoke and embers */}
      {Array.from({ length: 10 }).map((_, i) => {
        const ph = ((t * 0.02 + rnd(7, i)) % 1);
        const x = 300 + rnd(8, i) * 480 + Math.sin(ph * 8 + i) * 40;
        const y = 1000 - ph * 700;
        return <circle key={i} cx={x} cy={y} r={30 + ph * 70} fill="#FFFFFF" opacity={heat * 0.22 * (1 - ph)} />;
      })}
      {Array.from({ length: 12 }).map((_, i) => {
        const ph = ((t * 0.035 + rnd(17, i)) % 1);
        return <circle key={i} cx={420 + rnd(18, i) * 260 + Math.sin(ph * 10 + i) * 30} cy={1100 - ph * 600} r={6} fill={P.yellow2} opacity={heat * (1 - ph)} />;
      })}
    </g>
  );
};

// ------------------------------------------------------------------ S13b: his face, lit from below by the card
export const S13b: React.FC<SP> = ({ t }) => {
  const face = faceAt(t, [[0, 'worried'], [30, 'sad'], [46, 'worried']]);
  const bro = poseAt(t, [
    { f: 0, p: { ...stand(520, 1900, 3.0), yaw: 0.25, armL: { a: 20, b: -40 }, armR: { a: 30, b: -100 }, headTilt: 4, look: 0.2 } },
    { f: 30, p: { headTilt: 8, look: 0 } },
    { f: 48, p: { headTilt: -2, look: -0.9, yaw: 0.05 } },
    { f: 65, p: { headTilt: -3, look: -1 } },
  ]);
  bro.expr = face.expr;
  bro.blink = face.blink;
  const glow = 0.7 + 0.3 * Math.sin(t * 0.5);
  return (
    <g>
      <g transform={cam(540, 900, 1.25)} filter="url(#bl14)">
        <PlatformNight t={t + 1430} sign={false} />
      </g>
      <g transform={cam(540, 960, 1.0 + t * 0.002)}>
        {/* Sol, out of focus behind him */}
        <g filter="url(#bl8)" opacity={0.9}>
          <Hero pose={{ ...stand(900, 1800, 2.4), yaw: -0.5, facing: -1, expr: 'worried' }} shadow={0} rimId="rimNight" look={SOL} />
        </g>
        <Hero pose={bro} shadow={0} rimId="rimWarm" look={BRO} />
        <ellipse cx={560} cy={1640} rx={420} ry={260} fill="url(#gHeat)" opacity={0.55 * glow} />
      </g>
    </g>
  );
};

// ------------------------------------------------------------------ option chips (A and B) for the two choices
const Choice: React.FC<{ letter: 'A' | 'B'; tag: string; p: number; x?: number; y?: number }> = ({ letter, tag, p, x = 540, y = 340 }) => {
  if (p <= 0) return null;
  const s = backOut(clamp(p));
  const dark = letter === 'B';
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <rect x={-250} y={-62} width={500} height={124} rx={62} fill={dark ? P.shadow : '#FFFFFF'} stroke={dark ? '#A99BFF' : P.ink} strokeWidth={6} filter="url(#dropHard)" />
      <circle cx={-188} cy={0} r={50} fill={dark ? P.glowV : P.yellow} stroke={dark ? '#FFFFFF' : P.ink} strokeWidth={5} />
      <text x={-188} y={22} textAnchor="middle" fontFamily={F.sign} fontWeight={900} fontSize={66} fill={dark ? '#FFFFFF' : P.ink}>{letter}</text>
      <text x={34} y={20} textAnchor="middle" fontFamily={F.sign} fontWeight={900} fontSize={54} letterSpacing={2} fill={dark ? '#FFFFFF' : P.ink}>{tag}</text>
    </g>
  );
};

// ------------------------------------------------------------------ S14: option A, stay on the platform
export const S14: React.FC<SP> = ({ t }) => {
  const g = 1700;
  const keep = easeInOut(btw(t, 46, 60));
  const bro = poseAt(t, [
    { f: 0, p: { ...stand(430, g, 1.45), yaw: 0.35, armL: { a: 20, b: -30 }, armR: { a: 30, b: -60 }, expr: 'worried' } },
    { f: 46, p: { armR: { a: 40, b: -80 } } },
    { f: 60, p: { armR: { a: 70, b: -130 }, armL: { a: 50, b: -110 }, tilt: -2, expr: 'worried' } },
    { f: 195, p: { armR: { a: 72, b: -132 }, armL: { a: 52, b: -112 } } },
  ]);
  const bf = faceAt(t, [[0, 'worried'], [62, 'determined'], [120, 'worried']]);
  bro.expr = bf.expr;
  bro.blink = bf.blink;
  const sol: Pose = { ...stand(700, g + 40, 1.95), yaw: -0.45, facing: -1, armL: { a: 20, b: -30 }, armR: { a: 24, b: -20 }, expr: 'worried', look: -0.5 };
  const beams = btw(t, 80, 100);
  const hc = handAt(bro, 'R');
  return (
    <g transform={cam(560 + t * 0.1, 1060, 1.0 + t * 0.0008)}>
      <PlatformNight t={t + 1495} />
      {/* the city handling its own: searchlights and drones beyond the platform */}
      <g opacity={beams}>
        {[0, 1, 2].map((i) => {
          const a = -20 + 40 * Math.sin(t * 0.03 + i * 2.1);
          return <path key={i} d="M -40 0 L 40 0 L 420 -1400 L -420 -1400 Z" transform={`translate(${120 + i * 420} 1090) rotate(${a})`} fill="url(#gBeam)" opacity={0.35} />;
        })}
        {[0, 1].map((i) => {
          const x = 200 + ((t * 2.2 + i * 500) % 1100);
          const y = 300 + i * 120 + Math.sin(t * 0.1 + i) * 30;
          return (
            <g key={i} transform={`translate(${x} ${y})`}>
              <rect x={-30} y={-8} width={60} height={16} rx={8} fill="#DCEBFF" />
              <circle r={7} cy={10} fill={Math.sin(t * 0.9 + i) > 0 ? P.blue2 : P.coral} />
              <circle r={36} cy={10} fill="url(#gGlowW)" opacity={0.5} />
            </g>
          );
        })}
      </g>
      {/* glowing eyes waiting in the dark at the far right, by the stairs */}
      {[0, 1, 2].map((i) => (
        <g key={i} opacity={0.85} transform={`translate(${1030 + i * 30} ${1180 + i * 60})`}>
          <path d="M -24 0 Q -14 -12 -4 0 Q -14 -5 -24 0 Z M 4 0 Q 14 -12 24 0 Q 14 -5 4 0 Z" fill="#FFFFFF" />
          <ellipse cx={0} cy={-2} rx={40} ry={18} fill="url(#gGlowV)" opacity={0.7} />
        </g>
      ))}
      <Person pose={sol} look={SOL} rim="rimNight" />
      <Person pose={bro} look={BRO} rim="rimNight" />
      <g transform={`translate(${hc.x - 10} ${hc.y - 30})`}>
        <CancelCard s={0.24} rot={-6} glow={0.5 + 0.5 * keep} shine={btw(t, 60, 80)} />
      </g>
      <Choice letter="A" tag="STAY" p={btw(t, 0, 9)} y={420} />
    </g>
  );
};

// ------------------------------------------------------------------ S15: option B, step into the shadow
export const S15: React.FC<SP> = ({ t }) => {
  const g = 1700;
  const walkU = easeInOut(btw(t, 8, 44));
  const bx = lerp(380, 600, walkU);
  const tap = btw(t, 48, 70);
  const take = btw(t, 84, 150);
  const fade = btw(t, 150, 190);
  let bro: Pose;
  if (walkU < 1) bro = walkPose(bx, t * 0.5, g, 1.45, { expr: 'determined' }, 1);
  else
    bro = poseAt(t, [
      { f: 44, p: { ...stand(600, g, 1.45), yaw: 0.3, armR: { a: 30, b: -60 }, armL: { a: 20, b: -30 }, expr: 'determined' } },
      { f: 50, p: { armR: { a: 64, b: -150 }, tilt: -3 }, ease: backOut },
      { f: 84, p: { armR: { a: 66, b: -150 }, armL: { a: 40, b: -40 }, headTilt: -6 } },
      { f: 120, p: { armL: { a: 120, b: -20 }, headTilt: -10, squash: -0.03 } },
      { f: 190, p: { armL: { a: 150, b: -10 }, headTilt: -12 } },
    ]);
  const bf = faceAt(t, [[0, 'determined'], [52, 'strain'], [92, 'determined']]);
  bro.expr = bf.expr;
  bro.blink = t > 96 ? 1 : bf.blink;
  const chest = toWorld(bro, { x: 0, y: -70 });
  const shadows: [number, number, number][] = [
    [780, g - 60, 1.5],
    [900, g + 20, 1.7],
    [1000, g - 100, 1.35],
    [700, g - 140, 1.2],
  ];
  return (
    <g transform={cam(lerp(520, 640, easeInOut(btw(t, 0, 60))), 1080, 1.0 + t * 0.0009)}>
      <PlatformNight t={t + 1690} light={1 - 0.3 * take} />
      {/* the shadow's pool spreading across the platform */}
      <ellipse cx={860} cy={g + 10} rx={520} ry={120} fill="url(#gPool)" opacity={0.95} />
      {shadows.map(([x, gy, s], i) => {
        const pose: Pose = { ...stand(x, gy, s), yaw: -0.5, facing: -1, armL: { a: 30, b: -40 }, armR: { a: 26, b: -30 } };
        return <ShadowGuy key={i} pose={pose} grin={lerp(0.5, 0.05, take)} eyes={1} o={1 - 0.55 * take} />;
      })}
      {/* the ribbons: every stolen power pulled into the card on his chest */}
      {take > 0
        ? shadows.map(([x, gy, s], i) => {
            const src = { x, y: gy - LEG_LEN * s - 80 * s };
            const u = clamp(take * 1.4 - i * 0.12);
            if (u <= 0) return null;
            const pw = POWERS[i % POWERS.length];
            const mx = (src.x + chest.x) / 2 + (i % 2 ? 80 : -80);
            const my = Math.min(src.y, chest.y) - 200;
            const d = `M ${src.x} ${src.y} Q ${mx} ${my} ${chest.x} ${chest.y}`;
            return (
              <g key={i}>
                <path d={d} stroke={pw.c} strokeWidth={56} fill="none" strokeLinecap="round" opacity={0.28 * u} filter="url(#bl8)" />
                <path d={d} stroke={pw.c} strokeWidth={18} fill="none" strokeLinecap="round" opacity={0.9 * u} />
                <path d={d} stroke="#FFFFFF" strokeWidth={6} fill="none" strokeLinecap="round" strokeDasharray="50 60" strokeDashoffset={-t * 12} opacity={u} />
              </g>
            );
          })
        : null}
      <g opacity={1 - 0.6 * fade * (Math.sin(t * 2.1) > -0.2 ? 1 : 0.4)}>
        <Person pose={bro} look={BRO} rim={take > 0.1 ? 'rimWarm' : 'rimNight'} contact={0} />
        <g transform={`translate(${chest.x} ${chest.y})`}>
          <CancelCard s={0.22} rot={-4} glow={0.4 + 0.6 * Math.max(tap > 0 && tap < 1 ? 1 - tap : 0, take)} />
        </g>
      </g>
      {/* his feet in the dark */}
      <ellipse cx={bro.x} cy={g + 14} rx={150} ry={40} fill={P.shadow2} opacity={0.75 * walkU} />
      <Pulse x={chest.x} y={chest.y} p={tap} r0={30} r1={360} />
      <Pulse x={chest.x} y={chest.y} p={btw(t, 56, 80)} r0={30} r1={360} color="#FFFFFF" w={10} />
      <circle cx={chest.x} cy={chest.y} r={420} fill="url(#gGlowY)" opacity={0.6 * take + 0.3 * fade} />
      <Choice letter="B" tag="SHADOW" p={btw(t, 6, 16)} y={420} />
    </g>
  );
};

// ------------------------------------------------------------------ S16: the train is arriving
export const S16: React.FC<SP> = ({ t }) => {
  const p = 0.12 + 0.08 * btw(t, 0, 100) + 0.64 * easeIn(btw(t, 0, 100));
  const blink = t > 34 ? (Math.floor(t / 6) % 2 === 0 ? 1 : 0.25) : 1;
  const shake = t > 60 ? Math.sin(t * 2.9) * (t - 60) * 0.12 : 0;
  return (
    <g transform={`translate(${shake} ${shake * 0.6})`}>
      <g transform={cam(540, 960 - t * 0.5, 1.0 + t * 0.0018)}>
        <rect x={-300} y={-300} width={1700} height={2600} fill="#0A1A4C" />
        {/* tunnel mouth and perspective of track and platform */}
        <rect x={300} y={700} width={520} height={420} rx={200} fill="#050C2C" />
        <path d="M -300 2300 L 470 1060 L 650 1060 L 1400 2300 Z" fill="#1A2C5E" />
        {Array.from({ length: 12 }).map((_, i) => {
          const z = Math.pow(1.35, i);
          const y = 1060 + 1240 / z;
          const hw = 1400 / z;
          return <rect key={i} x={560 - hw} y={y} width={hw * 2} height={Math.max(4, 40 / z)} fill="#3A4A78" />;
        })}
        <path d="M 160 2300 L 520 1060 L 534 1060 L 300 2300 Z" fill="#8EA2C8" />
        <path d="M 820 2300 L 590 1060 L 604 1060 L 960 2300 Z" fill="#8EA2C8" />
        {/* the platform on the left with its yellow edge */}
        <path d="M -300 2300 L -300 900 L 440 1050 L 150 2300 Z" fill="#C9D5EA" />
        <path d="M 150 2300 L 440 1050 L 456 1050 L 230 2300 Z" fill={P.yellow} />
        {/* overhead display */}
        <g transform="translate(70 360)">
          <path d="M 150 -400 L 150 0 M 790 -400 L 790 0" stroke="#2B3C77" strokeWidth={10} />
          <rect x={0} y={0} width={940} height={150} rx={14} fill="#0B1236" stroke="#2B3C77" strokeWidth={8} />
          <LineBadge x={84} y={75} r={46} label="2" />
          <text x={160} y={98} fontFamily={F.sign} fontWeight={900} fontSize={60} letterSpacing={3} fill={P.yellow}>DOWNTOWN</text>
          <text x={910} y={98} textAnchor="end" fontFamily={F.sign} fontWeight={900} fontSize={52} letterSpacing={2} fill={P.yellow} opacity={blink}>{t > 34 ? 'ARRIVING' : '1 MIN'}</text>
        </g>
        <TrainFront p={p} cx={560} cy={900 + p * 120} />
        {/* wind streaks rushing out of the tunnel */}
        {Array.from({ length: 16 }).map((_, i) => {
          const ph = (t * 0.06 + rnd(3, i)) % 1;
          const a = rnd(4, i) * Math.PI * 2;
          const r0 = 120 + ph * 900;
          const x = 560 + Math.cos(a) * r0;
          const y = 920 + Math.sin(a) * r0 * 0.8;
          return <path key={i} d={`M ${x} ${y} L ${x + Math.cos(a) * 140 * ph} ${y + Math.sin(a) * 110 * ph}`} stroke="#FFFFFF" strokeWidth={5} opacity={0.5 * ph * (0.35 + 0.65 * btw(t, 10, 30))} strokeLinecap="round" />;
        })}
      </g>
    </g>
  );
};

// ------------------------------------------------------------------ S17: the shadows are smiling
export const S17: React.FC<SP> = ({ t }) => {
  const grin = lerp(0.12, 1, easeInOut(btw(t, 24, 46)));
  const sweep = btw(t, 0, 70);
  const row: [number, number, number][] = [
    [250, 2150, 2.7],
    [800, 2150, 2.7],
    [530, 2240, 3.2],
  ];
  return (
    <g>
      <g transform={cam(540, 900, 1.3)} filter="url(#bl14)">
        <PlatformNight t={t + 1985} sign={false} />
      </g>
      <rect x={0} y={0} width={1080} height={1920} fill={P.shadow2} opacity={0.35} />
      <g transform={cam(540, 960 - t * 0.6, 1.0 + t * 0.003)}>
        {row.map(([x, gy, s], i) => {
          const pose: Pose = { ...stand(x, gy, s), yaw: i === 0 ? 0.25 : i === 1 ? -0.25 : 0, headTilt: (i - 1) * 6 + Math.sin(t * 0.1 + i) * 2, armL: { a: 14, b: -8 }, armR: { a: 14, b: -8 } };
          return <ShadowGuy key={i} pose={pose} grin={grin * (i === 2 ? 1 : 0.85)} eyes={1} look={i === 0 ? 0.6 : i === 1 ? -0.6 : 0} />;
        })}
      </g>
      {/* the train's headlight sweeping across their faces */}
      <rect x={-600 + sweep * 2200} y={-200} width={360} height={2400} fill="url(#gShine)" opacity={0.22} transform="rotate(12 540 960)" />
    </g>
  );
};

// ------------------------------------------------------------------ S18: brother, choose
export const S18: React.FC<SP> = ({ t }) => {
  const push = easeInOut(btw(t, 24, 50));
  const bf = faceAt(t, [[0, 'worried'], [34, 'determined']]);
  const bro: Pose = { ...stand(600, 1800, 2.2), yaw: -0.3, facing: -1, expr: bf.expr, blink: bf.blink, look: lerp(-0.6, 0, push), headTilt: -4, armL: { a: 20, b: -40 }, armR: { a: 30, b: -80 } };
  const h = headAt(bro);
  const z = lerp(1.0, 2.1, push);
  return (
    <g>
      <g transform={cam(540, 900, 1.25)} filter="url(#bl14)">
        <PlatformNight t={t + 2075} sign={false} />
      </g>
      <g transform={cam(lerp(540, h.x, push), lerp(980, h.y + 40, push), z)}>
        <Hero pose={bro} shadow={0} rimId="rimWarm" look={BRO} />
        <ellipse cx={bro.x + 40} cy={1640} rx={360} ry={220} fill="url(#gHeat)" opacity={0.5} />
        {/* the card's glow in his eyes */}
        {[-21, 21].map((ex) => (
          <circle key={ex} cx={h.x + (ex - 0.3 * 30) * 2.2 * 0.92} cy={h.y - 4 * 2.2} r={5} fill={P.yellow2} opacity={0.9 * push} />
        ))}
      </g>
      {/* over Sol's shoulder: her head and shoulder, big and soft in the foreground */}
      <g opacity={1 - push} filter="url(#bl8)">
        <Hero pose={{ ...stand(110, 2700, 3.6), yaw: 0.6, facing: 1, expr: 'worried' }} shadow={0} rimId="rimNight" look={SOL} />
      </g>
    </g>
  );
};

// ------------------------------------------------------------------ S19: the doors open, he has to choose (no voice)
export const S19: React.FC<SP> = ({ t }) => {
  const g = 1700;
  const arrive = easeOut(btw(t, 0, 62));
  const trainX = lerp(1500, -690, arrive);
  const door = easeInOut(btw(t, 72, 86));
  const lookL = easeInOut(btw(t, 92, 104)) * (1 - easeInOut(btw(t, 118, 130)));
  const lookR = easeInOut(btw(t, 118, 130)) * (1 - easeInOut(btw(t, 146, 156)));
  const down = easeInOut(btw(t, 146, 156));
  const push = easeIn(btw(t, 150, 185));
  const breathe = Math.sin(t * 0.21) * 5;
  const bro: Pose = { ...stand(540, g + breathe * 0.2, 1.5), yaw: lerp(0, -0.5, lookL) + lerp(0, 0.5, lookR), facing: lookR > 0.5 ? 1 : -1, look: -lookL + lookR, headTilt: down * 12, expr: down > 0.5 ? 'determined' : 'worried', armL: { a: 20, b: -40 }, armR: { a: lerp(30, 60, down), b: lerp(-60, -120, down) } };
  const h = headAt(bro);
  const hc = handAt(bro, 'R');
  return (
    <g transform={cam(lerp(560 + t * 0.35, h.x, push), lerp(1160 - t * 0.25, h.y + 80, push), lerp(1.12 + t * 0.0009, 2.6, push))}>
      <PlatformNight t={t + 2140} display="2  DOWNTOWN   NOW" />
      <TrainCar x={trainX} y={1410} len={1500} door={door} />
      {/* warm light spilling from the open doors onto the platform (the A side) */}
      <path d={`M ${trainX + 300} 1440 L ${trainX + 480} 1440 L ${trainX + 640} 1900 L ${trainX + 140} 1900 Z`} fill={P.yellow2} opacity={0.35 * door} />
      <path d={`M ${trainX + 900} 1440 L ${trainX + 1080} 1440 L ${trainX + 1240} 1900 L ${trainX + 740} 1900 Z`} fill={P.yellow2} opacity={0.35 * door} />
      {/* the B side: the pool and the shadows waiting on the right */}
      <ellipse cx={960} cy={g + 10} rx={420} ry={110} fill="url(#gPool)" opacity={0.95} />
      {[
        [880, g - 30, 1.45],
        [1010, g + 10, 1.6],
      ].map(([x, gy, s], i) => (
        <ShadowGuy key={i} pose={{ ...stand(x, gy, s), yaw: -0.5, facing: -1, armL: { a: 30, b: -40 }, armR: { a: 26, b: -30 } }} grin={0.85} eyes={1} />
      ))}
      <Person pose={bro} look={BRO} rim="rimNight" />
      <g transform={`translate(${hc.x - 6} ${hc.y - 24})`}>
        <CancelCard s={0.24} rot={-8 + Math.sin(t * 0.3) * 2} glow={0.5 + 0.5 * down + 0.15 * Math.sin(t * 0.4)} heat={0.4 * down} t={t} />
      </g>
    </g>
  );
};

// ------------------------------------------------------------------ S20: the end card (A / B, comment)
// Everything that must be read sits inside the platforms' safe area: y 260..1480, x 90..940 (buttons live right of 940).
export const S20: React.FC<SP> = ({ t }) => {
  const head = backOut(btw(t, 4, 16));
  const a = easeOut(btw(t, 10, 26));
  const b = easeOut(btw(t, 18, 34));
  const c = backOut(btw(t, 30, 44));
  const d = easeOut(btw(t, 40, 54));
  const pulse = 1 + 0.035 * Math.sin(t * 0.16);
  const blinkB = Math.floor(t / 4) % 24 === 0 ? 0.1 : 1;
  const drift = Math.sin(t * 0.02) * 8 - t * 0.22; // a slow constant pan: the hold never freezes
  return (
    <g>
      {/* top: the bright platform side; bottom: the shadow side; the platform edge between them */}
      <rect x={0} y={0} width={1080} height={840} fill="url(#gSkyDay)" />
      <g opacity={0.5} transform={`translate(${drift} 0)`}>
        <Skyline base={840} layer={0} seed={2} x0={-120} x1={1200} />
        <Skyline base={840} layer={1} seed={3} x0={-120} x1={1200} hMax={330} />
      </g>
      <rect x={0} y={780} width={1080} height={1140} fill={P.shadow} />
      <ellipse cx={540 + Math.sin(t * 0.013) * 60} cy={1180} rx={760} ry={520} fill="url(#gGlowV)" opacity={0.4 + 0.08 * Math.sin(t * 0.07)} />
      <path d="M 0 846 L 1080 756 L 1080 812 L 0 902 Z" fill={P.yellow} />
      {Array.from({ length: 28 }).map((_, i) => (
        <circle key={i} cx={20 + i * 40} cy={874 - i * 3.34} r={7} fill="#E0A800" />
      ))}
      {/* shadow eyes drifting in the dark half, low and away from the text */}
      {[0, 1, 2, 3].map((i) => (
        <g key={i} opacity={0.5 * blinkB} transform={`translate(${120 + i * 250 + Math.sin(t * 0.03 + i) * 20} ${1560 + (i % 2) * 120})`}>
          <path d="M -26 0 Q -15 -13 -4 0 Q -15 -5 -26 0 Z M 4 0 Q 15 -13 26 0 Q 15 -5 4 0 Z" fill="#FFFFFF" />
        </g>
      ))}
      {/* header */}
      <g transform={`translate(515 350) scale(${head})`}>
        <text textAnchor="middle" fontFamily={F.sign} fontWeight={900} fontSize={80} letterSpacing={2} fill="#FFFFFF" stroke={P.ink} strokeWidth={13} paintOrder="stroke">BROTHER, CHOOSE.</text>
      </g>
      {/* A */}
      <g transform={`translate(${lerp(-1000, 0, a)} 0)`}>
        <rect x={90} y={420} width={850} height={300} rx={36} fill="#FFFFFF" stroke={P.ink} strokeWidth={7} filter="url(#drop)" />
        <rect x={110} y={440} width={290} height={260} rx={24} fill="#DCEBFF" />
        <rect x={110} y={648} width={290} height={20} fill={P.yellow} />
        <Hero pose={{ ...stand(262, 668, 0.56), yaw: 0.3, expr: 'determined', armR: { a: 60, b: -120 }, armL: { a: 40, b: -100 } }} shadow={0} rimId="rimDay" look={BRO} />
        <g transform={`translate(162 492) scale(${pulse})`}>
          <circle r={58} fill={P.yellow} stroke={P.ink} strokeWidth={6} />
          <text y={29} textAnchor="middle" fontFamily={F.sign} fontWeight={900} fontSize={82} fill={P.ink}>A</text>
        </g>
        <text x={432} y={540} fontFamily={F.sign} fontWeight={800} fontSize={48} letterSpacing={2} fill={P.navy}>STAY ON THE</text>
        <text x={428} y={636} fontFamily={F.sign} fontWeight={900} fontSize={84} letterSpacing={1} fill={P.ink}>PLATFORM</text>
      </g>
      {/* B */}
      <g transform={`translate(${lerp(1000, 0, b)} 0)`}>
        <rect x={90} y={950} width={850} height={300} rx={36} fill="#221C5C" stroke="#A99BFF" strokeWidth={7} filter="url(#drop)" />
        <rect x={110} y={970} width={290} height={260} rx={24} fill={P.shadow2} />
        <ellipse cx={262} cy={1196} rx={130} ry={28} fill="url(#gPool)" />
        <ShadowGuy pose={{ ...stand(336, 1196, 0.46), yaw: -0.4, facing: -1 }} grin={0.9} eyes={blinkB} />
        <Hero pose={{ ...stand(226, 1196, 0.56), yaw: 0.4, expr: 'determined', armR: { a: 64, b: -150 } }} shadow={0} rimId="rimWarm" look={BRO} />
        <g transform={`translate(162 1022) scale(${2 - pulse})`}>
          <circle r={58} fill={P.glowV} stroke="#FFFFFF" strokeWidth={6} />
          <text y={29} textAnchor="middle" fontFamily={F.sign} fontWeight={900} fontSize={82} fill="#FFFFFF">B</text>
        </g>
        <text x={432} y={1070} fontFamily={F.sign} fontWeight={800} fontSize={48} letterSpacing={2} fill="#CFC8FF">STEP INTO</text>
        <text x={428} y={1160} fontFamily={F.sign} fontWeight={900} fontSize={70} letterSpacing={1} fill="#FFFFFF">THE SHADOW</text>
      </g>
      {/* comment prompt and the cliffhanger line */}
      <g transform={`translate(515 1330) scale(${c})`} opacity={c > 0 ? 1 : 0}>
        <rect x={-345} y={-62} width={690} height={124} rx={62} fill={P.yellow} stroke={P.ink} strokeWidth={6} />
        <path d="M -250 58 L -270 112 L -200 60 Z" fill={P.yellow} stroke={P.ink} strokeWidth={6} strokeLinejoin="round" />
        <rect x={-262} y={50} width={70} height={12} fill={P.yellow} />
        <text y={21} textAnchor="middle" fontFamily={F.sign} fontWeight={900} fontSize={60} letterSpacing={3} fill={P.ink}>COMMENT  A  OR  B</text>
      </g>
      <text x={515} y={1452} textAnchor="middle" fontFamily={F.sign} fontWeight={800} fontSize={31} letterSpacing={3} fill="#CFC8FF" opacity={d}>
        EPISODE 2 GOES WHERE YOU SEND HIM
      </text>
    </g>
  );
};
