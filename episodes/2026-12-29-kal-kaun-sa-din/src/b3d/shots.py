"""The eight shots: cameras, acting, props and lip-sync, as functions of time, baked to keyframes.

Conventions: world metres; t in seconds on the 28.000 s clock; Blender frame = round(t*30) + 1.
Only quoted dialogue moves a mouth (cues.PHRASES[i]['speaker']); narration never does.
"""
import json
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Vector, Matrix, Quaternion, Euler

from . import common as K, face as F, scene as SC, sharma_home as SH

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cues as CU  # noqa: E402

FPS = CU.FPS
TZ = SH.TABLE['h']


# ------------------------------------------------------------------------------------------------ curves
def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def ease_out_back(x, s=1.4):
    x = min(1.0, max(0.0, x))
    x -= 1
    return x * x * ((s + 1) * x + s) + 1


def track(keys, t, fn=ease):
    """keys: [(t, value)] sorted; value float/tuple. Smooth (eased) segments, holds outside."""
    if t <= keys[0][0]:
        return keys[0][1]
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        if t <= t1:
            u = fn((t - t0) / max(1e-6, t1 - t0))
            if isinstance(v0, (tuple, list)):
                return tuple(a + (b - a) * u for a, b in zip(v0, v1))
            return v0 + (v1 - v0) * u
    return keys[-1][1]


def pulse(t, t0, t1, rise=0.12, fall=0.18):
    if t < t0 - rise or t > t1 + fall:
        return 0.0
    if t < t0:
        return ease((t - (t0 - rise)) / rise)
    if t <= t1:
        return 1.0
    return 1 - ease((t - t1) / fall)


def shot_at(t):
    for s in CU.SHOTS:
        if s['t0'] <= t < s['t1']:
            return s['id']
    return 8


# ------------------------------------------------------------------------------------------------ lip-sync
class Lips:
    """Jaw/round/smile from the VO envelope, only inside quoted-dialogue words of a given speaker."""

    def __init__(self, vo_wav, words_json):
        import soundfile as sf
        x, sr = sf.read(vo_wav, dtype='float32')
        win = int(sr / 100)
        n = len(x) // win
        rms = np.sqrt((x[:n * win].reshape(n, win) ** 2).mean(1) + 1e-12)
        db = 20 * np.log10(rms + 1e-9)
        env = np.clip((db + 42) / 26, 0, 1)
        # smooth (attack faster than release)
        out = np.zeros_like(env)
        a = 0.0
        for i, v in enumerate(env):
            k = 0.55 if v > a else 0.25
            a += (v - a) * k
            out[i] = a
        self.env = out
        self.words = json.load(open(words_json))
        self.spans = {'meera': [], 'kabir': []}
        for w in self.words:
            ph = CU.PHRASES[w['phrase']]
            spk = ph.get('speaker')
            if not spk:
                continue
            if w['k'] < ph.get('quoted_from', 0):
                continue
            self.spans[spk].append(w)

    def at(self, who, t):
        jaw = rnd = wide = 0.0
        for w in self.spans[who]:
            if w['s'] - 0.06 <= t <= w['e'] + 0.04:
                i = int(min(len(self.env) - 1, max(0, (t + 0.03) * 100)))
                e = float(self.env[i])
                cw = w['caption_word'] or w['w']
                jaw = 0.12 + 0.55 * e
                if any(c in cw for c in 'ोौूऊउ'):
                    rnd = 0.65 * e + 0.15
                    jaw *= 0.8
                if any(c in cw for c in 'ीिेैए'):
                    wide = 0.35 * e
                # bilabial onset: lips meet briefly at the start of म/ब/प/भ words
                if cw.strip('“”‘’')[:1] in 'मबपभ' and t < w['s'] + 0.06:
                    jaw *= 0.15
                break
        return jaw, rnd, wide


# ------------------------------------------------------------------------------------------------ blinks
def blink_track(seed, extra=()):
    rnd = random.Random(seed)
    times = []
    t = rnd.uniform(0.6, 1.6)
    while t < CU.DUR:
        times.append(t)
        t += rnd.uniform(2.4, 4.6)
    times += list(extra)
    return sorted(times)


def blink_at(times, t, dur=0.16):
    v = 0.0
    for b in times:
        if b - 0.02 <= t <= b + dur:
            x = (t - b) / dur
            v = max(v, math.sin(math.pi * min(1, max(0, x))) ** 0.7)
    return v


# ------------------------------------------------------------------------------------------------ cameras
# (t, eye position, look-at point, lens mm, focus point or distance, f-stop)
CAMS = {
    1: dict(keys=[(0.0, (-0.206, 0.335, 1.270), (-0.262, 1.00, 1.300), 85),
                  (2.0, (-0.210, 0.355, 1.274), (-0.266, 1.00, 1.306), 85)],
            focus=[(0.0, 'phone'), (1.05, 'phone'), (1.55, 'meera_eyes'), (2.0, 'meera_eyes')], fstop=2.0),
    2: dict(keys=[(2.0, (-0.210, 0.355, 1.274), (-0.266, 1.00, 1.306), 85),
                  (2.55, (-0.20, 0.02, 1.32), (-0.28, 1.00, 1.27), 60),
                  (3.8, (-0.18, -0.42, 1.34), (-0.28, 0.85, 1.10), 45),
                  (5.8, (-0.14, -0.70, 1.33), (-0.26, 0.85, 1.05), 40)],
            focus=[(2.0, 'meera_eyes'), (3.6, 'meera_eyes'), (3.95, 'calendar'), (5.3, 'calendar'), (5.8, 'meera_eyes')], fstop=3.5),
    3: dict(keys=[(5.8, (-0.80, 0.12, 1.06), (0.46, 1.14, 1.06), 50),
                  (9.2, (-0.76, 0.17, 1.06), (0.46, 1.15, 1.06), 50)],
            focus=[(5.8, 'kabir_eyes'), (6.85, 'kabir_eyes'), (7.0, 'calendar'), (7.6, 'calendar'), (7.9, 'kabir_eyes'), (9.2, 'kabir_eyes')], fstop=3.2),
    4: dict(keys=[(9.2, (0.02, -0.62, 1.42), (0.02, 0.92, 1.00), 35),
                  (12.4, (0.03, -0.52, 1.41), (0.03, 0.92, 1.00), 35)],
            focus=[(9.2, 'kabir_eyes'), (12.4, 'kabir_eyes')], fstop=4.5),
    5: dict(keys=[(12.4, (-0.56, -0.917, 0.99), (-0.300, 0.560, 0.874), 85),
                  (16.5, (-0.521, -0.691, 0.98), (-0.300, 0.560, 0.874), 85)],
            focus=[(12.4, 'calendar'), (16.5, 'calendar')], fstop=3.2),
    6: dict(keys=[(16.5, (-0.62, -0.02, 1.08), (0.36, 1.06, 1.05), 50),
                  (19.6, (-0.60, 0.00, 1.08), (0.36, 1.06, 1.05), 50),
                  (20.5, (-0.62, 0.02, 1.04), (-0.56, 0.45, 0.80), 50),
                  (21.1, (-0.62, 0.04, 1.03), (-0.56, 0.45, 0.80), 50)],
            focus=[(16.5, 'calendar'), (17.4, 'calendar'), (17.9, 'kabir_eyes'), (19.6, 'kabir_eyes'), (20.4, 'phone'), (21.1, 'phone')], fstop=3.5),
    7: dict(keys=[(21.1, (0.26, -0.66, 1.44), (0.00, 0.92, 1.06), 35),
                  (24.0, (0.24, -0.58, 1.44), (0.00, 0.92, 1.06), 35)],
            focus=[(21.1, 'kabir_eyes'), (23.0, 'kabir_eyes'), (23.5, 'meera_eyes'), (24.0, 'meera_eyes')], fstop=4.5),
    8: dict(keys=[(24.0, (-0.10, -0.74, 1.37), (-0.13, 0.92, 1.12), 35),
                  (25.3, (-0.07, -0.70, 1.365), (-0.10, 0.92, 1.12), 35),
                  (26.2, (0.06, -0.56, 1.34), (0.08, 0.95, 1.12), 40),
                  (28.0, (0.16, -0.40, 1.31), (0.18, 0.98, 1.12), 42)],
            focus=[(24.0, 'meera_eyes'), (25.0, 'meera_eyes'), (25.4, 'kabir_eyes'), (28.0, 'kabir_eyes')], fstop=3.5),
}


