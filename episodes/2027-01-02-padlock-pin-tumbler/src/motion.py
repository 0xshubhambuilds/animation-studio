"""The clock: every moving part as a pure function of time t (seconds). Units mm / degrees.

Used by the Blender bake (picture), the SFX builder (sound) and the compositor (labels), so picture and
sound come from the same numbers.
"""
import numpy as np
import lockgeo as G

FPS = 30
FRAMES = 840
DUR = FRAMES / FPS


# ------------------------------------------------------------------ interpolation helpers
def smooth(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def smoother(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * x * (x * (x * 6 - 15) + 10)


def pchip(ts, vs, t):
    """Monotone cubic (Fritsch-Carlson) through (ts, vs); flat outside."""
    ts = np.asarray(ts, float)
    vs = np.asarray(vs, float)
    t = np.asarray(t, float)
    h = np.diff(ts)
    d = np.diff(vs) / h
    m = np.zeros_like(vs)
    for k in range(1, len(vs) - 1):
        if d[k - 1] * d[k] > 0:
            w1 = 2 * h[k] + h[k - 1]
            w2 = h[k] + 2 * h[k - 1]
            m[k] = (w1 + w2) / (w1 / d[k - 1] + w2 / d[k])
    m[0] = 0.0
    m[-1] = 0.0
    tc = np.clip(t, ts[0], ts[-1])
    k = np.clip(np.searchsorted(ts, tc, side='right') - 1, 0, len(ts) - 2)
    x = (tc - ts[k]) / h[k]
    h00 = 2 * x ** 3 - 3 * x ** 2 + 1
    h10 = x ** 3 - 2 * x ** 2 + x
    h01 = -2 * x ** 3 + 3 * x ** 2
    h11 = x ** 3 - x ** 2
    return h00 * vs[k] + h10 * h[k] * m[k] + h01 * vs[k + 1] + h11 * h[k] * m[k + 1]


def catmull(ts, vs, t):
    """C1 Catmull-Rom (non-uniform, centripetal-free simple version) with zero end tangents.
    vs may be (n, k) arrays."""
    ts = np.asarray(ts, float)
    vs = np.asarray(vs, float)
    if vs.ndim == 1:
        vs = vs[:, None]
    n = len(ts)
    m = np.zeros_like(vs)
    for k in range(1, n - 1):
        m[k] = (vs[k + 1] - vs[k - 1]) / (ts[k + 1] - ts[k - 1])
    t = np.atleast_1d(np.asarray(t, float))
    tc = np.clip(t, ts[0], ts[-1])
    k = np.clip(np.searchsorted(ts, tc, side='right') - 1, 0, n - 2)
    hk = ts[k + 1] - ts[k]
    x = ((tc - ts[k]) / hk)[:, None]
    h00 = 2 * x ** 3 - 3 * x ** 2 + 1
    h10 = x ** 3 - 2 * x ** 2 + x
    h01 = -2 * x ** 3 + 3 * x ** 2
    h11 = x ** 3 - x ** 2
    out = h00 * vs[k] + h10 * hk[:, None] * m[k] + h01 * vs[k + 1] + h11 * hk[:, None] * m[k + 1]
    return out


def seg(t, a, b):
    return smoother((t - a) / (b - a))


# ------------------------------------------------------------------ key tips (Z of key tip, lock frame)
# Red (wrong) key: already 6 mm in at frame 1, slides in, seats at 6.40 s; two blocked turns; out by 11.0 s.
RED_T = [0.0, 0.6, 1.2, 1.8, 2.4, 2.9, 3.6, 4.4, 5.2, 5.8, 6.22, 6.40]
RED_Z = [6.0, 7.6, 9.6, 11.5, 13.2, 14.5, 16.3, 18.5, 20.8, 23.2, 25.3, 26.0]
RED_OUT_T = [10.00, 10.35, 10.75, 11.00, 11.25, 11.45]
RED_OUT_Z = [26.0, 21.5, 8.0, -1.5, -22.0, -60.0]
T_RED_SEAT = 6.40

# Brass (correct) key: arrives from below, tip at the keyway face at 11.80, seats at 15.70.
BR_IN_T = [11.02, 11.28, 11.50, 12.2, 12.9, 13.55, 14.2, 14.8, 15.3, 15.58, 15.70]
BR_IN_Z = [-60.0, -20.0, -0.6, 3.6, 7.8, 11.9, 15.9, 19.9, 23.3, 25.4, 26.0]
T_BR_SEAT = 15.70
BR_OUT_T = [22.62, 22.98, 23.50, 23.95, 24.28, 24.60]
BR_OUT_Z = [26.0, 21.0, 8.5, -1.5, -24.0, -70.0]


JIGGLES = [(7.25, 0.30, 0.34), (8.05, 0.30, 0.28)]   # (start, duration, pull-back mm): re-seat clicks at the end


def red_tip(t):
    t = np.asarray(t, float)
    z_in = pchip(RED_T, RED_Z, t)
    for t0, du, amp in JIGGLES:
        x = np.clip((t - t0) / du, 0, 1)
        z_in = z_in - amp * np.sin(np.pi * x) ** 2 * ((t >= t0) & (t <= t0 + du))
    z_out = pchip(RED_OUT_T, RED_OUT_Z, t)
    return np.where(t < RED_OUT_T[0], z_in, z_out)


def brass_tip(t):
    t = np.asarray(t, float)
    z_in = pchip(BR_IN_T, BR_IN_Z, t)
    z_out = pchip(BR_OUT_T, BR_OUT_Z, t)
    return np.where(t < BR_OUT_T[0], z_in, z_out)


# ------------------------------------------------------------------ plug rotation (deg, negative = key pins toward camera)
# blocked attempts with the red key: knocks at 9.10 and 9.55
KNOCKS = [9.10, 9.55]
ROT_T = [16.20, 16.60, 17.40, 18.30, 19.20, 19.70, 20.10, 20.35, 20.55, 20.70, 21.30, 21.75, 22.20, 22.50]
ROT_V = [0.0, -3.0, -15.0, -32.0, -50.0, -62.0, -74.0, -81.0, -88.0, -90.0, -90.0, -62.0, -20.0, 0.0]


def red_twist(t):
    """Small blocked twist of the red key + plug (deg)."""
    t = np.asarray(t, float)
    a = np.zeros_like(t)
    # attempt 1: 8.90 -> knock 9.10 (-2.6), relax to -0.8 by 9.36
    a = np.where((t >= 8.90) & (t < 9.10), -2.6 * np.clip((t - 8.90) / 0.20, 0, 1) ** 1.8, a)
    a = np.where((t >= 9.10) & (t < 9.36), -2.6 + 1.8 * smooth((t - 9.10) / 0.26), a)
    # attempt 2: 9.36 -> knock 9.55 (-3.0), release to 0 by 9.92
    a = np.where((t >= 9.36) & (t < 9.55), -0.8 - 2.2 * np.clip((t - 9.36) / 0.19, 0, 1) ** 1.7, a)
    a = np.where((t >= 9.55) & (t < 9.92), -3.0 + 3.0 * smooth((t - 9.55) / 0.37), a)
    return a


WIG_T = [6.55, 6.78, 7.02, 7.22, 7.62, 7.84, 8.02, 8.42, 8.62, 8.85]
WIG_V = [0.0, 0.55, -0.45, 0.0, 0.50, -0.55, 0.0, 0.45, -0.40, 0.0]


def key_wiggle(t):
    """Extra key rotation inside the keyway clearance (deg); the plug does not move."""
    t = np.asarray(t, float)
    return np.where((t > WIG_T[0]) & (t < WIG_T[-1]), pchip(WIG_T, WIG_V, t), 0.0)


def plug_rot(t):
    t = np.asarray(t, float)
    r = pchip(ROT_T, ROT_V, t)
    return np.where(t < 12.0, red_twist(t), r)


# ------------------------------------------------------------------ pins
def active_key(t):
    """'red' while the red key could touch pins, else 'brass'."""
    return np.where(np.asarray(t) < 11.02, 0, 1)


def key_pin_bottoms(t):
    """(n, 5) key-pin bottom heights u (in the plug frame)."""
    t = np.atleast_1d(np.asarray(t, float))
    out = np.zeros((len(t), 5))
    red = red_tip(t)
    br = brass_tip(t)
    for i in range(5):
        s_red = G.PIN_Z[i] - (red - G.TIP_S)
        s_br = G.PIN_Z[i] - (br - G.TIP_S)
        u_red = G.pin_bottom(s_red, G.WRONG_CUTS)
        u_br = G.pin_bottom(s_br, G.CORRECT_CUTS)
        out[:, i] = np.where(t < 11.02, u_red, u_br)
    return out


def plug_aligned_with_housing(t):
    """1 when plug chambers line up with the housing chambers (|rot| small)."""
    r = np.abs(plug_rot(t))
    # chamber half-angle at the shear line ~ asin(1.5/6.35) = 13.7 deg
    return r < 13.6


def driver_bottoms(t):
    """(n, 5) driver-pin bottom heights (housing frame).

    Drivers sit on their key pins; once the plug has turned past the chamber edge they ride on the plug
    surface at the shear line (the brass key has every split at R_PLUG then, so there is no jump)."""
    t = np.atleast_1d(np.asarray(t, float))
    kb = key_pin_bottoms(t)
    split = kb + G.KEY_PIN_L[None, :]
    rot = np.abs(plug_rot(t))[:, None]
    return np.where(rot >= 13.6, G.R_PLUG, split)


def spring_lengths(t):
    return G.CAP_X - (driver_bottoms(t) + G.DRIVER_L)


# ------------------------------------------------------------------ cam / bolt / shackle
T_POP = None  # filled below (time plug passes the release angle)


def _release_time():
    """Time the bolt nose clears the toe surface (notch depth + 0.1 mm clearance)."""
    ts = np.linspace(19.0, 21.0, 20001)
    nose = cam_push_nose(ts)
    i = np.argmax(nose <= G.TOE_SURFACE_X - 0.1)
    return float(ts[i])


T_PRESS0 = 27.25
T_CLICK = 27.80
POP_DUR = 0.085


def cam_push_nose(t):
    """Bolt nose X dictated by the cam lobe alone (lobe only pushes the bolt back)."""
    th = np.radians(plug_rot(t))
    pin_left = G.LOBE_RADIUS * np.cos(th) - G.LOBE_R
    tab = np.minimum(G.TAB_RIGHT_REST, pin_left)
    return G.BOLT_NOSE_LOCKED - (G.TAB_RIGHT_REST - tab)


T_POP = _release_time()


def shackle_h(t):
    """Shackle lift above locked (mm)."""
    t = np.asarray(t, float)
    h = np.zeros_like(t)
    # pop: fast rise, hits the heel stop, small rebound and settle
    x = (t - T_POP) / POP_DUR
    rise = G.POP_H * (1 - (1 - np.clip(x, 0, 1)) ** 2.2)
    reb = 0.55 * np.exp(-(t - T_POP - POP_DUR) / 0.05) * np.abs(np.sin((t - T_POP - POP_DUR) * np.pi / 0.11))
    after = G.POP_H - np.where(t > T_POP + POP_DUR, reb, 0.0)
    h = np.where(t >= T_POP, np.where(x < 1, rise, after), h)
    # press: thumb pushes it down, click at T_CLICK
    p = np.clip((t - T_PRESS0) / (T_CLICK - T_PRESS0), 0, 1)
    press = G.POP_H * (1 - (0.55 * smooth(p) + 0.45 * p ** 1.3))
    h = np.where(t >= T_PRESS0, np.where(t < T_CLICK, press, 0.0), h)
    # tiny settle after the click
    h = np.where(t >= T_CLICK, -0.12 * np.exp(-(t - T_CLICK) / 0.04), h)
    return h


WOBBLE_T = [24.96, 25.22, 25.60, 26.00, 26.40, 26.80, 27.18]
WOBBLE_V = [0.0, 1.7, -1.4, 1.1, -0.8, 0.5, 0.0]


def shackle_yaw(t):
    """Small free swing of the open shackle about the heel leg (deg), only while the toe is out of the body."""
    t = np.asarray(t, float)
    return np.where((t > WOBBLE_T[0]) & (t < WOBBLE_T[-1]), pchip(WOBBLE_T, WOBBLE_V, t), 0.0)


def bolt_nose(t):
    t = np.asarray(t, float)
    n = cam_push_nose(t)
    # during the press the toe's rounded end cams the bolt back, then it snaps into the notch at T_CLICK
    h = shackle_h(t)
    toe_end = G.TOE_BOTTOM_LOCKED + h
    # nose bevel spans z 31.4..33.0; toe end pushing down through it retracts nose to 10.35
    k = np.clip((33.0 - toe_end) / (33.0 - 31.6), 0, 1)
    pressed = G.BOLT_NOSE_LOCKED - (G.BOLT_NOSE_LOCKED - 10.35) * smooth(k)
    in_press = (t >= T_PRESS0) & (t < T_CLICK)
    n = np.where(in_press, np.minimum(n, pressed), n)
    return n


# ------------------------------------------------------------------ ghost reveal / explode / highlights
def reveal(t):
    """0 = solid brass, 1 = fully transparent housing. Sweep 2.40-2.90, reconstruct 24.25-25.35."""
    t = np.asarray(t, float)
    a = seg(t, 2.40, 2.90)
    b = 1 - seg(t, 24.25, 25.35)
    return np.minimum(a, b)


def explode(t):
    """Cover plates separation (mm)."""
    t = np.asarray(t, float)
    a = seg(t, 2.50, 3.05)
    b = 1 - seg(t, 24.15, 24.95)
    return 4.5 * np.minimum(a, b)


def block_glow(t):
    """Red glow on the blocking driver pin."""
    t = np.asarray(t, float)
    g = 0.55 * seg(t, 6.55, 7.0) * (1 - seg(t, 10.15, 10.6))
    for k in KNOCKS:
        g = g + 0.9 * np.exp(-np.maximum(0, t - k) / 0.18) * (t >= k)
    return np.clip(g, 0, 1.6)


def align_glow(t):
    t = np.asarray(t, float)
    g = np.exp(-np.maximum(0, t - T_BR_SEAT) / 0.55) * (t >= T_BR_SEAT)
    return g * (1 - seg(t, 16.6, 17.2)) + 0.0


def shear_line_alpha(t):
    """Shear-line overlay visibility."""
    t = np.asarray(t, float)
    a = seg(t, 6.45, 6.85) * (1 - seg(t, 11.0, 11.4))
    b = seg(t, 14.9, 15.3) * (1 - seg(t, 19.6, 20.1))
    return np.maximum(a, b)


# ------------------------------------------------------------------ hands / lock sway
def lock_sway(t):
    """Small natural drift of the held padlock (mm, deg) only outside the mechanism close-ups."""
    t = np.asarray(t, float)
    amt = 1 - seg(t, 2.2, 2.9) + seg(t, 24.6, 25.6)
    amt = np.clip(amt, 0, 1)
    dx = 0.35 * np.sin(2 * np.pi * 0.23 * t + 0.4) + 0.15 * np.sin(2 * np.pi * 0.61 * t + 1.9)
    dz = 0.30 * np.sin(2 * np.pi * 0.17 * t + 2.1) + 0.12 * np.sin(2 * np.pi * 0.53 * t)
    rz = 0.35 * np.sin(2 * np.pi * 0.19 * t + 0.7)
    # press pushes the padlock down a touch, with a recoil after the click
    press = -0.9 * seg(t, T_PRESS0, T_CLICK) * (1 - seg(t, T_CLICK, T_CLICK + 0.18)) - 0.35 * seg(t, T_CLICK, T_CLICK + 0.18)
    return amt * dx, amt * dz + press, amt * rz


def press_hand_offset(t):
    """Right thumb for the press, relative to its contact pose on the open shackle top (mm)."""
    t = np.asarray(t, float)
    approach = 1 - seg(t, 26.15, T_PRESS0)
    # comes in from upper right
    off = np.stack([38.0 * approach, 0.0 * approach - 6.0 * approach, 46.0 * approach], -1)
    down = G.POP_H - np.maximum(shackle_h(t), 0)
    off[..., 2] -= np.where(t >= T_PRESS0, down, 0.0)
    return off


# ------------------------------------------------------------------ camera
# (t, target x, y, z, azimuth deg, elevation deg, frame height mm)
CAM_KEYS = [
    (0.00, 1.0, 0.0, 17.0, 21.0, -7.0, 112.0),
    (1.20, 1.5, 0.0, 16.5, 19.5, -6.5, 106.0),
    (2.40, 4.0, 0.0, 15.0, 15.0, -4.5, 90.0),
    (2.95, 6.35, 0.0, 12.6, 9.0, -2.5, 61.0),
    (5.60, 6.35, 0.0, 12.4, 7.0, -2.0, 60.0),
    (8.80, 6.35, 0.0, 12.3, 5.5, -2.0, 59.5),
    (11.60, 6.35, 0.0, 12.3, 5.0, -2.0, 59.5),
    (15.70, 6.35, 0.0, 12.3, 5.0, -2.0, 58.0),
    (16.40, 6.35, 0.0, 12.3, 5.0, -2.0, 57.8),
    (19.20, 5.5, 0.0, 16.0, 24.0, 7.0, 58.0),
    (20.25, 2.0, 0.0, 39.0, 20.0, 5.0, 96.0),
    (21.60, 1.0, 0.0, 40.0, 16.0, 2.0, 108.0),
    (23.20, 1.0, 0.0, 32.0, 14.0, -3.0, 112.0),
    (25.40, 0.5, 0.0, 34.0, 18.0, -6.0, 118.0),
    (28.00, 0.5, 0.0, 36.0, 20.0, -6.0, 113.0),
]
FOCAL = 100.0
SENSOR_H = 36.0


JOLTS = [(9.10, 0.10), (9.55, 0.12), (None, 0.35), (27.80, 0.45)]   # (time, mm); None = shackle pop


def camera(t):
    ks = np.array(CAM_KEYS)
    v = catmull(ks[:, 0], ks[:, 1:], t)
    tt = np.atleast_1d(np.asarray(t, float))
    for t0, amp in JOLTS:
        t0 = T_POP if t0 is None else t0
        dt = tt - t0
        env = np.where(dt >= 0, np.exp(-np.maximum(dt, 0) / 0.07), 0.0)
        v[:, 2] += amp * env * np.sin(2 * np.pi * 11.0 * np.maximum(dt, 0)) * -1
        v[:, 0] += 0.35 * amp * env * np.sin(2 * np.pi * 7.0 * np.maximum(dt, 0) + 1.0)
    return v  # (n, 6)


# ------------------------------------------------------------------ labels (name, t_in, t_out)
LABELS = [
    ('KEY', 0.50, 2.30),
    ('PLUG', 3.00, 3.95),
    ('KEY PIN', 3.95, 4.90),
    ('DRIVER PIN', 4.90, 5.85),
    ('SPRING', 5.85, 6.70),
    ('SHEAR LINE', 6.90, 8.70),
    ('SHEAR LINE', 15.25, 16.55),
    ('SHACKLE', 20.55, 22.45),
]


def state(t):
    """Everything for one time t (scalar) as a dict of plain floats/lists."""
    t = float(t)
    kb = key_pin_bottoms(t)[0]
    db = driver_bottoms(np.array([t]))[0]
    sx, sz, srz = lock_sway(t)
    cam = camera(t)[0]
    return dict(
        t=t,
        red_tip=float(red_tip(t)), brass_tip=float(brass_tip(t)),
        plug_rot=float(plug_rot(t)),
        key_wiggle=float(key_wiggle(t)),
        key_pin=[float(x) for x in kb],
        driver=[float(x) for x in db],
        spring=[float(G.CAP_X - (x + G.DRIVER_L)) for x in db],
        bolt_nose=float(bolt_nose(t)),
        shackle=float(shackle_h(t)),
        shackle_yaw=float(shackle_yaw(t)),
        reveal=float(reveal(t)), explode=float(explode(t)),
        block_glow=float(block_glow(t)), align_glow=float(align_glow(t)),
        shear_alpha=float(shear_line_alpha(t)),
        sway=[float(sx), float(sz), float(srz)],
        press=[float(x) for x in press_hand_offset(t)],
        cam=[float(x) for x in cam],
    )


if __name__ == '__main__':
    print('T_POP', round(T_POP, 4))
    for t in [0, 2.4, 2.9, 5.6, 6.4, 7.5, 9.1, 9.55, 10.5, 11.0, 11.8, 15.7, 16.2, 19.2, 20.2, 20.4, 21.0, 22.5,
              23.5, 24.5, 27.5, 27.8, 27.99]:
        s = state(t)
        print(f"t={t:5.2f} red={s['red_tip']:6.2f} br={s['brass_tip']:6.2f} rot={s['plug_rot']:6.1f} "
              f"kp={np.round(s['key_pin'], 2)} drv={np.round(s['driver'], 2)} bolt={s['bolt_nose']:5.2f} "
              f"sh={s['shackle']:5.2f} rev={s['reveal']:.2f}")
