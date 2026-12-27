import React from 'react';
import { Hero, Look, Pose, basePose, joints, toWorld, LEG_LEN, rnd, clamp } from '../../engine';
import { P } from './theme';

// The cast of Cancel, all on the studio's one rig so nobody drifts between shots. Sol (the older sister, yellow
// rain jacket, bob) and her little brother (blue hoodie, drawn at 0.74 of her size) are the leads. The heroes are
// costumes on the same rig plus a cape or goggles; the shadows are the rig in dark light with only eyes and a grin.

const SKIN = '#E7B38E';
const SKIN_SH = '#D29A72';
const HAIR = '#2B1A14';

export const SOL: Look = { skin: SKIN, skinShade: SKIN_SH, hand: SKIN, jacket: P.yellow, jacketShade: '#E8A70C', accent: '#FFFFFF', limb: '#22376F', line: P.ink, shoe: '#FFFFFF', face: P.ink, hair: HAIR, extra: 'bob' };
export const BRO: Look = { skin: SKIN, skinShade: SKIN_SH, hand: SKIN, jacket: P.blue, jacketShade: P.blueDeep, accent: P.yellow, limb: '#22376F', line: P.ink, shoe: '#FFFFFF', face: P.ink, hair: HAIR, extra: 'hood' };
// Volt: the hero who gets tapped. White suit, blue tights, a coral cape. After the tap the colour drains (VOLT_OFF).
export const VOLT: Look = { skin: '#F2CBA8', skinShade: '#DEB08A', hand: '#FFFFFF', jacket: '#FFFFFF', jacketShade: '#D9E5F8', accent: P.yellow, limb: P.blueDeep, line: P.ink, shoe: P.yellow, face: P.ink, hair: '#3B2617' };
export const VOLT_OFF: Look = { ...VOLT, hand: '#D5DAE3', jacket: '#D3D8E1', jacketShade: '#BCC3CF', accent: '#A8B0BE', limb: '#7E889B', shoe: '#9AA3B2' };
// The strongman (broad build via bulk) and the flyer (goggles, white cape).
export const STRONG: Look = { skin: '#C98E68', skinShade: '#B37A56', hand: '#C98E68', jacket: P.yellow, jacketShade: '#E8A70C', accent: P.blue, limb: P.blue, line: P.ink, shoe: P.navy, face: P.ink, hair: '#1E1410' };
export const FLYER: Look = { skin: '#F0C6A2', skinShade: '#DCAB84', hand: '#FFFFFF', jacket: P.blueDeep, jacketShade: '#15389E', accent: '#FFFFFF', limb: P.blueDeep, line: P.ink, shoe: '#FFFFFF', face: P.ink, hair: '#C77B3A' };
// Civilians: muted city clothes inside the palette.
export const CIV: Look[] = [
  { skin: '#F2CFB0', skinShade: '#DDB290', hand: '#F2CFB0', jacket: '#9CC3FF', jacketShade: '#7FA9EE', accent: '#FFFFFF', limb: '#3A4A75', line: P.ink, shoe: '#FFFFFF', face: P.ink, hair: '#5A3A22', extra: 'bob' },
  { skin: '#8E5C3E', skinShade: '#7A4C32', hand: '#8E5C3E', jacket: '#FFFFFF', jacketShade: '#DDE6F5', accent: P.blue, limb: '#2E3E68', line: P.ink, shoe: P.yellow, face: P.ink, hair: '#140E0B' },
  { skin: '#E2AE86', skinShade: '#CC9670', hand: '#E2AE86', jacket: '#FFDD73', jacketShade: '#F0C24A', accent: '#FFFFFF', limb: '#5770A8', line: P.ink, shoe: '#FFFFFF', face: P.ink, hair: '#2A1A12', extra: 'bunches' },
  { skin: '#F4D3B8', skinShade: '#E0B898', hand: '#F4D3B8', jacket: '#4F86E8', jacketShade: '#3C6ED0', accent: P.yellow, limb: '#22376F', line: P.ink, shoe: '#FFFFFF', face: P.ink, hair: '#7A4A2A', extra: 'curls' },
  { skin: '#B97E5A', skinShade: '#A26A48', hand: '#B97E5A', jacket: '#D7E6FF', jacketShade: '#BBD2F7', accent: P.navy, limb: '#3B4C7C', line: P.ink, shoe: P.navy, face: P.ink, hair: '#1B120E', extra: 'suit' },
];
export const SHADOW: Look = { skin: P.shadow, skinShade: P.shadow, hand: P.shadow, jacket: P.shadow, jacketShade: '#100D30', accent: P.shadow, limb: P.shadow, line: P.shadow2, shoe: P.shadow, face: P.shadow, hair: P.shadow };