def cam_at(t, points):
    sid = shot_at(t)
    c = CAMS[sid]
    k = c['keys']
    loc = track([(a, b) for a, b, _, _ in k], t)
    tgt = track([(a, b) for a, _, b, _ in k], t)
    lens = track([(a, l) for a, _, _, l in k], t)
    fk = [(a, points(nm, t)) for a, nm in c['focus']]
    fp = Vector(track([(a, tuple(p)) for a, p in fk], t))
    rot = (Vector(tgt) - Vector(loc)).to_track_quat('-Z', 'Y')
    fwd = rot @ Vector((0, 0, -1))
    fd = max(0.05, (fp - Vector(loc)).dot(fwd))
    # gentle handheld-free drift: tiny breathing of the dolly, never shaky
    return dict(loc=Vector(loc), rot=rot, lens=lens, focus=fd, fstop=c['fstop'], shot=sid)


# ------------------------------------------------------------------------------------------------ acting
def local_to_world(kind, p):
    x, y = SH.POS[kind]
    th = math.radians(SH.FACING[kind])
    c, s_ = math.cos(th), math.sin(th)
    return Vector((x + p[0] * c - p[1] * s_, y + p[0] * s_ + p[1] * c, p[2]))


def dir_to_world(kind, d):
    th = math.radians(SH.FACING[kind])
    c, s_ = math.cos(th), math.sin(th)
    return Vector((d[0] * c - d[1] * s_, d[0] * s_ + d[1] * c, d[2]))


CURL = {  # finger curls: (thumb, index, middle, ring, pinky), 0 straight .. 1 fist
    'relaxed': (0.25, 0.22, 0.28, 0.32, 0.36),
    'rest': (0.0, 0.28, 0.34, 0.38, 0.42),      # hand lying on the table: thumb straight (it sank into the top)
    'flat': (0.08, 0.05, 0.05, 0.06, 0.08),
    'point': (0.70, 0.0, 0.92, 0.95, 0.95),
    'hold': (0.45, 0.55, 0.62, 0.66, 0.70),
    'grip': (0.55, 0.62, 0.7, 0.74, 0.78),
    'palm_up': (0.15, 0.18, 0.22, 0.26, 0.30),
    'push': (0.15, 0.25, 0.3, 0.34, 0.4),
}


def curls(keys, t):
    return track([(a, CURL[b] if isinstance(b, str) else b) for a, b in keys], t)


