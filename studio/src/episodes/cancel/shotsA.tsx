import React from 'react';
import { clamp, lerp, easeInOut, easeOut, easeIn, backOut, kf, rnd, poseAt, faceAt, walkPose, joints, toWorld, reachAngle, Pose, LEG_LEN } from '../../engine';
import { P, F, cam, CancelCard, Pulse, Spark, Contact, LineBadge } from './theme';
import { Concourse, Plaza, Chair, Table, SkyDay, Skyline, Bus, NewsWall, Tree, Lamp } from './sets';
import { SOL, BRO, VOLT, VOLT_OFF, STRONG, FLYER, CIV, SHADOW, stand, Cape, Goggles, Emblem, Crackle, ShadowGuy, Person, handAt, headAt, ik } from './cast';
import { Hero } from '../../engine';

export type SP = { t: number; len: number; f: number };
const btw = (t: number, a: number, b: number) => clamp((t - a) / (b - a));

/** A card held in a hand: drawn at the hand of `pose` (side R by default). */
const HeldCard: React.FC<{ pose: Pose; s: number; rot?: number; glow?: number; heat?: number; side?: 'L' | 'R'; dx?: number; dy?: number; t?: number; shine?: number }> = ({ pose, s, rot = -10, glow = 0, heat = 0, side = 'R', dx = 0, dy = -18, t = 0, shine = -1 }) => {
  const h = handAt(pose, side);
  return (
    <g transform={`translate(${h.x + dx * pose.scale} ${h.y + dy * pose.scale})`}>
      <CancelCard s={s} rot={rot} glow={glow} heat={heat} t={t} shine={shine} />
    </g>
  );
};

/** Confetti: seeded pieces falling from (x, y) after burst time b. */
const Confetti: React.FC<{ t: number; b: number; x: number; y: number; n?: number; spread?: number }> = ({ t, b, x, y, n = 46, spread = 520 }) => {
  if (t < b) return null;
  const u = t - b;
  const cols = [P.yellow, '#FFFFFF', P.blue2, P.yellow2, P.coral];
  return (
    <g>
      {Array.from({ length: n }).map((_, i) => {
        const a = (rnd(4, i) - 0.5) * Math.PI * 1.1 - Math.PI / 2;
        const v = 14 + rnd(5, i) * 16;
        const px = x + Math.cos(a) * v * u * 0.9 + Math.sin(u * 0.2 + i) * 14 + (rnd(9, i) - 0.5) * spread * 0.1;
        const py = y + Math.sin(a) * v * u * 0.9 + 0.55 * u * u;
        const rot = u * (8 + rnd(6, i) * 14) + i * 40;
        if (py > 2100) return null;
        return <rect key={i} x={px - 9} y={py - 5} width={18} height={10} rx={2} fill={cols[i % cols.length]} transform={`rotate(${rot} ${px} ${py})`} opacity={clamp(2 - u / 40)} />;
      })}
    </g>
  );
};

/** Dust ring for landings and falls. */
const Dust: React.FC<{ t: number; b: number; x: number; y: number; s?: number }> = ({ t, b, x, y, s = 1 }) => {
  const u = t - b;
  if (u < 0 || u > 26) return null;
  const p = u / 26;
  return (
    <g opacity={1 - p}>
      {Array.from({ length: 9 }).map((_, i) => {
        const sd = i % 2 ? 1 : -1;
        const dx = sd * (40 + i * 22) * s * easeOut(p);
        return <circle key={i} cx={x + dx} cy={y - 10 * s - easeOut(p) * (14 + (i % 3) * 10) * s} r={(22 + (i % 4) * 9) * s * (0.6 + 0.6 * p)} fill="#FFFFFF" opacity={0.85} />;
      })}
    </g>
  );
};

// ------------------------------------------------------------------ S01: the card (hook)
export const S01: React.FC<SP> = ({ t }) => {
  // frame 0 already shows the card mid-flip (the hook has to read on the very first frame)
  const p = easeOut(btw(t, -7, 15));
  const sx = Math.max(0.05, Math.sin((p * Math.PI) / 2));
  const y = lerp(1320, 880, p);
  const rot = lerp(-26, -7, p) + Math.sin(t * 0.07) * 1.1;
  const shine = btw(t, 13, 33);
  const hand = btw(t, 0, 10);
  const s = 2.05 + t * 0.003;
  return (
    <g>
      <g transform={cam(560, 1180, 1.55 + t * 0.002)}>
        <g filter="url(#bl14)">
          <Concourse t={t + 40} id="s01" />
        </g>
      </g>
      <rect x={0} y={0} width={1080} height={1920} fill={P.blue} opacity={0.12} />
      {[0, 1, 2, 3, 4, 5].map((i) => {
        const k = btw(t, 12 + i * 2, 30 + i * 2);
        return k > 0 && k < 1 ? <Spark key={i} x={540 + (rnd(1, i) - 0.5) * 860} y={y + (rnd(2, i) - 0.5) * 620} r={38 * Math.sin(k * Math.PI)} color={i % 2 ? '#FFFFFF' : P.yellow2} rot={k * 90} /> : null;
      })}
      <g transform={`translate(540 ${y})`}>
        {/* the brother's sleeve and palm behind the card, his thumb in front */}
        <g transform={`rotate(${rot})`} opacity={hand}>
          {/* the sleeve comes up from the lower left: a tapered hoodie sleeve with a ribbed cuff */}
          <path d="M -900 1150 L -430 300 Q -400 236 -330 246 L -214 268 Q -160 282 -176 344 L -560 1150 Z" fill={P.blue} stroke={P.ink} strokeWidth={8} strokeLinejoin="round" />
          <path d="M -420 300 Q -400 236 -330 246 L -214 268 Q -160 282 -176 344 L -198 420 L -446 376 Z" fill={P.blueDeep} stroke={P.ink} strokeWidth={8} strokeLinejoin="round" />
          {[-380, -330, -280, -230].map((x) => (
            <path key={x} d={`M ${x} 262 L ${x - 14} 392`} stroke="#1B3FAE" strokeWidth={5} />
          ))}
          <path d="M -380 560 Q -470 800 -640 1100" stroke={P.blueDeep} strokeWidth={8} fill="none" opacity={0.6} />
          {/* palm and fingers behind the card */}
          <ellipse cx={-282} cy={206} rx={92} ry={74} fill="#E7B38E" stroke={P.ink} strokeWidth={8} />
        </g>
        <CancelCard s={s} flip={sx} rot={rot} shine={shine} glow={0.3 + 0.3 * btw(t, 16, 26)} t={t} />
        <g transform={`rotate(${rot})`} opacity={hand}>
          {/* the thumb over the front of the card */}
          <path d="M -332 236 Q -352 150 -300 120 Q -262 104 -250 150 Q -244 190 -270 236 Z" fill="#E7B38E" stroke={P.ink} strokeWidth={8} strokeLinejoin="round" />
          <path d="M -296 140 Q -282 134 -272 146" stroke={P.ink} strokeWidth={4} fill="none" opacity={0.5} />
        </g>
      </g>
    </g>
  );
};