/** Hip position for feet on the ground at (x, groundY). */
export const stand = (x: number, groundY: number, scale: number, extra: Partial<Pose> = {}): Pose => ({ ...basePose, x, y: groundY - LEG_LEN * scale, scale, ...extra });

/** World position of the head centre and the shoulders, for capes, goggles and the shadows' faces. */
export const headAt = (pose: Pose) => toWorld(pose, joints(pose).head);
export const handAt = (pose: Pose, side: 'L' | 'R') => {
  const j = joints(pose);
  return toWorld(pose, side === 'L' ? j.armL.end : j.armR.end);
};

/** A cape hung from the shoulders, drawn BEFORE the character. wind: -1..1 sideways billow; t animates the hem. */
export const Cape: React.FC<{ pose: Pose; color: string; shade: string; t: number; wind?: number; len?: number; droop?: number }> = ({ pose, color, shade, t, wind = 0.3, len = 1, droop = 0 }) => {
  const j = joints(pose);
  const a = toWorld(pose, { x: j.armL.root.x + 6, y: j.armL.root.y + 4 });
  const b = toWorld(pose, { x: j.armR.root.x - 6, y: j.armR.root.y + 4 });
  const s = pose.scale;
  const L = (150 + 40 * (1 - droop)) * len * s;
  const sw = (wind * 70 + Math.sin(t * 0.21) * 10 * (1 - droop)) * s;
  const spread = (38 - 26 * droop) * s;
  const midX = (a.x + b.x) / 2;
  const hemY = Math.max(a.y, b.y) + L;
  const w1 = Math.sin(t * 0.33) * 8 * s * (1 - droop);
  const d = `M ${a.x} ${a.y} Q ${a.x - spread} ${a.y + L * 0.5} ${midX - spread * 1.6 + sw} ${hemY + w1}
    Q ${midX - spread * 0.5 + sw} ${hemY - 12 * s} ${midX + sw * 0.9} ${hemY + 6 * s - w1}
    Q ${midX + spread * 0.6 + sw} ${hemY + 14 * s} ${midX + spread * 1.6 + sw} ${hemY - w1}
    Q ${b.x + spread} ${b.y + L * 0.5} ${b.x} ${b.y} Z`;
  return (
    <g>
      <path d={d} fill={color} stroke={P.ink} strokeWidth={4 * s} strokeLinejoin="round" />
      <path d={`M ${midX + sw * 0.4} ${a.y + 10 * s} Q ${midX + spread * 0.9 + sw * 0.8} ${hemY - L * 0.4} ${midX + spread * 1.5 + sw} ${hemY - w1 - 6 * s} L ${midX + sw * 0.9} ${hemY + 4 * s - w1} Z`} fill={shade} opacity={0.75} />
    </g>
  );
};