class Acting:
    """All performance curves. Each method returns values at time t."""

    def __init__(self, H, lips):
        self.H = H
        self.lips = lips
        self.blinks = {'meera': blink_track(3, extra=(2.05, 9.25, 16.6, 24.05)),
                       'kabir': blink_track(9, extra=(5.85, 10.7, 21.15, 26.15))}
        s_m = H['meera']['s']
        s_k = H['kabir']['s']
        z = TZ
        # world anchor points
        self.P = {
            'table_m_R': Vector((-0.46, 0.80, z + 0.035)), 'table_m_L': Vector((-0.20, 0.84, z + 0.035)),
            'bowls0': Vector(SH.POS['bowls']) .to_3d() + Vector((0, 0, z)),
        }

    # ---- Meera
    def meera(self, t):
        z = TZ
        out = {}
        # torso / head (local bone rotations, degrees): X nod(+down), Y turn(+ toward her left = screen right), Z tilt
        out['spine'] = track([(0, (-2, 0, 0)), (9.3, (-2, 0, 0)), (9.7, (6, 4, 0)), (10.6, (5, 4, 0)), (11.2, (-2, 0, 0)),
                              (23.2, (-2, 0, 0)), (23.7, (5, 6, 0)), (25.4, (8, 8, 0)), (26.0, (-1, 2, 0))], t)
        out['chest'] = (track([(0, -2), (28, -2)], t) + 0.9 * math.sin(2 * math.pi * 0.26 * t), 0, 0)
        out['neck'] = track([(0, (4, 0, 0)), (28, (4, 0, 0))], t)
        out['head'] = track([
            (0.0, (14, -16, -9)), (0.7, (15, -18, -11)), (1.3, (12, -14, -7)), (2.0, (10, -12, -5)),   # confused tilt over the phone
            (2.6, (0, -6, -2)), (3.8, (0, -4, 0)), (4.2, (16, 20, 0)), (5.2, (16, 24, 2)), (5.8, (4, 30, 0)),
            (9.2, (2, 32, 0)), (9.6, (12, 26, 0)), (10.7, (10, 30, 0)), (11.4, (2, 32, 2)),
            (16.5, (2, 30, 0)), (19.0, (2, 32, 0)), (20.2, (10, -6, -4)), (21.1, (4, 30, 2)),
            (23.0, (4, 32, 3)), (23.4, (14, 20, 2)), (24.1, (6, 32, 4)), (25.0, (12, 36, 3)), (25.6, (2, 32, 6)),
            (26.3, (0, 30, 7)), (28.0, (0, 30, 7))], t)
        # gaze (world point) leads the head by ~0.15 s
        G = {
            'cam1': Vector((-0.22, 0.10, 1.29)), 'phone_hand': Vector((-0.31, 0.75, 1.20)), 'calendar': Vector((-0.30, 0.56, z + 0.12)),
            'kabir_face': Vector((0.40, 1.02, 1.12)), 'bowls': Vector((-0.02, 0.70, z + 0.03)), 'cup': Vector((-0.62, 0.64, z + 0.05)),
            'sponge': Vector((-0.42, 0.74, z + 0.02)), 'kabir_hand': Vector((0.11, 0.83, z + 0.16)), 'phone_table': Vector((-0.36, 0.48, z)),
            'up': Vector((-0.30, 0.0, 1.60))}
        out['gaze'] = Vector(track([
            (0.0, tuple(G['phone_hand'])), (0.45, tuple(G['phone_hand'])), (0.55, tuple(G['cam1'])), (0.95, tuple(G['cam1'])),
            (1.05, tuple(G['phone_hand'])), (1.45, tuple(G['phone_hand'])), (1.55, tuple(G['cam1'])),
            (3.75, tuple(G['cam1'])), (3.9, tuple(G['calendar'])), (5.5, tuple(G['calendar'])), (5.65, tuple(G['kabir_face'])),
            (9.25, tuple(G['kabir_face'])), (9.4, tuple(G['bowls'])), (10.5, tuple(G['bowls'])), (10.65, tuple(G['kabir_face'])),
            (16.5, tuple(G['kabir_face'])), (19.6, tuple(G['kabir_face'])), (19.75, tuple(G['cup'])), (20.9, tuple(G['cup'])),
            (21.05, tuple(G['kabir_face'])), (23.1, tuple(G['kabir_face'])), (23.25, tuple(G['sponge'])), (23.8, tuple(G['sponge'])),
            (23.95, tuple(G['kabir_face'])), (24.9, tuple(G['kabir_face'])), (25.0, tuple(G['kabir_hand'])), (25.45, tuple(G['kabir_hand'])),
            (25.6, tuple(G['kabir_face'])), (28.0, tuple(G['kabir_face']))], t, fn=lambda x: ease(min(1, x * 1.0))))
        # hands: left holds the phone up (shots 1-2), lowers it to her side (3.6-4.5) and keeps it there; the phone
        # is on the table from PHONE_PUT (off-screen, shot 3). Then the arm hangs relaxed at her side. The phone's
        # table spot is beyond the calendar, out of reach of her left hand: laying it there (and the old rest on
        # the table edge, 18 cm from her centre) pushed the left forearm through her belly.
        # right: tap, one finger, slide bowls, cup, sponge
        out['phone_mode'] = 'hand' if t < PHONE_PUT else 'table'
        hang, hang_f, hang_d = hang_l()
        out['hand.L'] = (hang, hang_f, hang_d)     # used from PHONE_PUT on; before that the phone grip drives it
        out['curl.L'] = curls([(0, 'hold'), (PHONE_PUT, 'hold'), (PHONE_PUT + 0.3, 'relaxed'), (28, 'relaxed')], t)
        # right hand
        scr = phone_matrix(0.1) @ Vector((0.014, 0.060, 0.0115))
        fd_tap = Vector((0.10, 0.82, -0.56)).normalized()
        tapR = scr - fd_tap * 0.165
        fingerR = local_to_world('meera', (-0.11, -0.27, 1.25))
        frontR = local_to_world('meera', (-0.10, -0.36, 1.02))
        restR = Vector((-0.55, 0.79, z + 0.04))
        cup0 = Vector(SH.POS['cup'] + (z,))
        bowl_a = Vector(SH.POS['bowls'] + (z,)) - Vector((0.035, 0.0, -0.03)) + Vector((0.02, 0.0, -0.01))
        bowl_b = Vector((0.11, 0.70, z + 0.03))
        sponge0 = Vector(SH.POS['sponge'] + (z + 0.03,))
        drop = Vector((0.11, 0.83, z + 0.25))
        R = track([
            (0.0, (-0.42, 0.82, 1.00)), (2.25, (-0.43, 0.80, 1.02)), (2.70, tuple(fingerR)), (3.45, tuple(fingerR + Vector((0, 0, -0.01)))),
            (3.9, tuple(frontR)), (4.45, tuple(restR)), (9.25, tuple(restR)),
            (9.45, tuple(bowl_a + Vector((-0.02, 0.0, 0.01)))), (10.35, tuple(bowl_b)), (10.7, tuple(bowl_b + Vector((-0.06, 0.04, 0.06)))),
            (11.3, tuple(restR)), (19.3, tuple(restR)), (19.7, tuple(cup0 + Vector((0.05, 0.0, 0.05)))), (20.0, tuple(cup0 + Vector((0.06, 0.02, 0.13)))),
            (20.45, tuple(cup0 + Vector((0.06, 0.02, 0.12)))), (20.8, tuple(cup0 + Vector((0.05, 0.0, 0.05)))),
            (21.0, tuple(cup0 + Vector((0.05, 0.06, 0.10)))), (21.3, tuple(restR)),     # lift off the cup, fingers clear the table
            (23.05, tuple(restR)), (23.45, tuple(sponge0 + Vector((-0.03, 0.0, 0.03)))), (23.75, tuple(sponge0 + Vector((0.0, 0.03, 0.12)))),
            (24.6, tuple(drop + Vector((-0.10, 0.02, 0.0)))), (25.0, tuple(drop)), (25.35, tuple(drop + Vector((-0.02, 0.0, 0.04)))),
            (26.0, (-0.33, 0.78, 1.06)), (28.0, (-0.33, 0.78, 1.05))], t)
        fdir = track([(0, (0.5, -0.4, -0.75)), (2.25, (0.5, -0.4, -0.75)),
                      (2.70, (0.05, -0.15, 1.0)), (3.45, (0.05, -0.15, 1.0)), (3.9, (0.5, -0.5, -0.7)), (4.4, (0.45, -0.75, -0.5)),
                      (9.25, (0.45, -0.75, -0.5)), (9.45, (0.75, -0.2, -0.6)), (10.35, (0.85, -0.1, -0.5)), (11.3, (0.45, -0.75, -0.5)),
                      (19.3, (0.45, -0.75, -0.5)), (19.7, (0.5, 0.2, -0.85)), (20.8, (0.5, 0.2, -0.85)), (21.3, (0.45, -0.75, -0.5)),
                      (23.05, (0.45, -0.75, -0.5)), (23.45, (0.4, 0.3, -0.85)), (23.75, (0.6, 0.3, -0.75)), (25.0, (0.75, 0.1, -0.65)),
                      (25.35, (0.6, 0.0, -0.8)), (26.0, (0.3, -0.6, -0.75)), (28.0, (0.3, -0.6, -0.75))], t)
        dors = track([(0, (0, 0, 1)), (2.25, (0, 0, 1)), (2.70, (-0.3, -0.95, 0.0)),
                      (3.45, (-0.3, -0.95, 0.0)), (3.9, (0, 0, 1)), (9.25, (0, 0, 1)), (9.45, (-0.5, -0.1, 0.85)), (10.35, (-0.5, -0.1, 0.85)),
                      (11.3, (0, 0, 1)), (19.3, (0, 0, 1)), (19.7, (-0.85, 0.2, 0.2)), (20.8, (-0.85, 0.2, 0.2)), (21.3, (0, 0, 1)),
                      (23.05, (0, 0, 1)), (23.45, (0, 0, 1)), (24.6, (0, 0.1, 1)), (25.0, (0, 0.2, 1)), (26.0, (0, 0, 1)), (28.0, (0, 0, 1))], t)
        out['hand.R'] = (Vector(R), fdir, dors)
        out['curl.R'] = curls([(0, 'relaxed'), (2.25, 'relaxed'), (2.6, 'point'), (3.45, 'point'),
                               (3.9, 'relaxed'), (9.25, 'relaxed'), (9.45, 'push'), (10.35, 'push'), (11.3, 'relaxed'),
                               (19.5, 'relaxed'), (19.75, 'grip'), (20.8, 'grip'), (21.1, 'relaxed'), (23.3, 'relaxed'),
                               (23.6, 'hold'), (24.95, 'hold'), (25.1, 'flat'), (25.6, 'relaxed'), (28, 'relaxed')], t)
        # left elbow: out/back while the phone is up, straight back once the arm hangs
        out['pole.L'] = local_to_world('meera', track([(0, (0.45, 0.35, 0.95)), (3.6, (0.45, 0.35, 0.95)),
                                                       (4.5, (0.28, 0.50, 1.00)), (28, (0.28, 0.50, 1.00))], t))
        out['pole.R'] = local_to_world('meera', (-0.40, 0.45, 0.95))
        # face
        b = blink_at(self.blinks['meera'], t)
        jaw, rnd, wide = self.lips.at('meera', t)
        knit = track([(0, 0.9), (1.8, 0.8), (2.4, 0.2), (3.9, 0.35), (5.6, 0.3), (6.0, 0.0), (9.3, 0.0), (9.6, 0.25), (11.2, 0.15),
                      (16.5, 0.0), (23.0, 0.0), (23.5, 0.15), (24.2, 0.0)], t)
        brow_l = track([(0, 0.3), (2.2, 0.15), (2.4, 0.55), (3.3, 0.5), (3.6, 0.1), (9.4, 0.1), (9.7, 0.5), (10.8, 0.55), (11.5, 0.2),
                        (23.4, 0.2), (23.7, 0.6), (24.6, 0.7), (25.3, 1.0), (28.0, 1.0)], t)
        brow_r = track([(0, 0.3), (2.2, 0.15), (2.4, 0.4), (3.3, 0.35), (3.6, 0.05), (9.4, 0.05), (9.7, 0.15), (11.5, 0.05),
                        (23.4, 0.05), (25.3, 0.0), (28.0, 0.0)], t)
        smile = track([(0, 0.0), (2.4, 0.1), (5.8, 0.15), (9.3, 0.2), (10.4, 0.35), (12.4, 0.3), (19.0, 0.25), (21.1, 0.15),
                       (24.0, 0.2), (25.4, 0.5), (28.0, 0.55)], t) + wide
        out['face'] = dict(blink=b, jaw=jaw, rnd=rnd, smile=min(1, smile), brow_l=brow_l, brow_r=brow_r, knit=knit)
        return out

    # ---- Kabir (seated)
    def kabir(self, t):
        z = TZ
        out = {}
        shrug = pulse(t, 18.05, 18.55, 0.25, 0.35)
        out['spine'] = track([(0, (0, 0, 0)), (5.9, (0, 0, 0)), (6.3, (-4, 12, 0)), (7.6, (-4, 10, 0)), (8.2, (0, 0, 0)),
                              (9.2, (0, 0, 0)), (10.2, (6, 0, 0)), (12.4, (5, 0, 0)), (19.4, (4, 0, 0)), (20.3, (10, 6, 0)),
                              (21.2, (8, 4, 0)), (22.0, (6, 6, 0)), (24.0, (6, 4, 0)), (25.3, (10, 6, 0)), (26.2, (4, 0, 0)), (28, (4, 0, 0))], t)
        out['chest'] = (0.9 * math.sin(2 * math.pi * 0.3 * t + 1.0) - 4 * shrug, 0, 0)
        out['shrug'] = shrug
        out['neck'] = (3, 0, 0)
        out['head'] = track([
            (0.0, (0, -24, 0)), (5.8, (0, -26, 2)), (6.25, (-4, 34, 4)), (6.9, (-4, 36, 6)), (7.25, (-3, -8, 6)), (8.0, (-3, -20, 4)), (9.2, (-2, -26, 3)),
            (9.7, (8, -14, 0)), (10.5, (14, -12, -2)), (11.3, (10, -24, -3)), (12.4, (8, -24, 0)), (16.5, (4, -6, 0)),
            (18.0, (0, -22, 7)), (18.6, (0, -24, -6)), (19.3, (2, -22, 0)), (20.2, (12, 4, 0)), (21.1, (6, -18, 0)),
            (21.7, (6, -6, 4)), (22.4, (4, -10, 6)), (22.9, (0, -24, 6)), (24.1, (6, -28, 0)), (25.0, (12, -18, -2)),
            (25.5, (18, -12, -3)), (26.15, (10, -8, -2)), (26.6, (-2, 24, -4)), (27.1, (-4, 30, -5)), (28.0, (-4, 30, -5))], t)
        G = {'meera_face': Vector((-0.38, 0.98, 1.43)), 'rack': Vector((1.62, 1.86, 1.00)), 'bowls': Vector((0.00, 0.70, z + 0.03)),
             'calendar': Vector((-0.30, 0.56, z + 0.12)), 'cal16': Vector((-0.20, 0.58, z + 0.13)), 'saucer': Vector((0.33, 0.66, z + 0.02)),
             'palm': Vector((0.11, 0.83, z + 0.16)), 'cam8': Vector((0.05, -0.70, 1.37)), 'phone': Vector((-0.36, 0.48, z))}
        out['gaze'] = Vector(track([
            (0.0, tuple(G['meera_face'])), (5.8, tuple(G['meera_face'])), (6.0, tuple(G['rack'])), (6.85, tuple(G['rack'])),
            (7.0, tuple(G['meera_face'])), (9.3, tuple(G['meera_face'])), (9.45, tuple(G['bowls'])), (10.4, tuple(G['bowls'])),
            (10.6, tuple(G['meera_face'])), (12.4, tuple(G['meera_face'])), (16.5, tuple(G['calendar'])), (17.6, tuple(G['calendar'])),
            (17.75, tuple(G['meera_face'])), (19.3, tuple(G['meera_face'])), (19.45, tuple(G['saucer'])), (21.0, tuple(G['saucer'])),
            (21.15, tuple(G['meera_face'])), (21.7, tuple(G['cal16'])), (22.2, tuple(G['cal16'])), (22.35, tuple(G['meera_face'])),
            (24.95, tuple(G['meera_face'])), (25.1, tuple(G['palm'])), (25.95, tuple(G['palm'])), (26.1, tuple(G['cam8'])),
            (28.0, tuple(G['cam8']))], t))
        # hands
        # resting hands: wrist 5.8 cm over the top and the hand only slightly pitched, so the palm and fingers lie on
        # the table instead of sinking through it (old: 4 cm, fingers 27 deg down -> 2-4 cm inside the top)
        restL = Vector((0.55, 0.80, z + 0.058))
        restR = Vector((0.22, 0.84, z + 0.058))
        fL, fR = (-0.35, -0.9, -0.22), (0.2, -0.95, -0.22)
        # rolled 28 deg onto the little-finger side: the thumb hangs below the palm and sank 3 cm into the top
        dL = tuple(Quaternion(Vector(fL).normalized(), math.radians(-28)) @ Vector((0, 0, 1)))
        dR = tuple(Quaternion(Vector(fR).normalized(), math.radians(28)) @ Vector((0, 0, 1)))
        point_rack = local_to_world('kabir', (0.44, 0.10, 1.10))
        palm = Vector((0.11, 0.83, z + 0.115))
        point16 = Vector((-0.04, 0.70, z + 0.22))
        biscuit = Vector((0.33, 0.69, z + 0.06))
        L = track([
            (0.0, tuple(restL)), (5.9, tuple(restL)), (6.35, tuple(point_rack)), (7.6, tuple(point_rack + Vector((0.0, 0.01, -0.01)))),
            (8.3, tuple(restL)), (17.9, tuple(restL)), (18.3, tuple(local_to_world('kabir', (0.30, -0.22, 0.95)))),
            (18.75, tuple(local_to_world('kabir', (0.30, -0.22, 0.95)))), (19.3, tuple(restL)), (28.0, tuple(restL))], t)
        out['hand.L'] = (Vector(L), track([(0, fL), (5.9, fL), (6.35, (0.80, 0.55, 0.20)),
                                           (7.6, (0.80, 0.55, 0.20)), (8.3, fL), (17.9, fL),
                                           (18.3, (0.3, -0.8, 0.5)), (18.75, (0.3, -0.8, 0.5)), (19.3, fL)], t),
                         track([(0, dL), (5.9, dL), (6.35, (0.0, 0.0, 1.0)), (7.6, (0.0, 0.0, 1.0)), (8.3, dL),
                                (17.9, dL), (18.3, (0.2, 0.3, -0.9)), (18.75, (0.2, 0.3, -0.9)), (19.3, dL)], t))
        out['curl.L'] = curls([(0, 'rest'), (5.9, 'rest'), (6.3, 'point'), (7.6, 'point'), (8.3, 'rest'),
                               (17.9, 'rest'), (18.3, 'palm_up'), (18.75, 'palm_up'), (19.3, 'rest')], t)
        R = track([
            (0.0, tuple(restR)), (18.0, tuple(restR)), (18.3, tuple(local_to_world('kabir', (-0.30, -0.22, 0.95)))),
            (18.75, tuple(local_to_world('kabir', (-0.30, -0.22, 0.95)))), (19.4, tuple(restR)),
            (19.9, tuple(biscuit + Vector((-0.10, 0.04, 0.10)))), (21.0, tuple(biscuit + Vector((-0.12, 0.04, 0.09)))),
            (21.6, tuple(point16)), (22.5, tuple(point16 + Vector((0.0, 0.0, 0.01)))), (23.1, tuple(palm + Vector((0.0, 0.0, 0.03)))),
            (24.2, tuple(palm)), (25.25, tuple(palm)), (25.4, tuple(palm + Vector((0, 0, -0.025)))), (25.8, tuple(palm + Vector((0, 0, -0.005)))),
            (28.0, tuple(palm + Vector((0, 0, -0.005))))], t)
        out['hand.R'] = (Vector(R), track([(0, fR), (18.0, fR), (18.3, (-0.3, -0.8, 0.5)), (18.75, (-0.3, -0.8, 0.5)),
                                           (19.4, fR), (19.9, (-0.2, -0.75, -0.2)), (21.0, (-0.2, -0.75, -0.2)),
                                           (21.6, (-0.55, -0.55, -0.6)), (22.5, (-0.55, -0.55, -0.6)), (23.1, (-0.55, -0.75, 0.05)),
                                           (28.0, (-0.55, -0.75, 0.05))], t),
                         track([(0, dR), (18.0, dR), (18.3, (-0.2, 0.3, -0.9)), (18.75, (-0.2, 0.3, -0.9)), (19.4, dR),
                                (19.9, (0.0, 0.0, -1.0)), (21.0, (0.0, 0.0, -1.0)), (21.6, (0.2, -0.6, 0.75)), (22.5, (0.2, -0.6, 0.75)),
                                (23.1, (0.0, 0.0, -1.0)), (28.0, (0.0, 0.0, -1.0))], t))
        out['curl.R'] = curls([(0, 'rest'), (18.0, 'rest'), (18.3, 'palm_up'), (18.75, 'palm_up'), (19.4, 'rest'), (19.9, 'palm_up'),
                               (21.0, 'palm_up'), (21.5, 'point'), (22.5, 'point'), (23.0, 'palm_up'), (25.3, 'palm_up'), (25.5, 'hold'),
                               (28.0, 'hold')], t)
        out['pole.L'] = local_to_world('kabir', (0.55, 0.35, 0.75))
        out['pole.R'] = local_to_world('kabir', (-0.55, 0.35, 0.75))
        b = blink_at(self.blinks['kabir'], t)
        jaw, rnd, wide = self.lips.at('kabir', t)
        grin = track([(0, 0.35), (5.8, 0.45), (6.2, 0.85), (8.8, 0.9), (9.4, 0.85), (10.0, 0.45), (10.7, 0.12), (12.4, 0.1),
                      (17.9, 0.1), (18.3, 0.45), (19.0, 0.3), (21.2, 0.55), (22.9, 0.7), (24.2, 0.5), (25.0, 0.2), (25.4, 0.35),
                      (26.1, 0.62), (28.0, 0.66)], t)
        brow = track([(0, 0.2), (6.0, 0.55), (7.5, 0.45), (8.4, 0.7), (9.2, 0.55), (10.2, 0.1), (12.4, 0.05), (18.1, 0.7),
                      (18.8, 0.2), (21.3, 0.5), (23.0, 0.4), (25.0, 0.05), (26.3, 0.45), (28.0, 0.4)], t)
        knit = track([(0, 0.0), (10.0, 0.0), (10.5, 0.4), (12.4, 0.35), (16.5, 0.1), (24.9, 0.0), (25.2, 0.45), (26.0, 0.2), (28.0, 0.15)], t)
        out['face'] = dict(blink=b, jaw=jaw, rnd=rnd, smile=min(1, grin + wide), brow_l=brow, brow_r=brow, knit=knit, dimple=min(1, grin * 1.2))
        return out

    # ---- props
    def props(self, t):
        z = TZ
        out = {}
        # calendar tabs: 1 = shown (hangs on the front), 0 = flipped up over the top to the back
        def flip(t0, dur=0.26):
            return lambda tt: ease_out_back((tt - t0) / dur, 1.1) if tt >= t0 else 0.0
        s14 = track([(0, 0.0), (3.98, 0.0), (4.24, 1.0), (5.8, 1.0)], t, fn=lambda x: ease_out_back(x, 1.1)) if t < 5.8 else None
        if t < 5.8:
            v14 = track([(0, 0.0), (3.98, 0.0), (4.24, 1.0)], t, fn=lambda x: ease_out_back(x, 1.15))
            v16 = track([(0, 0.0), (4.95, 0.0), (5.21, 1.0)], t, fn=lambda x: ease_out_back(x, 1.15))
        else:
            k14 = [(5.8, 0.0), (6.93, 0.0), (7.19, 1.0), (10.0, 1.0), (10.26, 0.0), (14.87, 0.0), (15.13, 1.0),
                   (15.87, 1.0), (16.13, 0.0), (24.76, 0.0), (25.02, 1.0)]
            k16 = [(5.8, 0.0), (10.0, 0.0), (10.26, 1.0), (14.87, 1.0), (15.13, 0.0), (15.87, 0.0), (16.13, 1.0),
                   (24.76, 1.0), (25.02, 0.0)]
            v14 = track(k14, t, fn=lambda x: ease_out_back(x, 1.15))
            v16 = track(k16, t, fn=lambda x: ease_out_back(x, 1.15))
            # shot 6: the shown tab settles with a damped sway
            if 16.13 <= t < 21.1:
                v16 += 0.05 * math.exp(-(t - 16.13) * 2.2) * math.sin((t - 16.13) * 11)
        out['cal14'], out['cal16'] = v14, v16
        # bowls slide toward Kabir with Meera's push
        out['bowls'] = Vector(track([(0, SH.POS['bowls'] + (z,)), (9.45, SH.POS['bowls'] + (z,)),
                                     (10.35, (0.10, 0.66, z))], t, fn=lambda x: ease(x)))
        # chai cup lifted 19.7-20.8 and set down at 20.8 (cup SFX)
        cup0 = SH.POS['cup'] + (z,)
        lift = track([(0, 0.0), (19.75, 0.0), (20.0, 0.085), (20.45, 0.075), (20.8, 0.0)], t)
        out['cup'] = Vector((cup0[0] + 0.01 * (lift > 0), cup0[1], cup0[2] + lift))
        return out