// ------------------------------------------------------------------ S02: Sol and her brother at the gates
export const S02: React.FC<SP> = ({ t }) => {
  const ground = 1665;
  const broFace = faceAt(t, [[0, 'happy'], [56, 'smug']]);
  const bro = poseAt(t, [
    { f: 0, p: { ...stand(360, ground, 1.5), yaw: 0.45, facing: 1, armR: { a: 40, b: -30 }, armL: { a: 12, b: -10 }, expr: broFace.expr } },
    { f: 10, p: { armR: { a: 172, b: 6 }, tilt: -4, squash: -0.04 }, ease: backOut },
    { f: 22, p: { squash: 0, tilt: -2 } },
    { f: 110, p: { armR: { a: 168, b: 10 }, tilt: 0 } },
  ]);
  bro.expr = broFace.expr;
  bro.blink = broFace.blink;
  bro.handR = 'open';
  const solFace = faceAt(t, [[0, 'smug'], [46, 'shock'], [88, 'worried']]);
  const sol = poseAt(t, [
    { f: 0, p: { ...stand(735, ground, 2.0), yaw: -0.5, facing: -1, armL: { a: 14, b: -12 }, armR: { a: 18, b: -20 }, headTilt: -4, look: -0.6 } },
    { f: 44, p: { headTilt: -2 } },
    { f: 52, p: { headTilt: 6, tilt: 4, armL: { a: 34, b: -50 } }, ease: backOut },
    { f: 110, p: { headTilt: 4, tilt: 3 } },
  ]);
  sol.expr = solFace.expr;
  sol.blink = solFace.blink;
  const pulse1 = btw(t, 44, 66);
  const pulse2 = btw(t, 58, 82);
  const ch = handAt(bro, 'R');
  const off = btw(t, 52, 60);
  return (
    <g transform={cam(540 + t * 0.2, 1000, 1.0 + t * 0.0005)}>
      <Concourse t={t + 40} id="s02" />
      {/* a hero poster on the glass: its bolt flickers out when the card first pulses */}
      <g transform="translate(70 520)">
        <rect x={0} y={0} width={290} height={430} rx={10} fill="#FFFFFF" filter="url(#drop)" />
        <rect x={14} y={14} width={262} height={330} rx={6} fill={P.blue} />
        <circle cx={145} cy={180} r={120} fill="url(#gGlowY)" opacity={0.7 * (1 - off) + 0.15 * off * (Math.sin(t * 2.3) > 0 ? 1 : 0)} />
        <g>
          <Hero pose={{ ...stand(145, 330, 0.62), armR: { a: 150, b: -20 }, armL: { a: 30, b: -10 }, expr: 'smug', yaw: 0.2 }} shadow={0} rimId="rimDay" look={off < 1 ? VOLT : VOLT_OFF} />
          <Emblem pose={{ ...stand(145, 330, 0.62), yaw: 0.2 }} on={off < 0.5 || (off < 1 && Math.sin(t * 3) > 0) ? 1 : 0} />
        </g>
        <text x={145} y={388} textAnchor="middle" fontFamily={F.sign} fontWeight={900} fontSize={36} letterSpacing={1.5} fill={P.ink}>CITY HEROES</text>
        <text x={145} y={418} textAnchor="middle" fontFamily={F.sign} fontWeight={800} fontSize={20} letterSpacing={3} fill={off > 0.5 ? P.coral : P.blue}>{off > 0.5 ? 'POWER OFF' : 'ALWAYS ON'}</text>
      </g>
      <Person pose={sol} look={SOL} />
      <Person pose={bro} look={BRO} />
      <Pulse x={ch.x} y={ch.y - 40} p={pulse1} r0={40} r1={330} />
      <Pulse x={ch.x} y={ch.y - 40} p={pulse2} r0={40} r1={330} color="#FFFFFF" w={10} />
      <HeldCard pose={bro} s={0.34} rot={-12 + Math.sin(t * 0.15) * 3} glow={0.25 + 0.75 * (pulse1 > 0 && pulse1 < 1 ? 1 - pulse1 : 0)} t={t} shine={btw(t, 22, 40)} />
    </g>
  );
};

// ------------------------------------------------------------------ S03: a hero lands, the brother taps
export const S03: React.FC<SP> = ({ t }) => {
  const ground = 1700;
  const land = 10;
  const fall = easeIn(btw(t, 0, land));
  const vx = 660;
  const voltFace = faceAt(t, [[0, 'cool'], [24, 'smug'], [44, 'shock']]);
  const volt = poseAt(t, [
    { f: 0, p: { ...stand(vx, ground, 1.85), y: ground - LEG_LEN * 1.85 - 1100, armR: { a: 170, b: 0 }, armL: { a: 150, b: -10 }, legL: { a: -10, b: -20 }, legR: { a: 10, b: -30 }, yaw: -0.3, facing: -1 } },
    { f: land, p: { y: ground - LEG_LEN * 1.85 + 60, squash: 0.22, armR: { a: 70, b: -30 }, armL: { a: 120, b: -40 }, legL: { a: 50, b: -90 }, legR: { a: -30, b: -40 }, tilt: 14 }, ease: (x) => x },
    { f: 22, p: { y: ground - LEG_LEN * 1.85 + 50, squash: 0.08, tilt: 12 } },
    { f: 34, p: { y: ground - LEG_LEN * 1.85, squash: -0.03, tilt: -2, armR: { a: 30, b: -60 }, armL: { a: 30, b: -60 }, legL: { a: 6, b: 0 }, legR: { a: -6, b: 0 } }, ease: backOut },
    { f: 42, p: { squash: 0, tilt: 0 } },
    { f: 48, p: { tilt: 6, armL: { a: 60, b: -40 }, armR: { a: 50, b: -40 } }, ease: backOut },
    { f: 82, p: { tilt: 5 } },
  ]);
  volt.y = t < land ? lerp(ground - LEG_LEN * 1.85 - 1100, ground - LEG_LEN * 1.85 + 60, fall) : volt.y;
  volt.expr = voltFace.expr;
  volt.blink = voltFace.blink;
  // the brother walks in from the left, then reaches the card to Volt's chest on "Tap"
  const walkT = clamp((t - 4) / 30);
  const bx = lerp(-160, 370, easeInOut(walkT));
  const target = toWorld(volt, { x: 0, y: -66 });
  let bro: Pose = walkT < 1 ? walkPose(bx, t * 0.55, ground, 1.45, { expr: 'determined' }, 1) : { ...stand(370, ground, 1.45), yaw: 0.7, facing: 1, expr: 'determined', armL: { a: 14, b: -10 } };
  if (walkT >= 1) {
    const reach = reachAngle(bro, { x: target.x - 20, y: target.y });
    const k = easeOut(btw(t, 34, 40));
    bro = { ...bro, armR: { a: lerp(20, reach, k), b: lerp(-30, 0, k) }, tilt: lerp(0, 8, k), x: lerp(370, 395, k) };
  }
  const tap = btw(t, 40, 62);
  const crackle = t < land ? 0.6 : 1;
  const crack = btw(t, land, land + 6);
  return (
    <g transform={cam(560 + Math.sin(t * 0.05) * 6, 1200, 1.02)}>
      <g transform={t >= land && t < land + 7 ? `translate(${Math.sin(t * 3.1) * 10} ${Math.cos(t * 2.3) * 8})` : undefined}>
        <Plaza t={t + 150} id="s03" />
        <Person pose={{ ...stand(150, 1300, 0.8), yaw: 0.4, expr: t > 44 ? 'shock' : 'happy', armR: { a: 150, b: -20 } }} look={CIV[0]} />
        <Person pose={{ ...stand(980, 1330, 0.85), yaw: -0.5, facing: -1, expr: t > 44 ? 'shock' : 'happy', armL: { a: 140, b: -30 } }} look={CIV[1]} />
        {/* impact crack in the paving */}
        {crack > 0 ? (
          <g opacity={0.8} stroke={P.concrete3} strokeWidth={6} strokeLinecap="round" fill="none">
            {[-1, 1].map((sd) => (
              <path key={sd} d={`M ${vx} ${ground + 6} l ${sd * 90 * crack} ${10 * crack} l ${sd * 60 * crack} ${-14 * crack} l ${sd * 70 * crack} ${18 * crack}`} />
            ))}
          </g>
        ) : null}
        <Cape pose={volt} color={P.coral} shade="#D8413A" t={t} wind={t < land ? -1.6 : 0.4 + 0.3 * Math.sin(t * 0.1)} len={t < land ? 1.2 : 1} />
        <Crackle pose={volt} on={crackle} t={t} />
        <Person pose={volt} look={VOLT} />
        <Emblem pose={volt} on={1} />
        <Dust t={t} b={land} x={vx} y={ground} s={1.5} />
        <Person pose={bro} look={BRO} />
        {walkT >= 1 ? <HeldCard pose={bro} s={0.3} rot={-70} glow={0.3 + 0.7 * (1 - tap)} dx={4} dy={-10} t={t} /> : null}
        <Pulse x={target.x} y={target.y} p={tap} r0={30} r1={300} />
        <Pulse x={target.x} y={target.y} p={btw(t, 46, 70)} r0={30} r1={300} color="#FFFFFF" w={10} />
      </g>
    </g>
  );
};