/** Flyer's goggles: a yellow lens band over the eyes, drawn AFTER the character. up: pushed up on the forehead. */
export const Goggles: React.FC<{ pose: Pose; up?: number }> = ({ pose, up = 0 }) => {
  const h = headAt(pose);
  const s = pose.scale;
  const y = h.y - 4 * s - up * 46 * s;
  const yaw = pose.yaw * 26 * s;
  return (
    <g transform={`translate(${h.x + yaw} ${y}) scale(${s * (1 - 0.25 * Math.abs(pose.yaw))} ${s})`}>
      <path d="M -66 -2 Q 0 -14 66 -2" stroke={P.ink} strokeWidth={9} fill="none" />
      {[-22, 22].map((cx) => (
        <g key={cx}>
          <ellipse cx={cx} cy={0} rx={20} ry={15} fill={P.yellow} stroke={P.ink} strokeWidth={5} />
          <ellipse cx={cx - 6} cy={-5} rx={6} ry={4} fill="#FFFFFF" opacity={0.85} />
        </g>
      ))}
    </g>
  );
};

/** A chest emblem (a bolt on a disc) for Volt, drawn AFTER the character. on: 1 lit, 0 drained. */
export const Emblem: React.FC<{ pose: Pose; on: number; kind?: 'bolt' | 'star' | 'wing' }> = ({ pose, on, kind = 'bolt' }) => {
  const c = toWorld(pose, { x: pose.yaw * 6, y: -66 });
  const s = pose.scale * (1 - 0.3 * Math.abs(pose.yaw));
  const fill = on > 0.5 ? P.yellow : '#AEB6C4';
  return (
    <g transform={`translate(${c.x} ${c.y}) scale(${s} ${pose.scale}) rotate(${pose.tilt})`}>
      <circle r={22} fill={on > 0.5 ? P.blue : '#BFC6D2'} stroke={P.ink} strokeWidth={3.5} />
      {kind === 'bolt' ? <path d="M 4 -16 L -9 3 L -1 3 L -5 16 L 9 -3 L 1 -3 Z" fill={fill} /> : null}
      {kind === 'star' ? <path d="M 0 -15 L 4.4 -5 L 15 -4.6 L 6.8 2.4 L 9.3 13 L 0 7.2 L -9.3 13 L -6.8 2.4 L -15 -4.6 L -4.4 -5 Z" fill={fill} /> : null}
      {kind === 'wing' ? <path d="M -14 4 Q -6 -12 14 -10 Q 4 -4 6 2 Q 0 -2 -14 4 Z" fill="#FFFFFF" /> : null}
    </g>
  );
};

/** The power crackle around a hero: small bolts that flicker on a seeded rhythm. on 0..1. */
export const Crackle: React.FC<{ pose: Pose; on: number; t: number; color?: string; r?: number }> = ({ pose, on, t, color = P.yellow, r = 190 }) => {
  if (on <= 0.01) return null;
  const c = toWorld(pose, { x: 0, y: -110 });
  const s = pose.scale;
  return (
    <g opacity={on}>
      <ellipse cx={c.x} cy={c.y} rx={r * 0.9 * s} ry={r * 1.25 * s} fill="url(#gGlowY)" opacity={0.45} />
      {Array.from({ length: 7 }).map((_, i) => {
        const k = Math.floor(t / 3) + i * 7;
        if (rnd(k, i) < 0.45) return null;
        const a = rnd(i, k) * Math.PI * 2;
        const x = c.x + Math.cos(a) * r * 0.75 * s;
        const y = c.y + Math.sin(a) * r * 1.05 * s;
        const rot = (a * 180) / Math.PI + 90;
        return (
          <path key={i} transform={`translate(${x} ${y}) rotate(${rot}) scale(${s * 0.9})`} d="M 0 -22 L -8 -2 L 2 -2 L -4 22 L 10 -6 L 0 -6 Z" fill={color} stroke="#FFFFFF" strokeWidth={2} />
        );
      })}
    </g>
  );
};