# ------------------------------------------------------------------------------------------------ apply
def apply(H, A, t, cam):
    """Set every control for time t (used by bake)."""
    for kind in ('meera', 'kabir'):
        ch = H[kind]
        v = A.meera(t) if kind == 'meera' else A.kabir(t)
        pb = ch['arm'].pose.bones
        for bn in ('spine', 'chest', 'neck', 'head'):
            base = ch.get('base_rot', {}).get(bn, (0, 0, 0))
            r = v[bn]
            pb[bn].rotation_euler = tuple(math.radians(a) + b for a, b in zip(r, base))
        if kind == 'kabir':
            sh = v['shrug']
            for s_, sg in (('L', 1), ('R', -1)):
                pb[f'shoulder.{s_}'].rotation_euler = (0, 0, -sg * math.radians(9) * sh)
        for s_ in 'LR':
            loc, fdir, dors = v[f'hand.{s_}']
            tg = ch['ctl'][f'hand.{s_}']
            tg.location = loc
            tg.rotation_quaternion = SC.hand_frame(fdir, dors, s_)
            ch['ctl'][f'pole.{s_}'].location = v[f'pole.{s_}']
            c = v[f'curl.{s_}']
            for fi, fn in enumerate(SC.FINGERS):
                amt = c[fi]
                if fn == 'thumb':
                    pb[f'thumb_1.{s_}'].rotation_euler = (math.radians(20 * amt), 0, 0)
                    pb[f'thumb_2.{s_}'].rotation_euler = (math.radians(35 * amt), 0, 0)
                    pb[f'thumb_3.{s_}'].rotation_euler = (math.radians(40 * amt), 0, 0)
                else:
                    pb[f'{fn}_1.{s_}'].rotation_euler = (math.radians(72 * amt), 0, 0)
                    pb[f'{fn}_2.{s_}'].rotation_euler = (math.radians(92 * amt), 0, 0)
                    pb[f'{fn}_3.{s_}'].rotation_euler = (math.radians(62 * amt), 0, 0)
        ch['gaze'].location, pitch = clamp_gaze(ch, v['gaze'], with_pitch=True)
        fv = dict(v['face'])
        # upper lids follow the eyes down (no 'white eye' when looking at the table)
        fv['blink'] = min(1.0, fv['blink'] + 0.45 * max(0.0, min(1.0, (-pitch - 1.0) / 15.0)))
        F.set_face(ch, **fv)
    p = A.props(t)
    props = H['set']['props']
    tilt = H['set']['props']['cal_tilt']
    for key in ('14', '16'):
        h = props['cal_cards'][key]
        v = p['cal' + key]
        if v <= 1.0:
            h.rotation_euler.x = -tilt - (1 - v) * (2 * math.pi - 2 * tilt)
        else:
            h.rotation_euler.x = -tilt - (v - 1) * 0.6
    # phone is the master in shots 1-2: Meera's left hand grips it (the hand target is derived from it)
    ph = props['phone']
    ph.rotation_mode = 'QUATERNION'
    pm = phone_matrix(t)
    ph.location = pm.to_translation()
    ph.rotation_quaternion = pm.to_quaternion()
    tg = H['meera']['ctl']['hand.L']
    if t < PHONE_PUT:
        hm = pm @ GRIP_L
        tg.location = hm.to_translation()
        tg.rotation_quaternion = hm.to_quaternion()
    # bowls ride under Meera's right palm while she pushes them; the cup sits in her grip while lifted
    tgR = H['meera']['ctl']['hand.R']
    off_b = Vector((0.035, 0.0, -0.03))
    if t < 9.45:
        props['bowls'].location = A.meera(9.45)['hand.R'][0] + off_b
    elif t <= 10.35:
        props['bowls'].location = tgR.location + off_b
    else:
        props['bowls'].location = A.meera(10.35)['hand.R'][0] + off_b
    off_c = Vector((-0.055, 0.0, -0.05))
    if 19.75 <= t <= 20.8:
        props['cup'].location = tgR.location + off_c
    else:
        props['cup'].location = A.meera(19.75)['hand.R'][0] + off_c
    # sponge: on the table -> in Meera's right hand (23.6) -> dropped 25.0 -> rests in Kabir's palm
    sp = props['sponge']
    mR = H['meera']['arm'].matrix_world @ H['meera']['arm'].pose.bones['middle_2.R'].matrix
    kR = H['kabir']['arm'].matrix_world @ H['kabir']['arm'].pose.bones['middle_1.R'].matrix
    s0 = Vector(SH.POS['sponge'] + (TZ,))
    if t < 23.6:
        sp.location = s0
        sp.rotation_euler = (0, 0, math.radians(25))
    elif t < 25.05:
        sp.location = mR.to_translation() + Vector((0.0, 0.0, -0.035))
        sp.rotation_euler = (math.radians(10), 0, math.radians(25 + 20 * ease((t - 23.6) / 0.6)))
    else:
        top = mR.to_translation() + Vector((0.0, 0.0, -0.035))
        palm = kR.to_translation() + Vector((0.0, 0.0, 0.02))
        u = min(1.0, (t - 25.05) / 0.22)
        g = u * u
        p_ = top.lerp(palm, g)
        sp.location = p_
        sq = 1 - 0.18 * math.exp(-((t - 25.27) / 0.05) ** 2) if t > 25.2 else 1.0
        sp.scale = (1 + (1 - sq) * 0.5, 1 + (1 - sq) * 0.5, sq)
        sp.rotation_euler = (math.radians(10 * (1 - u)), math.radians(-8 * u), math.radians(45))
    sc = bpy.context.scene
    c = sc.camera
    c.location = cam['loc']
    c.rotation_mode = 'QUATERNION'
    c.rotation_quaternion = cam['rot']
    c.data.lens = cam['lens']
    c.data.dof.focus_distance = cam['focus']
    c.data.dof.aperture_fstop = cam['fstop']