// ------------------------------------------------------------------ S04: the power drains out of him
export const S04: React.FC<SP> = ({ t }) => {
  const ground = 1700;
  const drain = easeInOut(btw(t, 6, 30));
  const face = faceAt(t, [[0, 'shock'], [30, 'oops'], [44, 'sad']]);
  const volt = poseAt(t, [
    { f: 0, p: { ...stand(660, ground, 1.85), yaw: -0.35, facing: -1, armL: { a: 40, b: -30 }, armR: { a: 30, b: -30 }, tilt: 4 } },
    { f: 30, p: { armL: { a: 36, b: -26 }, armR: { a: 28, b: -26 }, headTilt: 0, tilt: 2 } },
    { f: 46, p: { armL: { a: 112, b: -78 }, armR: { a: 104, b: -74 }, headTilt: 12, look: -0.1, tilt: 4 }, ease: backOut },
    { f: 68, p: { armL: { a: 116, b: -80 }, armR: { a: 108, b: -76 }, headTilt: 14, tilt: 5 } },
  ]);
  volt.expr = face.expr;
  volt.blink = face.blink;
  const head = headAt(volt);
  const z = 1.75 + t * 0.004;
  const away = easeInOut(btw(t, 8, 30));
  const chest = toWorld(volt, { x: 0, y: -66 });
  const bro: Pose = { ...stand(lerp(395, 300, away), ground, 1.45), yaw: 0.7, facing: 1, expr: 'shock', armL: { a: 14, b: -10 } };
  bro.armR = ik(bro, 'R', { x: lerp(chest.x - 30, chest.x - 170, away), y: lerp(chest.y, chest.y + 60, away) });
  return (
    <g transform={cam(head.x - 40, head.y + 190, z)}>
      <g filter="url(#bl8)">
        <Plaza t={t + 232} id="s04" />
      </g>
      <rect x={-400} y={-400} width={1900} height={2800} fill="#FFFFFF" opacity={0.12} />
      <Cape pose={volt} color={drain < 0.5 ? P.coral : '#B9C1CE'} shade={drain < 0.5 ? '#D8413A' : '#9EA7B6'} t={t} wind={0.25 * (1 - drain)} droop={drain} />
      <Crackle pose={volt} on={1 - drain} t={t} r={170} />
      <g opacity={1 - drain}>
        <Hero pose={volt} shadow={0} rimId="rimDay" look={VOLT} />
      </g>
      <g opacity={drain}>
        <Hero pose={volt} shadow={0} rimId="rimDay" look={VOLT_OFF} />
      </g>
      <Emblem pose={volt} on={drain < 0.55 ? 1 : 0} />
      {/* the power leaving: small bolts float up and burst */}
      {Array.from({ length: 9 }).map((_, i) => {
        const b = 8 + i * 3;
        const u = btw(t, b, b + 26);
        if (u <= 0 || u >= 1) return null;
        const x = chest.x + (rnd(3, i) - 0.5) * 260 + Math.sin(u * 6 + i) * 14;
        const y = chest.y - u * 420;
        return (
          <g key={i} transform={`translate(${x} ${y}) scale(${1.1 * (1 - u) + 0.3})`} opacity={1 - u}>
            <path d="M 0 -22 L -8 -2 L 2 -2 L -4 22 L 10 -6 L 0 -6 Z" fill={P.yellow} stroke="#FFFFFF" strokeWidth={2} />
          </g>
        );
      })}
      <Pulse x={chest.x} y={chest.y} p={btw(t, -6, 16)} r0={10} r1={260} w={10} />
      <Person pose={bro} look={BRO} />
      <g opacity={1 - away}>
        <HeldCard pose={bro} s={0.3} rot={-70} glow={0.7} dx={4} dy={-10} t={t} />
      </g>
    </g>
  );
};