/** Eyes and a grin on a shadow: white crescents with a violet glow. grin 0..1 widens the smile. */
export const ShadowFace: React.FC<{ pose: Pose; grin?: number; eyes?: number; look?: number }> = ({ pose, grin = 0.2, eyes = 1, look = 0 }) => {
  const h = headAt(pose);
  const s = pose.scale;
  const yaw = pose.yaw * 24;
  if (eyes <= 0.01 && grin <= 0.01) return null;
  const gw = 18 + 22 * grin;
  return (
    <g transform={`translate(${h.x + (yaw + look * 6) * s} ${h.y}) scale(${s * (1 - 0.25 * Math.abs(pose.yaw))} ${s})`}>
      <g opacity={eyes}>
        <ellipse cx={-20} cy={-8} rx={20} ry={14} fill="url(#gGlowV)" opacity={0.8} />
        <ellipse cx={20} cy={-8} rx={20} ry={14} fill="url(#gGlowV)" opacity={0.8} />
        <path d="M -31 -6 Q -20 -20 -9 -6 Q -20 -11 -31 -6 Z" fill="#FFFFFF" />
        <path d="M 9 -6 Q 20 -20 31 -6 Q 20 -11 9 -6 Z" fill="#FFFFFF" />
      </g>
      {grin > 0.02 ? (
        <path d={`M ${-gw} 18 Q 0 ${18 + 26 * grin} ${gw} 18 Q 0 ${24 + 12 * grin} ${-gw} 18 Z`} fill="#FFFFFF" opacity={clamp(grin * 3)} />
      ) : null}
    </g>
  );
};

/** A shadow figure: the rig in dark light with the violet aura, plus its face. */
export const ShadowGuy: React.FC<{ pose: Pose; grin?: number; eyes?: number; o?: number; look?: number }> = ({ pose, grin = 0.2, eyes = 1, o = 1, look = 0 }) => (
  <g opacity={o}>
    <Hero pose={pose} shadow={0} rimId="aura" look={SHADOW} />
    <ShadowFace pose={pose} grin={grin} eyes={eyes} look={look} />
  </g>
);

/** Draw a character with a soft contact shadow under the feet. */
export const Person: React.FC<{ pose: Pose; look: Look; rim?: string; contact?: number }> = ({ pose, look, rim = 'rimDay', contact = 1 }) => (
  <g>
    {contact > 0 ? <ellipse cx={pose.x} cy={pose.y + LEG_LEN * pose.scale + 8 * pose.scale} rx={64 * pose.scale * (1 + 0.4 * (pose.bulk ?? 0))} ry={12 * pose.scale} fill="url(#gContact)" opacity={contact} /> : null}
    <Hero pose={pose} shadow={0} rimId={rim} look={look} />
  </g>
);

/**
 * Two-bone IK for an arm: the rig angles that put this hand on a world target. bend 1 or -1 picks the elbow side.
 * Rig convention: angle 0 points down, the right arm's +90 points screen-right, the left arm's +90 screen-left;
 * the torso tilt and body spin rotate everything clockwise, so local = world + tilt + spin.
 */
export const ik = (pose: Pose, side: 'L' | 'R', target: { x: number; y: number }, bend: 1 | -1 = 1): { a: number; b: number } => {
  const j = joints(pose);
  const sh = toWorld(pose, side === 'L' ? j.armL.root : j.armR.root);
  const s = pose.scale;
  const l1 = 62 * s;
  const l2 = 58 * s;
  const dx = target.x - sh.x;
  const dy = target.y - sh.y;
  const d = Math.max(1, Math.min(Math.hypot(dx, dy), l1 + l2 - 0.5));
  const deg = 180 / Math.PI;
  const base = Math.atan2(dx, dy) * deg;
  const A = Math.acos(clamp((l1 * l1 + d * d - l2 * l2) / (2 * l1 * d), -1, 1)) * deg;
  const K = 180 - Math.acos(clamp((l1 * l1 + l2 * l2 - d * d) / (2 * l1 * l2), -1, 1)) * deg;
  const upW = base + bend * A;
  const foW = upW - bend * K;
  const rotAll = pose.tilt + pose.spin;
  const ul = upW + rotAll;
  const fl = foW + rotAll;
  return side === 'R' ? { a: ul, b: fl - ul } : { a: -ul, b: -(fl - ul) };
};