PHONE_UP = Vector((-0.232, 0.700, 1.228))
# The phone is on the table from here on. Shot 3 is on Kabir: neither Meera's left hand nor the phone's table
# spot is in frame there (checked by projection), and the spot first shows in shot 6 (20.3 s).
PHONE_PUT = 7.0


def hang_l():
    """Meera's left wrist hanging relaxed at her side: (location, finger direction, back-of-hand direction)."""
    loc = local_to_world('meera', (0.225, 0.0, 0.845))
    fdir = dir_to_world('meera', (0.06, -0.10, -1.0)).normalized()
    dors = dir_to_world('meera', (1.0, 0.08, 0.0)).normalized()
    return loc, fdir, dors


def phone_matrix(t):
    """Phone pose: held up facing the camera (screen = local +Z toward -Y), lowered to her side in the left hand
    (3.6-4.5 s, on an outward arc so the hand stays clear of her body), on the table from PHONE_PUT."""
    up_rot = SC.hand_frame((0.03, 0.30, 1.0), (0.04, -1.0, 0.30), 'L')
    table_rot = Euler((0, 0, math.radians(-14)), 'XYZ').to_quaternion()
    table_loc = Vector(SH.POS['phone'] + (TZ,))
    bob = Vector((0.0, 0.0, 0.004 * math.sin(2 * math.pi * 0.7 * t)))
    up = Matrix.Translation(PHONE_UP + bob) @ up_rot.to_matrix().to_4x4()
    if t < 3.6:
        return up
    if t >= PHONE_PUT:
        return Matrix.Translation(table_loc) @ table_rot.to_matrix().to_4x4()
    loc, fdir, dors = hang_l()
    side = (Matrix.Translation(loc) @ SC.hand_frame(fdir, dors, 'L').to_matrix().to_4x4()) @ GRIP_L.inverted()
    u = ease((t - 3.6) / 0.9)
    arc = dir_to_world('meera', (0.06, -0.12, 0.0)) * math.sin(math.pi * u)
    sway = Vector((0.0, 0.0, 0.003 * math.sin(2 * math.pi * 0.5 * t))) * u
    p = up.to_translation().lerp(side.to_translation(), u) + arc + sway
    r = up.to_quaternion().slerp(side.to_quaternion(), u)
    return Matrix.Translation(p) @ r.to_matrix().to_4x4()