// ------------------------------------------------------------------ S05: a party trick
export const S05: React.FC<SP> = ({ t }) => {
  const ground = 1640;
  const up = btw(t, 86, 94);
  const bro = poseAt(t, [
    { f: 0, p: { ...stand(540, ground - 70, 1.35), yaw: 0.1, armL: { a: 60, b: -20 }, armR: { a: 60, b: -20 }, expr: 'happy' } },
    { f: 40, p: { armL: { a: 80, b: -10 }, armR: { a: 80, b: -10 } } },
    { f: 56, p: { tilt: 0, headTilt: 26, armL: { a: 30, b: -60 }, armR: { a: 100, b: -20 }, y: ground - 70 - LEG_LEN * 1.35 + 14 }, ease: easeOut },
    { f: 74, p: { headTilt: 22, y: ground - 70 - LEG_LEN * 1.35 + 12 } },
    { f: 86, p: { headTilt: 0, armL: { a: 150, b: -20 }, armR: { a: 150, b: -20 }, y: ground - 70 - LEG_LEN * 1.35 - 22, squash: -0.05 }, ease: backOut },
    { f: 95, p: { y: ground - 70 - LEG_LEN * 1.35, squash: 0 } },
    { f: 100, p: { armL: { a: 146, b: -24 }, armR: { a: 152, b: -16 } } },
  ]);
  bro.expr = 'happy';
  const cheer = (i: number) => (t < 86 ? 0.35 : 1) * Math.max(0, Math.sin(t * 0.32 + i * 1.7));
  const kid = (x: number, look: number, s: number, i: number, facing: 1 | -1): Pose => ({
    ...stand(x, ground + 40 + (i % 2) * 30, s),
    yaw: facing * 0.6,
    facing,
    expr: t > 86 ? 'happy' : 'smug',
    armL: { a: 120 + 40 * cheer(i), b: -30 },
    armR: { a: 130 + 36 * cheer(i + 1), b: -24 },
    y: ground + 40 + (i % 2) * 30 - LEG_LEN * s - 10 * cheer(i),
    look,
  });
  const solFace = faceAt(t, [[0, 'smug'], [90, 'happy']]);
  return (
    <g transform={cam(540, 1250, 1.0 + t * 0.0006)}>
      <Plaza t={t + 300} id="s05" />
      {/* the sulking ex-hero on a bench, back left */}
      <g>
        <rect x={20} y={1236} width={250} height={22} rx={8} fill={P.navy} />
        <path d="M 40 1258 L 40 1300 M 250 1258 L 250 1300" stroke={P.navy} strokeWidth={8} />
        <Person pose={{ ...stand(150, 1300, 0.78), y: 1236 - 6, legL: { a: 82, b: -84 }, legR: { a: 78, b: -80 }, yaw: 0.8, facing: 1, expr: 'sad', armL: { a: 30, b: -40 }, armR: { a: 30, b: -40 }, headTilt: 10 }} look={VOLT_OFF} contact={0} />
      </g>
      <Person pose={{ ...stand(905, ground - 140, 1.55), yaw: -0.55, facing: -1, armL: { a: 16, b: -10 }, armR: { a: 22, b: -30 }, expr: solFace.expr, blink: solFace.blink, headTilt: -3 }} look={SOL} />
      {/* the stage: a low planter he stands on */}
      <rect x={380} y={ground - 70} width={320} height={110} rx={14} fill="#FFFFFF" stroke={P.concrete3} strokeWidth={4} filter="url(#drop)" />
      <rect x={380} y={ground - 70} width={320} height={22} rx={10} fill={P.yellow} />
      <Person pose={bro} look={BRO} contact={0} />
      <HeldCard pose={bro} s={0.26} rot={-20} glow={0.4 + 0.4 * up} side="R" t={t} />
      <Confetti t={t} b={87} x={540} y={1260} />
      {[
        [150, 0.6, 1.05, 0, 1],
        [300, 0.2, 1.15, 1, 1],
        [800, -0.4, 1.1, 2, -1],
      ].map(([x, lk, s, i, fc]) => (
        <Person key={i} pose={kid(x, lk, s, i, fc as 1 | -1)} look={CIV[(i + 2) % CIV.length]} />
      ))}
    </g>
  );
};

// ------------------------------------------------------------------ S06: the strongman and the chair
export const S06: React.FC<SP> = ({ t }) => {
  const ground = 1730;
  const fallAt = 76;
  const strain = t >= 22 && t < fallAt;
  const jit = strain ? Math.sin(t * 2.7) * 3 : 0;
  const face = faceAt(t, [[0, 'smug'], [22, 'strain'], [fallAt + 2, 'dizzy'], [fallAt + 30, 'oops']]);
  const sc = 1.75;
  const chairX = 640;
  let sm: Pose;
  if (t < fallAt) {
    sm = poseAt(t, [
      { f: 0, p: { ...stand(430, ground, sc), bulk: 1, yaw: 0.55, facing: 1, armL: { a: 60, b: -80 }, armR: { a: 60, b: -80 } } },
      { f: 10, p: { armL: { a: 64, b: -70 }, armR: { a: 56, b: -86 } } },
      { f: 20, p: { tilt: 14, x: 470, legL: { a: 22, b: -40 }, legR: { a: -16, b: -30 }, y: ground - LEG_LEN * sc + 18 }, ease: easeInOut },
      { f: 60, p: { tilt: 8, x: 455, y: ground - LEG_LEN * sc + 10 } },
      { f: 72, p: { tilt: -8, x: 432, legL: { a: 26, b: -30 }, y: ground - LEG_LEN * sc }, ease: easeIn },
    ]);
  } else {
    sm = poseAt(t - fallAt, [
      { f: 0, p: { ...stand(390, ground, sc), bulk: 1, yaw: 0.6, facing: 1, tilt: -16, y: ground - LEG_LEN * sc + 40, armL: { a: 120, b: -30 }, armR: { a: 130, b: -30 }, legL: { a: 70, b: -10 }, legR: { a: 80, b: -20 } } },
      { f: 5, p: { y: ground - 60 * sc, squash: 0.2, tilt: -8, legL: { a: 84, b: -4 }, legR: { a: 90, b: -8 }, armL: { a: 40, b: -40 }, armR: { a: 50, b: -40 } }, ease: easeIn },
      { f: 12, p: { squash: 0, tilt: -6 } },
      { f: 49, p: { tilt: -4, headTilt: 6 } },
    ]);
  }
  const lift = strain ? Math.max(0, Math.sin(t * 0.8)) * 5 + (t > 60 ? 6 : 0) : 0;
  sm.x += jit;
  sm.y += Math.sin(t * 0.25) * 3;
  if (t >= 18 && t < fallAt) {
    const rail = { x: chairX, y: ground - (330 + 14) * 1.08 - lift };
    sm.armR = ik(sm, 'R', { x: rail.x + 44, y: rail.y + 6 + jit }, -1);
    sm.armL = ik(sm, 'L', { x: rail.x - 40, y: rail.y + 10 - jit }, -1);
  }
  sm.expr = face.expr;
  sm.blink = face.blink;
  const drops = strain ? Math.floor((t - 22) / 9) : 0;
  const h = headAt(sm);
  return (
    <g transform={cam(560, 1230, 1.16)}>
      <g transform={t >= fallAt + 4 && t < fallAt + 12 ? `translate(${Math.sin(t * 3.3) * 9} ${Math.cos(t * 2.1) * 7})` : undefined}>
        <Plaza t={t + 400} id="s06" bunting={false} />
        <Table x={930} y={ground - 20} s={1} />
        <Chair x={chairX} y={ground} s={1.08} lift={lift} rot={strain ? Math.sin(t * 2.2) * 0.8 : 0} />
        <Person pose={sm} look={STRONG} />
        <Emblem pose={sm} on={0} kind="star" />
        {/* sweat drops */}
        {Array.from({ length: Math.min(6, drops) }).map((_, i) => {
          const u = btw(t, 22 + i * 9, 22 + i * 9 + 14);
          if (u >= 1) return null;
          const sd = i % 2 ? 1 : -1;
          return <path key={i} d={`M ${h.x + sd * (70 + u * 50)} ${h.y - 40 + u * 60} q 9 14 0 22 q -9 -8 0 -22 Z`} fill="#8FD3FF" stroke={P.ink} strokeWidth={2.5} opacity={1 - u} />;
        })}
        <Dust t={t} b={fallAt + 5} x={sm.x} y={ground} s={1.4} />
        {/* dizzy stars after the fall */}
        {t > fallAt + 6
          ? [0, 1, 2].map((i) => {
              const a = (t - fallAt) * 0.18 + (i * Math.PI * 2) / 3;
              return <Spark key={i} x={h.x + Math.cos(a) * 90} y={h.y - 90 + Math.sin(a) * 22} r={20} color={P.yellow} rot={t * 6} />;
            })
          : null}
      </g>
      {/* a kid laughing in the foreground */}
      <Person pose={{ ...stand(175, 2140, 1.55), yaw: 0.5, facing: 1, expr: t > fallAt ? 'happy' : 'smug', armL: { a: 30, b: -60 }, armR: { a: 40, b: -70 }, y: 2140 - LEG_LEN * 1.55 - (t > fallAt ? 8 * Math.abs(Math.sin(t * 0.5)) : 0) }} look={CIV[2]} />
    </g>
  );
};

