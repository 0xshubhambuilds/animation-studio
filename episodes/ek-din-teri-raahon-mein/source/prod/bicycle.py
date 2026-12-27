"""Classic roadster bicycle, 1 cm voxels. Bike frame: x right, y up, z forward; ground at y=0.

Parts (rigid, each with a pivot): frame, steer (fork+bar+basket, pivots on head-tube axis), wheelF, wheelR
(spin about their axles), crank (spins about BB), pedalL/pedalR (stay level).
"""
import numpy as np

from sculpt import Part, sd_box, sd_capsule, sd_cyl_axis, sd_ellipsoid, sd_sphere, vhash

VS = 0.01
R_WHEEL = 0.355
AXLE_Y = 0.355
REAR_Z = -0.56
FRONT_Z = 0.56
BB = np.array([0.0, 0.30, -0.06])
SEAT_TOP = np.array([0.0, 0.86, -0.25])
HEAD_TOP = np.array([0.0, 0.89, 0.40])
HEAD_BOT = np.array([0.0, 0.71, 0.445])
SADDLE = np.array([0.0, 0.985, -0.30])
GRIP_L = np.array([0.255, 1.02, 0.25])
GRIP_R = np.array([-0.255, 1.02, 0.25])
CARRIER_Y = 0.80
CRANK_LEN = 0.165
PEDAL_X = 0.115


def palette(M):
    P = {}
    P['paint'] = M.add('bike_paint', '#151518', kind=3, spec=0.06, rough=0.06, jitter=0.02, bevel=0.12)
    P['pin'] = M.add('bike_pin', '#d7a640', kind=2, rough=0.25, jitter=0.02)
    P['chrome'] = M.add('chrome', '#d9d6d2', kind=2, rough=0.10, jitter=0.02)
    P['tire'] = M.add('tire', '#1c1a1a', jitter=0.04, bevel=0.10)
    P['saddle'] = M.add('saddle', '#5c341d', kind=3, spec=0.02, rough=0.3, jitter=0.05)
    P['grip'] = M.add('grip', '#2b1d16', jitter=0.04)
    P['wicker'] = M.add('wicker', '#b88a52', jitter=0.12)
    P['wicker2'] = M.add('wicker2', '#94683a', jitter=0.10)
    P['marigold'] = M.add('marigold', '#ff9a1f', jitter=0.10)
    P['marigold2'] = M.add('marigold2', '#f2b630', jitter=0.10)
    P['leaf'] = M.add('bike_leaf', '#3f6b2a', jitter=0.10)
    P['cushion'] = M.add('cushion', '#a32638', jitter=0.05)
    P['cushion2'] = M.add('cushion2', '#e0b04a', jitter=0.05)
    P['rubber'] = M.add('rubber', '#262323', jitter=0.03)
    return P


def line_vox(part, a, b, r, mat):
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    part.put(sd_capsule(part.P(), a, b, r) <= 0, mat)


def tube(part, a, b, r, P, pin=False):
    d = sd_capsule(part.P(), a, b, r)
    part.put(d <= 0, P['paint'])