# left hand relative to the phone: palm on the back (-Z), fingers across the back toward +X, thumb on the left edge
GRIP_L = (Matrix.Translation((-0.050, -0.040, -0.028)) @
          SC.hand_frame((0.72, 0.62, -0.30), (0.0, 0.0, -1.0), 'L').to_matrix().to_4x4())


def clamp_gaze(ch, target, yaw_max=17.0, pitch_up=11.0, pitch_dn=16.0, with_pitch=False):
    """Limit the eye direction relative to the head (bone space: +Y up, +Z front, +X the character's left)."""
    arm = ch['arm']
    m = arm.matrix_world @ arm.pose.bones['head'].matrix
    rest = arm.data.bones['head'].matrix_local
    e = Vector((ch['eye_c']['L'] + ch['eye_c']['R']) / 2)
    eye_b = rest.inverted() @ e
    d = m.inverted() @ Vector(target) - eye_b
    L = d.length
    yaw = math.degrees(math.atan2(d.x, d.z))
    pitch = math.degrees(math.atan2(d.y, math.hypot(d.x, d.z)))
    yaw = max(-yaw_max, min(yaw_max, yaw))
    pitch = max(-pitch_dn, min(pitch_up, pitch))
    yr, pr = math.radians(yaw), math.radians(pitch)
    d2 = Vector((math.sin(yr) * math.cos(pr), math.sin(pr), math.cos(yr) * math.cos(pr))) * max(L, 0.3)
    if with_pitch:
        return m @ (eye_b + d2), pitch
    return m @ (eye_b + d2)