// ------------------------------------------------------------------ S07: the flyer takes the bus
export const S07: React.FC<SP> = ({ t }) => {
  const curb = 1455;
  const feet = 1600;
  const sc = 1.5;
  // bus in from the left, stops with its door at the flyer, leaves to the right
  const bs = 0.95;
  const stopX = 770 - 955 * bs;
  const busX = t < 64 ? lerp(-1500, stopX, easeOut(btw(t, 26, 64))) : t < 116 ? stopX : lerp(stopX, 1900, easeIn(btw(t, 116, 165)));
  const door = t < 64 ? 0 : t < 72 ? btw(t, 64, 72) : t < 102 ? 1 : 1 - btw(t, 102, 110);
  const board = btw(t, 82, 100);
  const face = faceAt(t, [[0, 'determined'], [22, 'oops'], [34, 'sad'], [60, 'tired']]);
  let fl: Pose;
  if (t < 34) {
    fl = poseAt(t, [
      { f: 0, p: { ...stand(770, feet, sc), yaw: -0.2, facing: 1, armL: { a: 20, b: -10 }, armR: { a: 20, b: -10 } } },
      { f: 7, p: { squash: 0.16, armL: { a: -30, b: -10 }, armR: { a: -30, b: -10 }, tilt: 6 }, ease: easeOut },
      { f: 13, p: { squash: -0.1, y: feet - LEG_LEN * sc - 120, armL: { a: 172, b: 0 }, armR: { a: 168, b: 0 }, tilt: 0, legL: { a: -6, b: -20 }, legR: { a: 8, b: -30 } }, ease: easeOut },
      { f: 19, p: { squash: 0, y: feet - LEG_LEN * sc - 135 } },
      { f: 25, p: { y: feet - LEG_LEN * sc, squash: 0.14, armL: { a: 60, b: -20 }, armR: { a: 60, b: -20 }, legL: { a: 6, b: 0 }, legR: { a: -6, b: 0 } }, ease: easeIn },
      { f: 33, p: { squash: 0, armL: { a: 18, b: -10 }, armR: { a: 22, b: -12 } } },
    ]);
  } else {
    fl = poseAt(t, [
      { f: 34, p: { ...stand(770, feet, sc), yaw: -0.2, facing: 1, armL: { a: 18, b: -10 }, armR: { a: 22, b: -12 }, headTilt: -6 } },
      { f: 58, p: { yaw: -0.2, headTilt: -4 } },
      { f: 68, p: { yaw: -0.7, facing: -1, headTilt: 0 } },
      { f: 72, p: { yaw: -0.8, armR: { a: 70, b: -40 } } },
      { f: 78, p: { armR: { a: 120, b: -20 } }, ease: backOut },
      { f: 84, p: { armR: { a: 40, b: -30 } } },
      { f: 100, p: { y: feet - LEG_LEN * sc - 110, scale: sc * 0.86, x: 770, yaw: -1 } },
    ]);
    if (board > 0) fl.y = lerp(feet - LEG_LEN * sc, feet - 150 - LEG_LEN * sc * 0.86, easeInOut(board));
  }
  fl.expr = face.expr;
  fl.blink = face.blink;
  const reader = { x: busX + 1060 * bs, y: curb - 330 };
  const beep = btw(t, 78, 96);
  const inside = board > 0.55 && t < 110;
  const seated = t >= 110;
  const capeOut = t > 106;
  return (
    <g transform={cam(560, 1130, 0.98)}>
      <SkyDay x0={-600} x1={1700} y0={-700} y1={curb - 330} t={t + 525} sun={[960, 120]} clouds={5} seed={12} />
      <Skyline base={curb - 330} layer={0} seed={21} x0={-600} x1={1700} />
      <Skyline base={curb - 330} layer={1} seed={22} x0={-600} x1={1700} hMax={460} />
      <Tree x={-60} y={curb - 330} s={0.75} />
      <Tree x={1110} y={curb - 330} s={0.8} />
      {/* far pavement and the road */}
      <rect x={-600} y={curb - 330} width={2300} height={70} fill={P.concrete} />
      <rect x={-600} y={curb - 262} width={2300} height={14} fill={P.concrete3} />
      <rect x={-600} y={curb - 248} width={2300} height={260} fill="#5B6580" />
      {Array.from({ length: 9 }).map((_, i) => (
        <rect key={i} x={-600 + i * 300 - ((t * 0) % 300)} y={curb - 130} width={160} height={12} fill="#FFFFFF" opacity={0.8} />
      ))}
      {/* the bus */}
      <Bus x={busX} y={curb + 6} s={bs} door={door} t={t} bounce={t > 116 ? 2 : 0} />
      {inside ? (
        <g>
          <Cape pose={fl} color="#FFFFFF" shade="#DCE6F5" t={t} wind={0.2} />
          <Hero pose={fl} shadow={0} rimId="rimDay" look={FLYER} />
          <Goggles pose={fl} up={1} />
          {/* door panels close over him */}
          <g transform={`translate(${busX} ${curb + 6}) scale(${bs})`}>
            <g transform="translate(0 -500)">
              <rect x={880 + 75 * door * 0.0} y={50} width={75 * (1 - door * 0.9)} height={350} fill="#DCEBFF" stroke={P.ink} strokeWidth={4} />
              <rect x={955 + 75 * door * 0.9} y={50} width={75 * (1 - door * 0.9)} height={350} fill="#DCEBFF" stroke={P.ink} strokeWidth={4} />
            </g>
          </g>
        </g>
      ) : null}
      {/* once aboard: his sad face in the window by the door, riding away */}
      {seated ? (
        <g>
          <defs>
            <clipPath id="s07win">
              <rect x={busX + 720 * bs} y={curb + 6 + (-500 + 50) * bs} width={150 * bs} height={150 * bs} rx={16 * bs} />
            </clipPath>
          </defs>
          <g clipPath="url(#s07win)">
            <rect x={busX + 720 * bs} y={curb + 6 + (-500 + 50) * bs} width={150 * bs} height={150 * bs} fill="#DCEBFF" />
            <Hero pose={{ ...stand(busX + 795 * bs, curb + 6 + (-500 + 330) * bs, 0.62), yaw: 0.5, facing: 1, expr: 'tired', headTilt: 8 }} shadow={0} rimId="rimDay" look={FLYER} />
            <Goggles pose={{ ...stand(busX + 795 * bs, curb + 6 + (-500 + 330) * bs, 0.62), yaw: 0.5, facing: 1, headTilt: 8 }} up={1} />
            <path d={`M ${busX + 735 * bs} ${curb + 6 + (-500 + 180) * bs} L ${busX + 795 * bs} ${curb + 6 + (-500 + 70) * bs}`} stroke="#FFFFFF" strokeWidth={12} opacity={0.45} strokeLinecap="round" />
          </g>
        </g>
      ) : null}
      {capeOut ? (
        <g transform={`translate(${busX + 955 * bs} ${curb - 260})`}>
          <path d={`M 0 0 Q ${-80 - 40 * Math.sin(t * 0.6)} 30 ${-170 - (t > 116 ? 120 : 0)} ${40 + 30 * Math.sin(t * 0.8)} L ${-160 - (t > 116 ? 110 : 0)} ${110 + 30 * Math.sin(t * 0.8 + 1)} Q ${-70} 90 0 70 Z`} fill="#FFFFFF" stroke={P.ink} strokeWidth={4} />
        </g>
      ) : null}
      <Pulse x={reader.x} y={reader.y} p={beep} r0={10} r1={150} w={8} />
      {/* near kerb and pavement, the shelter and the stop pole */}
      <rect x={-600} y={curb} width={2300} height={30} fill={P.concrete3} />
      <rect x={-600} y={curb + 30} width={2300} height={700} fill={P.concrete} />
      <rect x={-600} y={curb + 30} width={2300} height={18} fill="#FFFFFF" opacity={0.7} />
      {Array.from({ length: 16 }).map((_, i) => (
        <path key={i} d={`M ${-600 + i * 160} ${curb + 30} L ${-760 + i * 200} ${curb + 700}`} stroke={P.concrete2} strokeWidth={3} />
      ))}
      <g transform={`translate(-60 ${curb + 150})`}>
        <Contact x={260} y={8} rx={320} o={0.6} />
        <rect x={0} y={-600} width={520} height={34} rx={8} fill={P.navy} />
        <rect x={0} y={-572} width={520} height={10} fill={P.yellow} />
        <rect x={10} y={-566} width={14} height={566} fill={P.navy} />
        <rect x={496} y={-566} width={14} height={566} fill={P.navy} />
        <rect x={24} y={-550} width={472} height={470} fill="#DCEBFF" opacity={0.4} stroke="#FFFFFF" strokeWidth={3} />
        <path d="M 70 -550 L 170 -80" stroke="#FFFFFF" strokeWidth={16} opacity={0.35} />
        <rect x={300} y={-520} width={170} height={260} rx={6} fill={P.blue} />
        <text x={385} y={-456} textAnchor="middle" fontFamily={F.sign} fontWeight={900} fontSize={44} fill="#FFFFFF">RIDE</text>
        <text x={385} y={-410} textAnchor="middle" fontFamily={F.sign} fontWeight={900} fontSize={44} fill={P.yellow}>THE 7</text>
        <rect x={50} y={-200} width={230} height={22} rx={6} fill={P.navy} />
        <path d="M 70 -178 L 70 -110 M 260 -178 L 260 -110" stroke={P.navy} strokeWidth={8} />
      </g>
      <g transform={`translate(1000 ${curb + 120})`}>
        <rect x={-7} y={-640} width={14} height={640} fill={P.navy} />
        <rect x={-74} y={-730} width={148} height={116} rx={14} fill="#FFFFFF" stroke={P.navy} strokeWidth={6} />
        <LineBadge x={-28} y={-672} r={32} label="7" color={P.blue} text="#FFFFFF" />
        <text x={32} y={-660} textAnchor="middle" fontFamily={F.sign} fontWeight={900} fontSize={32} fill={P.ink}>BUS</text>
      </g>
      {!inside && !seated ? (
        <g>
          <Contact x={fl.x} y={feet + 6} rx={90 * (1 - 0.5 * clamp((feet - LEG_LEN * sc - fl.y) / 140))} o={0.8} />
          <Cape pose={fl} color="#FFFFFF" shade="#DCE6F5" t={t} wind={t < 25 && t > 8 ? -0.8 : 0.25} />
          <Hero pose={fl} shadow={0} rimId="rimDay" look={FLYER} />
          <Emblem pose={fl} on={1} kind="wing" />
          <Goggles pose={fl} up={t < 30 ? 0 : 1} />
          {t >= 68 && t < 92 ? (
            <g transform={`translate(${handAt(fl, 'R').x} ${handAt(fl, 'R').y - 16}) rotate(-20) scale(0.22)`}>
              <rect x={-170} y={-107} width={340} height={214} rx={22} fill="#FFFFFF" stroke={P.ink} strokeWidth={10} />
              <rect x={-170} y={30} width={340} height={44} fill={P.blue} />
            </g>
          ) : null}
        </g>
      ) : null}
    </g>
  );
};