def build(M):
    P = palette(M)
    parts = {}

    # ---------------------------------------------------------------- frame
    fr = Part((-0.16, 0.17, -0.98), (0.16, 1.02, 0.50), VS, 'frame')
    X, Y, Z = fr.P()
    ra = np.array([0.0, AXLE_Y, REAR_Z])
    tube(fr, BB, SEAT_TOP, 0.016, P)
    tube(fr, SEAT_TOP + [0, -0.02, 0.01], HEAD_TOP + [0, -0.03, 0], 0.015, P)
    tube(fr, HEAD_BOT, BB, 0.017, P)
    tube(fr, HEAD_BOT, HEAD_TOP, 0.019, P)
    for s in (1, -1):
        tube(fr, BB + [s * 0.035, 0, 0], ra + [s * 0.05, 0, 0], 0.010, P)
        tube(fr, SEAT_TOP + [s * 0.02, -0.03, 0.0], ra + [s * 0.05, 0, 0], 0.009, P)
    # gold pinstripes: thin bands around tubes near the lugs
    for c in (SEAT_TOP + [0, -0.05, 0.02], HEAD_TOP + [0, -0.04, 0.0], HEAD_BOT + [0, 0.03, -0.01]):
        fr.put((sd_sphere(fr.P(), c, 0.026) <= 0) & (fr.mats == P['paint']), P['pin'])
    fr.put((sd_sphere(fr.P(), BB, 0.03) <= 0), P['paint'])
    # seat post + saddle (sprung leather)
    line_vox(fr, SEAT_TOP, SADDLE + [0, -0.06, 0.02], 0.011, P['chrome'])
    sd_s = sd_ellipsoid(fr.P(), SADDLE + [0, 0, 0.0], (0.095, 0.03, 0.13))
    nose = sd_ellipsoid(fr.P(), SADDLE + [0, 0.0, 0.13], (0.04, 0.022, 0.08))
    fr.put((np.minimum(sd_s, nose) <= 0) & (Z < SADDLE[2] + 0.19), P['saddle'])
    for s in (1, -1):
        for k in range(4):
            yy = SADDLE[1] - 0.035 - k * 0.012
            fr.put(sd_sphere(fr.P(), (s * 0.06, yy, SADDLE[2] - 0.07), 0.011) <= 0, P['chrome'])
    # rear carrier (rack) -- she sits here (with a small embroidered cushion)
    cy = CARRIER_Y
    for s in (1, -1):
        line_vox(fr, (s * 0.075, cy, -0.30), (s * 0.075, cy, -0.84), 0.008, P['chrome'])
        line_vox(fr, (s * 0.075, cy, -0.80), ra + [s * 0.06, 0.0, 0.0], 0.007, P['chrome'])
        line_vox(fr, (s * 0.075, cy, -0.40), ra + [s * 0.06, 0.02, 0.06], 0.007, P['chrome'])
    for zz in np.arange(-0.34, -0.84, -0.07):
        line_vox(fr, (-0.075, cy, zz), (0.075, cy, zz), 0.007, P['chrome'])
    line_vox(fr, (0, cy, -0.30), SEAT_TOP + [0, -0.04, 0], 0.007, P['chrome'])
    cush = sd_box(fr.P(), (0, cy + 0.03, -0.56), (0.105, 0.024, 0.21), 0.02) <= 0
    fr.put(cush, P['cushion'])
    fr.put(cush & ((np.abs(X) > 0.085) | (np.abs(Z + 0.56) > 0.19)), P['cushion2'])
    # rear mudguard (arc over wheel)
    rr = np.sqrt((Y - AXLE_Y) ** 2 + (Z - REAR_Z) ** 2)
    ang = np.arctan2(Y - AXLE_Y, Z - REAR_Z)
    mg = (rr > R_WHEEL + 0.035) & (rr < R_WHEEL + 0.05) & (np.abs(X) < 0.035) & (ang > 0.25) & (ang < 2.75)
    fr.put(mg, P['paint'])
    fr.put(mg & (np.abs(X) < 0.006), P['pin'])
    # rear reflector
    fr.put(sd_box(fr.P(), (0, AXLE_Y + 0.33, REAR_Z - 0.17), (0.02, 0.025, 0.008)) <= 0,
           M.add('reflector', '#c2141c', kind=3, spec=0.1, rough=0.05))
    # chain guard (right side = -x): plate covering chainring + chain run
    gz = np.clip((Z - BB[2]) / (REAR_Z - BB[2]), 0, 1)
    gy_c = BB[1] + (AXLE_Y - BB[1]) * gz
    half_h = 0.10 * (1 - gz) + 0.04 * gz
    guard = (X < -0.045) & (X > -0.07) & (Z < BB[2] + 0.11) & (Z > REAR_Z + 0.02) & (np.abs(Y - gy_c) < half_h)
    guard &= ~((Z > BB[2] - 0.03) & ((Y - BB[1]) ** 2 + (Z - BB[2]) ** 2 < 0.035 ** 2))
    fr.put(guard, P['paint'])
    fr.put(guard & (np.abs(Y - gy_c) > half_h - 0.012), P['pin'])
    # kickstand (folded) near the rear
    line_vox(fr, (0.06, AXLE_Y - 0.02, REAR_Z + 0.14), (0.08, 0.23, REAR_Z + 0.42), 0.007, P['chrome'])
    parts['frame'] = (fr, np.zeros(3))

    # ---------------------------------------------------------------- steering assembly
    st = Part((-0.33, 0.17, 0.12), (0.33, 1.20, 0.95), VS, 'steer')
    X, Y, Z = st.P()
    fa = np.array([0.0, AXLE_Y, FRONT_Z])
    for s in (1, -1):
        tube(st, HEAD_BOT + [s * 0.03, -0.01, 0.0], fa + [s * 0.045, 0, 0], 0.010, P)
    line_vox(st, HEAD_TOP, HEAD_TOP + [0, 0.07, -0.01], 0.012, P['chrome'])
    stem_top = HEAD_TOP + [0, 0.07, -0.01]
    # swept-back handlebar
    for s, g in ((1, GRIP_L), (-1, GRIP_R)):
        mid = np.array([s * 0.13, stem_top[1] + 0.03, stem_top[2] + 0.02])
        line_vox(st, stem_top, mid, 0.010, P['chrome'])
        line_vox(st, mid, g + [0, 0, 0.06], 0.010, P['chrome'])
        line_vox(st, g + [0, 0, 0.06], g - [0, 0, 0.04], 0.015, P['grip'])
    # bell on the left bar
    bc = np.array([0.15, stem_top[1] + 0.055, stem_top[2] + 0.03])
    st.put(sd_ellipsoid(st.P(), bc, (0.026, 0.017, 0.026)) <= 0, P['chrome'])
    st.put(sd_sphere(st.P(), bc + [0, 0.02, 0], 0.007) <= 0, P['pin'])
    # front mudguard
    rr = np.sqrt((Y - AXLE_Y) ** 2 + (Z - FRONT_Z) ** 2)
    ang = np.arctan2(Y - AXLE_Y, Z - FRONT_Z)
    mg = (rr > R_WHEEL + 0.035) & (rr < R_WHEEL + 0.05) & (np.abs(X) < 0.035) & (ang > 0.6) & (ang < 2.7)
    st.put(mg, P['paint'])
    st.put(mg & (np.abs(X) < 0.006), P['pin'])
    # headlamp
    st.put(sd_sphere(st.P(), HEAD_BOT + [0, 0.07, 0.065], 0.032) <= 0, P['chrome'])
    st.put((sd_sphere(st.P(), HEAD_BOT + [0, 0.07, 0.07], 0.03) <= 0) & (Z > HEAD_BOT[2] + 0.085),
           M.add('lamp_glass', '#fff1c9', kind=3, spec=0.2, rough=0.02))
    # wicker basket with marigolds, in front of the bar
    bcen = np.array([0.0, 0.96, 0.60])
    inner = sd_box(st.P(), bcen, (0.15, 0.10, 0.11), 0.03)
    shell = (inner <= 0) & (inner > -0.016)
    shell &= Y < bcen[1] + 0.09
    weave = ((np.round((Y - bcen[1]) / VS).astype(int) + np.round((X + Z) / VS).astype(int)) % 3 == 0)
    st.put(shell, P['wicker'])
    st.put(shell & weave, P['wicker2'])
    st.put((inner <= 0) & (Y < bcen[1] - 0.085), P['wicker2'])
    rng = np.random.default_rng(11)
    for k in range(12):
        c = bcen + [rng.uniform(-0.11, 0.11), 0.08 + rng.uniform(0.0, 0.05), rng.uniform(-0.07, 0.07)]
        st.put(sd_sphere(st.P(), c, rng.uniform(0.028, 0.04)) <= 0,
               np.where(vhash(X, Y, Z, k) < 0.5, P['marigold'], P['marigold2']).astype(np.uint16))
    for k in range(5):
        c = bcen + [rng.uniform(-0.12, 0.12), 0.075, rng.uniform(-0.08, 0.08)]
        st.put((sd_sphere(st.P(), c, 0.03) <= 0) & (st.mats == 0) & (Y > bcen[1] + 0.06), P['leaf'])
    line_vox(st, bcen + [0.1, -0.1, -0.1], HEAD_TOP + [0.03, -0.02, 0.03], 0.006, P['chrome'])
    line_vox(st, bcen + [-0.1, -0.1, -0.1], HEAD_TOP + [-0.03, -0.02, 0.03], 0.006, P['chrome'])
    parts['steer'] = (st, HEAD_BOT.copy())

    # ---------------------------------------------------------------- wheels
    def wheel(name, zc):
        wp = Part((-0.05, AXLE_Y - 0.37, zc - 0.37), (0.05, AXLE_Y + 0.37, zc + 0.37), VS, name)
        X, Y, Z = wp.P()
        r = np.sqrt((Y - AXLE_Y) ** 2 + (Z - zc) ** 2)
        a = np.arctan2(Y - AXLE_Y, Z - zc)
        tire = (r > R_WHEEL - 0.03) & (r <= R_WHEEL) & (np.abs(X) < 0.022)
        tire &= ~((r > R_WHEEL - 0.006) & (np.abs(X) > 0.015))
        wp.put(tire, P['tire'])
        # tread: alternating darker blocks
        wp.put(tire & (r > R_WHEEL - 0.011) & (((a * 60 / np.pi).astype(int) % 2) == 0), P['rubber'])
        rim = (r > R_WHEEL - 0.045) & (r <= R_WHEEL - 0.03) & (np.abs(X) < 0.014)
        wp.put(rim, P['chrome'])
        hub = (r < 0.03) & (np.abs(X) < 0.045)
        wp.put(hub, P['chrome'])
        # spokes: 18, alternating flange sides, slight tangential offset (laced look)
        for k in range(18):
            th = k * 2 * np.pi / 18
            s = 1 if k % 2 == 0 else -1
            a0 = np.array([s * 0.035, AXLE_Y + 0.025 * np.sin(th + 0.3), zc + 0.025 * np.cos(th + 0.3)])
            a1 = np.array([s * 0.004, AXLE_Y + (R_WHEEL - 0.04) * np.sin(th), zc + (R_WHEEL - 0.04) * np.cos(th)])
            for u in np.linspace(0, 1, 120):
                p = a0 + (a1 - a0) * u
                i, j, kk = np.floor((p - wp.lo) / VS).astype(int)
                if 0 <= i < wp.n[0] and 0 <= j < wp.n[1] and 0 <= kk < wp.n[2] and wp.mats[i, j, kk] == 0:
                    wp.mats[i, j, kk] = P['chrome']
        return wp
    parts['wheelF'] = (wheel('wheelF', FRONT_Z), np.array([0.0, AXLE_Y, FRONT_Z]))
    parts['wheelR'] = (wheel('wheelR', REAR_Z), np.array([0.0, AXLE_Y, REAR_Z]))

    # ---------------------------------------------------------------- crank (chainring on right = -x)
    cr = Part((-0.14, BB[1] - 0.20, BB[2] - 0.20), (0.14, BB[1] + 0.20, BB[2] + 0.20), VS, 'crank')
    X, Y, Z = cr.P()
    r = np.sqrt((Y - BB[1]) ** 2 + (Z - BB[2]) ** 2)
    a = np.arctan2(Y - BB[1], Z - BB[2])
    ring = (r < 0.095) & (np.abs(X + 0.055) < 0.006)
    holes = (r > 0.03) & (r < 0.07) & ((np.round(a / (2 * np.pi / 5) * 5).astype(int) % 5) == 0)
    cr.put(ring & ~holes, P['chrome'])
    cr.put(ring & (r > 0.085), P['pin'])
    cr.put((r < 0.022) & (np.abs(X) < 0.06), P['chrome'])
    # arms: left arm points +z... arms at angle 0 (forward) for left, pi for right
    for s, ang0 in ((1, 0.0), (-1, np.pi)):
        tip = BB + np.array([s * PEDAL_X * 0.86, CRANK_LEN * np.sin(ang0), CRANK_LEN * np.cos(ang0)])
        line_vox(cr, BB + [s * 0.065, 0, 0], tip, 0.011, P['chrome'])
    parts['crank'] = (cr, BB.copy())

    # ---------------------------------------------------------------- pedals (centred on their spindle)
    for nm, s in (('pedalL', 1), ('pedalR', -1)):
        pp = Part((-0.07, -0.03, -0.05), (0.07, 0.03, 0.05), VS, nm)
        X, Y, Z = pp.P()
        body = sd_box(pp.P(), (s * 0.035, 0, 0), (0.042, 0.011, 0.034), 0.004) <= 0
        pp.put(body, P['rubber'])
        pp.put(body & (np.abs(Z) > 0.026), P['chrome'])
        pp.put(sd_box(pp.P(), (s * 0.002, 0, 0), (0.012, 0.006, 0.006)) <= 0, P['chrome'])
        parts[nm] = (pp, np.zeros(3))
    return parts, P