def points_fn(H):
    def p(name, t):
        if name == 'phone':
            return H['set']['props']['phone'].matrix_world.to_translation()
        if name == 'calendar':
            return Vector((SH.POS['calendar'][0], SH.POS['calendar'][1], TZ + 0.11))
        ch = H[name.split('_')[0]]
        e = (ch['eye_c']['L'] + ch['eye_c']['R']) / 2
        m = ch['arm'].matrix_world @ ch['arm'].pose.bones['head'].matrix
        hb = ch['arm'].data.bones['head'].matrix_local
        return m @ (hb.inverted() @ Vector(e))
    return p


def bake(H, A, frames=None, step=1):
    """Evaluate the acting for every frame and keyframe every control (constant at each shot's last frame)."""
    sc = bpy.context.scene
    frames = frames or range(1, CU.FRAMES + 1)
    pts = points_fn(H)
    keyed = []
    cuts = {int(round(s['t1'] * FPS)) for s in CU.SHOTS}   # frame index (1-based) of each shot's last frame
    for f in frames:
        t = (f - 1) / FPS
        sc.frame_set(f)
        # two passes: pose first (so focus points/hand-attached props read the posed rig), then props/camera
        apply(H, A, t, dict(loc=sc.camera.location.copy(), rot=sc.camera.rotation_quaternion.copy() if sc.camera.rotation_mode == 'QUATERNION' else sc.camera.rotation_euler.to_quaternion(), lens=sc.camera.data.lens, focus=10, fstop=4))
        bpy.context.view_layer.update()
        cam = cam_at(t, pts)
        apply(H, A, t, cam)
        bpy.context.view_layer.update()
        keyed = key_all(H, f)
    put = int(round(PHONE_PUT * FPS))     # last frame with the phone in Meera's hand (it is on the table one frame later)
    phone = H['set']['props']['phone']
    for idt in keyed:
        if idt.animation_data and idt.animation_data.action:
            hold = cuts | ({put} if idt == phone else set())
            for fc in _fcurves(idt):
                for kp in fc.keyframe_points:
                    kp.interpolation = 'CONSTANT' if int(kp.co.x) in hold else 'LINEAR'
    return keyed