// ------------------------------------------------------------------ S08: then the city noticed
const Phone: React.FC<{ x: number; y: number; s: number; rot?: number }> = ({ x, y, s, rot = 0 }) => (
  <g transform={`translate(${x} ${y}) rotate(${rot}) scale(${s})`}>
    <rect x={-26} y={-46} width={52} height={92} rx={9} fill={P.ink} />
    <rect x={-21} y={-39} width={42} height={76} rx={5} fill="#BFE0FF" />
    <circle cx={0} cy={0} r={60} fill="url(#gGlowW)" opacity={0.5} />
  </g>
);
export const S08: React.FC<SP> = ({ t }) => {
  const on1 = btw(t, 2, 6);
  const on2 = btw(t, 12, 16);
  const on3 = btw(t, 20, 24);
  const cy = 980 - easeInOut(btw(t, 0, 100)) * 120;
  const crowd: [number, number, number, number][] = [
    [90, 2080, 1.55, 0],
    [330, 2140, 1.7, 1],
    [610, 2100, 1.6, 3],
    [860, 2150, 1.75, 4],
    [1040, 2080, 1.5, 0],
  ];
  return (
    <g>
      <g transform={cam(540, cy, 1.0)}>
        <SkyDay x0={-300} x1={1380} y0={-800} y1={1400} t={t + 690} sun={[540, -380]} clouds={4} seed={15} />
        {/* side towers leaning in (looking up the street) */}
        <path d="M -300 1900 L -300 -400 L 180 -260 L 250 1900 Z" fill="#3E74E2" />
        <path d="M 180 -260 L 250 1900 L 300 1900 L 230 -250 Z" fill="#2E5CC4" />
        <path d="M 1380 1900 L 1380 -400 L 900 -260 L 830 1900 Z" fill="#86B6FA" />
        <path d="M 900 -260 L 830 1900 L 780 1900 L 850 -250 Z" fill="#6C9EEA" />
        {Array.from({ length: 14 }).map((_, i) =>
          [0, 1, 2].map((c) => (
            <g key={`${i}-${c}`}>
              <rect x={-250 + c * 140 + i * 4} y={-200 + i * 150} width={90} height={80} fill="#8DB8FF" opacity={0.6} transform={`skewY(${-3})`} />
              <rect x={950 + c * 140 - i * 4} y={-200 + i * 150} width={90} height={80} fill="#DCEBFF" opacity={0.7} transform={`skewY(3)`} />
            </g>
          )),
        )}
        {/* the big screen on the tower ahead */}
        <rect x={250} y={-300} width={580} height={2200} fill="#C4DCFF" />
        <rect x={700} y={-300} width={130} height={2200} fill="#AFCBF6" />
        <NewsWall t={t} on={on1} x={280} y={240} w={520} h={420} headline="HEROES" sub="POWERLESS?" card />
        <NewsWall t={t} on={on2} x={-120} y={760} w={300} h={220} headline="CARD" sub="KID?" />
        <NewsWall t={t} on={on3} x={900} y={820} w={300} h={220} headline="LIVE" sub="CITY HALL" />
        {/* a city drone crossing */}
        {(() => {
          const u = btw(t, 26, 100);
          const dx = lerp(-200, 1300, u);
          const dy = 620 + Math.sin(u * 9) * 20;
          return (
            <g transform={`translate(${dx} ${dy})`}>
              <rect x={-50} y={-12} width={100} height={24} rx={12} fill="#FFFFFF" stroke={P.ink} strokeWidth={4} />
              <path d="M -70 -20 L -20 -20 M 20 -20 L 70 -20" stroke={P.ink} strokeWidth={6} strokeLinecap="round" />
              <circle cx={0} cy={14} r={10} fill={Math.sin(t * 0.8) > 0 ? P.blue2 : P.coral} />
              <circle cx={0} cy={14} r={50} fill="url(#gGlowW)" opacity={0.4} />
            </g>
          );
        })()}
      </g>
      {/* the crowd, looking up, phones out (fixed to the frame, so the tilt reads as parallax) */}
      {crowd.map(([x, gy, s, k], i) => {
        const raise = btw(t, 6 + i * 5, 16 + i * 5);
        const pose: Pose = { ...stand(x, gy, s), yaw: (i % 2 ? -0.35 : 0.35), facing: i % 2 ? -1 : 1, headTilt: i % 2 ? 12 : -12, expr: t > 20 + i * 4 ? 'shock' : 'neutral', armR: { a: lerp(20, 150, easeOut(raise)), b: lerp(-10, -40, raise) }, armL: { a: 16, b: -12 } };
        const hnd = handAt(pose, 'R');
        return (
          <g key={i}>
            <Person pose={pose} look={CIV[k]} contact={0} />
            {raise > 0.3 ? <Phone x={hnd.x} y={hnd.y - 30} s={s * 0.9} rot={-8} /> : null}
          </g>
        );
      })}
    </g>
  );
};