def _fcurves(idt):
    act = idt.animation_data.action
    try:
        return list(act.fcurves)
    except AttributeError:
        out = []
        for layer in act.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    out += list(bag.fcurves)
        return out


_QPREV = {}


def _key_quat(o, f):
    """Keyframe rotation_quaternion on the same hemisphere as the previous frame. q and -q are the same rotation,
    but a sign flip between two keys makes the linear subframe blend pass near zero: the hand targets spun for half
    a frame (a 40 cm smear of Kabir's hand under motion blur at frames 182, 242, 690)."""
    q = o.rotation_quaternion.copy()
    p = _QPREV.get(o.name)
    if p is not None and p.dot(q) < 0:
        q = -q
        o.rotation_quaternion = q
    _QPREV[o.name] = q.copy()
    o.keyframe_insert('rotation_quaternion', frame=f)


def key_all(H, f):
    sc = bpy.context.scene
    ids = []
    for kind in ('meera', 'kabir'):
        ch = H[kind]
        arm = ch['arm']
        for pbn in arm.pose.bones:
            if pbn.name == 'root':
                continue
            pbn.keyframe_insert('rotation_euler', frame=f)
        ids.append(arm)
        for nm in ('hand.L', 'hand.R', 'pole.L', 'pole.R'):
            o = ch['ctl'][nm]
            o.keyframe_insert('location', frame=f)
            if nm.startswith('hand'):
                _key_quat(o, f)
            ids.append(o)
        ch['gaze'].keyframe_insert('location', frame=f)
        ids.append(ch['gaze'])
        kb = ch['body'].data.shape_keys
        for k in kb.key_blocks[1:]:
            k.keyframe_insert('value', frame=f)
        ids.append(kb)
        for pn in ('lidpivot.L', 'lidpivot.R', 'browpivot.L', 'browpivot.R'):
            o = ch['pivots'][pn]
            o.keyframe_insert('rotation_euler', frame=f)
            o.keyframe_insert('location', frame=f)
            ids.append(o)
        ch['jaw'].keyframe_insert('rotation_euler', frame=f)
        ids.append(ch['jaw'])
    pr = H['set']['props']
    for key in ('14', '16'):
        pr['cal_cards'][key].keyframe_insert('rotation_euler', frame=f)
        ids.append(pr['cal_cards'][key])
    for nm in ('bowls', 'cup', 'phone', 'sponge'):
        o = pr[nm]
        o.keyframe_insert('location', frame=f)
        if o.rotation_mode == 'QUATERNION':
            _key_quat(o, f)
        else:
            o.keyframe_insert('rotation_euler', frame=f)
        o.keyframe_insert('scale', frame=f)
        ids.append(o)
    c = sc.camera
    c.keyframe_insert('location', frame=f)
    _key_quat(c, f)
    c.data.keyframe_insert('lens', frame=f)
    c.data.dof.keyframe_insert('focus_distance', frame=f)
    c.data.dof.keyframe_insert('aperture_fstop', frame=f)
    ids += [c, c.data]
    return ids