// ------------------------------------------------------------------ S09: the shadow left behind
export const S09: React.FC<SP> = ({ t }) => {
  const ground = 1590;
  const sx0 = 560;
  const walkU = clamp((t - 8) / 110);
  const vx = lerp(sx0, -240, walkU);
  const volt = walkU > 0 ? walkPose(vx, t * 0.42, ground, 1.45, { expr: 'sad', headTilt: 8 }, -1) : { ...stand(sx0, ground, 1.45), yaw: -0.6, facing: -1 as const, expr: 'sad' as const, headTilt: 8 };
  // the cast shadow: stuck to his feet until t=20, then it stays and peels up off the paving
  const stay = t >= 20;
  const shX = stay ? lerp(sx0, vx, 0) : vx;
  const rise = easeInOut(btw(t, 38, 84));
  const sy = lerp(-0.34, 1, rise);
  const skew = lerp(-48, 0, rise);
  const shPose: Pose = { ...(stay ? { ...stand(shX, ground, 1.45), yaw: -0.6, facing: -1 as const, armL: { a: 14, b: -8 }, armR: { a: 14, b: -8 } } : { ...volt }), expr: 'neutral' };
  const fy = ground + 6;
  const eyes = btw(t, 90, 96);
  return (
    <g transform={cam(lerp(500, 560, easeInOut(btw(t, 30, 110))), 1200, 1.32 + t * 0.0016)}>
      <Plaza t={t + 790} id="s09" hz={940} bunting={false} />
      {/* Volt walks away, his own (new) shadow trails him faintly */}
      <g transform={`translate(${volt.x} ${fy}) skewX(-48) scale(1 -0.34) translate(${-volt.x} ${-fy})`} opacity={stay ? 0.2 : 0}>
        <Hero pose={volt} shadow={0} rimId="rimDay" look={SHADOW} />
      </g>
      <Cape pose={volt} color="#B9C1CE" shade="#9EA7B6" t={t} wind={0.1} droop={1} />
      <Person pose={volt} look={VOLT_OFF} />
      <Emblem pose={volt} on={0} />
      {/* the shadow that stayed */}
      <g transform={`translate(${shX} ${fy}) skewX(${skew}) scale(1 ${Math.abs(sy) < 0.02 ? 0.02 : sy}) translate(${-shX} ${-fy})`}>
        <Hero pose={shPose} shadow={0} rimId={rise > 0.15 ? 'aura' : 'rimDay'} look={SHADOW} />
      </g>
      {rise > 0.97 ? <ShadowGuy pose={shPose} eyes={eyes} grin={0.18 * btw(t, 100, 112)} /> : null}
      {rise > 0.2 ? <ellipse cx={shX} cy={fy + 4} rx={110} ry={22} fill="url(#gPool)" opacity={0.7} /> : null}
    </g>
  );
};

// ------------------------------------------------------------------ S10a: a shadow with the power
const Car: React.FC<{ x: number; y: number; s?: number; rot?: number }> = ({ x, y, s = 1, rot = 0 }) => (
  <g transform={`translate(${x} ${y}) rotate(${rot}) scale(${s})`}>
    <path d="M -260 -40 L -250 -110 Q -240 -140 -200 -140 L -150 -140 L -90 -220 Q -80 -232 -60 -232 L 110 -232 Q 130 -232 142 -220 L 200 -140 L 240 -140 Q 268 -136 270 -100 L 270 -40 Z" fill="#FFFFFF" stroke={P.ink} strokeWidth={7} strokeLinejoin="round" />
    <path d="M -130 -146 L -76 -214 L 20 -214 L 20 -146 Z" fill="#BFDBFF" stroke={P.ink} strokeWidth={5} />
    <path d="M 40 -146 L 40 -214 L 110 -214 L 168 -146 Z" fill="#BFDBFF" stroke={P.ink} strokeWidth={5} />
    <rect x={-260} y={-96} width={530} height={22} fill={P.blue} />
    <circle cx={258} cy={-112} r={10} fill="#FFF6C8" stroke={P.ink} strokeWidth={3} />
    {[-160, 160].map((wx) => (
      <g key={wx}>
        <circle cx={wx} cy={-40} r={46} fill={P.ink} />
        <circle cx={wx} cy={-40} r={22} fill="#C9D5EA" />
      </g>
    ))}
  </g>
);
export const S10a: React.FC<SP> = ({ t }) => {
  const ground = 1600;
  const lift = easeInOut(btw(t, 6, 34));
  const sc = 1.6;
  const sh: Pose = poseAt(t, [
    { f: 0, p: { ...stand(560, ground, sc), bulk: 1, yaw: 0.2, armL: { a: 40, b: -30 }, armR: { a: 40, b: -30 }, tilt: 12, legL: { a: 14, b: -20 }, legR: { a: -12, b: -20 } } },
    { f: 34, p: { armL: { a: 168, b: 6 }, armR: { a: 168, b: 6 }, tilt: 0, legL: { a: 8, b: 0 }, legR: { a: -8, b: 0 } }, ease: easeOut },
    { f: 60, p: { armL: { a: 166, b: 8 }, armR: { a: 170, b: 4 } } },
  ]);
  const hL = handAt(sh, 'L');
  const hR = handAt(sh, 'R');
  const carY = lerp(ground + 4, Math.min(hL.y, hR.y) - 6 + 232 * 0.8 * 0.0, lift);
  const carX = lerp(840, (hL.x + hR.x) / 2, lift);
  const fly = btw(t, 12, 52);
  return (
    <g transform={cam(560, 1080 - lift * 60, 0.96 + t * 0.0015)}>
      <SkyDay x0={-600} x1={1700} y0={-800} y1={ground - 300} t={t + 915} sun={[160, -100]} clouds={5} seed={18} />
      <Skyline base={ground - 300} layer={0} seed={41} x0={-600} x1={1700} />
      <Skyline base={ground - 300} layer={1} seed={42} x0={-600} x1={1700} hMax={480} />
      <Skyline base={ground - 300} layer={2} seed={43} x0={-600} x1={1700} hMax={300} hMin={140} />
      <rect x={-600} y={ground - 300} width={2300} height={300} fill="#5B6580" />
      <rect x={-600} y={ground - 170} width={2300} height={12} fill={P.yellow} opacity={0.9} />
      <rect x={-600} y={ground} width={2300} height={900} fill={P.concrete} />
      <rect x={-600} y={ground - 14} width={2300} height={18} fill={P.concrete3} />
      {/* the shadow flyer streaks across the sky with a violet trail */}
      {fly > 0 && fly < 1 ? (
        <g>
          <path d={`M ${lerp(-300, 1500, fly) - 600} ${520 + fly * 80} Q ${lerp(-300, 1500, fly) - 300} ${500 + fly * 60} ${lerp(-300, 1500, fly)} ${470 + fly * 40}`} stroke={P.glowV} strokeWidth={40} strokeLinecap="round" fill="none" opacity={0.35} />
          <ShadowGuy pose={{ ...stand(lerp(-300, 1500, fly), 470 + fly * 40 + 120, 0.6), spin: 80, armL: { a: 170, b: 0 }, armR: { a: 170, b: 0 }, yaw: 0.8 }} grin={0.4} />
        </g>
      ) : null}
      {/* people running for it */}
      {[0, 1].map((i) => {
        const u = btw(t, 8 + i * 6, 70 + i * 6);
        const x = lerp(200 - i * 120, -320 - i * 120, u);
        return <Person key={i} pose={walkPose(x, t * 0.9 + i, ground + 160 + i * 40, 1.1, { expr: 'shock', armL: { a: 150, b: -30 }, armR: { a: 140, b: -20 } }, -1)} look={CIV[i * 3]} />;
      })}
      <Contact x={sh.x} y={ground + 8} rx={150} o={0.9} />
      <ellipse cx={sh.x} cy={ground + 8} rx={150} ry={26} fill="url(#gPool)" opacity={0.75} />
      <ShadowGuy pose={sh} grin={0.2 + 0.6 * lift} />
      {lift < 0.05 ? <Contact x={carX} y={ground + 6} rx={260} o={0.9} /> : null}
      <Car x={carX} y={carY} s={0.8} rot={lift * -6 + Math.sin(t * 0.2) * lift * 2} />
    </g>
  );
};

// ------------------------------------------------------------------ S10b: no one holding the leash
export const S10b: React.FC<SP> = ({ t }) => {
  const drag = easeIn(btw(t, 16, 90));
  const hx = lerp(420, 1250, drag);
  const hy = 1500 + Math.abs(Math.sin(t * 0.45)) * -18 * drag;
  const sx = lerp(820, 1900, drag);
  return (
    <g transform={cam(560 + 330 * easeInOut(btw(t, 26, 90)), 1180 - t * 0.6, 1.0 + t * 0.001)}>
      <SkyDay x0={-600} x1={1700} y0={-800} y1={900} t={t + 975} sun={[220, 0]} clouds={3} seed={19} />
      <Skyline base={900} layer={1} seed={44} x0={-600} x1={1700} />
      <Skyline base={900} layer={2} seed={45} x0={-600} x1={1700} hMax={300} />
      <rect x={-600} y={900} width={2300} height={1200} fill={P.concrete} />
      {[960, 1040, 1160, 1340, 1600, 1960].map((y, i) => (
        <path key={i} d={`M -600 ${y} L 1700 ${y}`} stroke={P.concrete2} strokeWidth={3 + i} />
      ))}
      {Array.from({ length: 14 }).map((_, i) => {
        const x = -900 + i * 220;
        return <path key={i} d={`M ${540 + (x - 540) * 0.25} 900 L ${x} 2100`} stroke={P.concrete2} strokeWidth={3} />;
      })}
      {/* the shadow walking off to the right: the rig at a big scale, only its legs in frame */}
      <ellipse cx={sx} cy={1262} rx={230} ry={36} fill="url(#gPool)" opacity={0.85} />
      {(() => {
        const wp = walkPose(sx, t * 0.36, 1250, 3.4, {}, 1);
        const hnd = handAt(wp, 'L');
        return (
          <g>
            <ShadowGuy pose={wp} grin={0} eyes={0} />
            <path d={`M ${hnd.x} ${hnd.y} Q ${(hnd.x + hx) / 2} ${1440 + 40 * Math.sin(t * 0.3)} ${hx} ${hy - 10}`} stroke={P.navy} strokeWidth={14} fill="none" strokeLinecap="round" />
          </g>
        );
      })()}
      {/* the leash: from the shadow down to a loose handle on the ground */}
      <g transform={`translate(${hx} ${hy}) rotate(${-10 + Math.sin(t * 0.4) * 8 * drag})`}>
        <Contact x={0} y={30} rx={90} o={0.7} />
        <path d="M -70 0 Q -80 -60 0 -62 Q 80 -60 70 0 Q 60 26 0 26 Q -60 26 -70 0 Z" fill="none" stroke={P.yellow} strokeWidth={22} />
        <rect x={-26} y={-12} width={52} height={30} rx={8} fill={P.navy} />
      </g>
      {/* an empty space where a hand should be: a faint dotted ring */}
      <circle cx={hx - 40} cy={hy - 160} r={70} fill="none" stroke={P.ink} strokeOpacity={0.25 * (1 - drag)} strokeWidth={5} strokeDasharray="4 14" />
    </g>
  );
};
