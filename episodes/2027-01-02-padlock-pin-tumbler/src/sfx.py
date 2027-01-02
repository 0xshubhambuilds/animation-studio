"""Synthesised soft mechanical ASMR for the padlock episode (48 kHz stereo). No samples, no music, no noise bed.

Every event time comes from motion.py (same numbers as the picture), placed sample-exact.
usage: python sfx.py OUT_DIR   -> OUT_DIR/sfx_mix.wav, events.json, audio_report.json
"""
import os
import sys
import json
import math
import numpy as np
import scipy.signal as ss
import soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import motion as MO  # noqa: E402
import lockgeo as G  # noqa: E402

SR = 48000
DUR = MO.DUR
N = int(round(SR * DUR))
RNG = np.random.default_rng(20270102)
EVENTS = []


# ------------------------------------------------------------------ primitives
def env_exp(n, tau):
    return np.exp(-np.arange(n) / (tau * SR))


def modal(partials, dur, attack=0.0008):
    """partials: [(freq, decay_s, amp)] -> damped sines with a short raised-cosine attack."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    y = np.zeros(n)
    for f, d, a in partials:
        ph = RNG.uniform(0, 2 * np.pi)
        y += a * np.sin(2 * np.pi * f * t + ph) * np.exp(-t / d)
    na = max(2, int(attack * SR))
    y[:na] *= 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, na))
    return y


def burst(dur, lo, hi, tau, order=2):
    n = int(dur * SR)
    x = RNG.standard_normal(n)
    sos = ss.butter(order, [lo, hi], btype='band', fs=SR, output='sos')
    return ss.sosfilt(sos, x) * env_exp(n, tau)


def lowpass(x, fc, order=2):
    return ss.sosfilt(ss.butter(order, fc, fs=SR, output='sos'), x)


def highpass(x, fc, order=2):
    return ss.sosfilt(ss.butter(order, fc, btype='high', fs=SR, output='sos'), x)


def mix(*xs):
    n = max(len(x) for x in xs)
    y = np.zeros(n)
    for x in xs:
        y[:len(x)] += x
    return y


def norm(x):
    m = np.max(np.abs(x)) + 1e-12
    return x / m


def jitter(f, pct=0.04):
    return f * (1 + RNG.uniform(-pct, pct))


# ------------------------------------------------------------------ sound designs
def s_pin_tick(pin, strength):
    f0 = [4300, 4750, 5150, 5600, 6050][pin]
    f0 = jitter(f0, 0.03)
    p = [(f0, 0.010, 1.0), (f0 * 1.51, 0.007, 0.55), (f0 * 2.13, 0.005, 0.3), (f0 * 0.47, 0.018, 0.35)]
    y = mix(modal(p, 0.06), 0.35 * burst(0.006, 2500, 9000, 0.0009))
    return lowpass(norm(y), 9000) * (0.18 + 0.5 * strength)


def s_pin_lift(pin):
    f0 = jitter([3300, 3600, 3900, 4200, 4500][pin], 0.04)
    y = mix(modal([(f0, 0.006, 1.0), (f0 * 1.7, 0.004, 0.4)], 0.03), 0.25 * burst(0.004, 2000, 7000, 0.0008))
    return lowpass(norm(y), 8000) * 0.11


def s_knock(big=1.0):
    y = modal([(jitter(520), 0.045, 1.0), (jitter(1240), 0.028, 0.6), (jitter(2110), 0.016, 0.38),
               (jitter(3350), 0.010, 0.2), (115, 0.035, 0.55)], 0.25)
    y = norm(lowpass(mix(y, 0.5 * burst(0.02, 700, 4500, 0.003)), 7000))
    # key rattle in the keyway right after the hit
    for dt, a in ((0.024, 0.22), (0.047, 0.14), (0.071, 0.08)):
        k = int(dt * SR)
        r = norm(modal([(jitter(3600, 0.1), 0.006, 1), (jitter(5200, 0.1), 0.004, 0.5)], 0.03))
        y[k:k + len(r)] += a * r
    return y * 0.95 * big


def s_seat(bright=1.0):
    y = modal([(jitter(1650), 0.020, 1.0), (jitter(2580), 0.014, 0.7), (jitter(3900), 0.009, 0.4),
               (jitter(820), 0.030, 0.45)], 0.15)
    y = mix(y, 0.45 * burst(0.008, 1500, 8000, 0.0012))
    return lowpass(norm(y), 9000) * 0.62 * bright


def s_align():
    """Five pins settling on the shear line: tight cluster + a soft ring."""
    y = np.zeros(int(0.9 * SR))
    for i, dt in enumerate((0.0, 0.007, 0.012, 0.019, 0.026)):
        k = int(dt * SR)
        tk = s_pin_tick(i, 0.6)
        y[k:k + len(tk)] += tk
    ring = modal([(2960, 0.32, 0.6), (4452, 0.22, 0.35), (6650, 0.12, 0.18), (1480, 0.40, 0.25)], 0.9, attack=0.004)
    return y + 0.16 * norm(ring)


def s_glint():
    ring = modal([(3120, 0.22, 0.6), (4690, 0.15, 0.35), (1860, 0.28, 0.3)], 0.6, attack=0.01)
    return 0.07 * norm(ring)


def s_creak(dur):
    """Stick-slip torque creak: pulse train speeding up through a 1.1 kHz resonator."""
    n = int(dur * SR)
    y = np.zeros(n)
    t = 0.0
    while t < dur:
        k = int(t * SR)
        a = 0.3 + 0.7 * t / dur
        g = modal([(jitter(1100, 0.06), 0.004, 1.0), (jitter(2300, 0.06), 0.003, 0.5)], 0.02)
        e = min(n, k + len(g))
        y[k:e] += a * g[:e - k]
        t += 1.0 / (45 + 110 * t / dur) * RNG.uniform(0.7, 1.3)
    return lowpass(norm(y), 5000) * 0.14


def s_slide(speed, rough=1.0, lo=900, hi=4200, gain=0.16):
    """Friction as stick-slip micro-impacts (damped metallic partials), rate and level follow the speed.
    No filtered-noise wash: every grain is a tiny tonal tick, band-limited to lo..hi."""
    n = len(speed)
    y = np.zeros(n)
    sp = np.abs(speed)
    cum = np.cumsum(sp) / SR
    step = 0.03                        # mm between micro-slips
    marks = np.searchsorted(cum, np.arange(step, cum[-1], step))
    g_len = int(0.012 * SR)
    tt = np.arange(g_len) / SR
    for k in marks:
        if k + g_len >= n:
            break
        f = math.exp(RNG.uniform(math.log(lo * 1.2), math.log(hi * 0.85)))
        dec = RNG.uniform(0.0012, 0.0035)
        a = RNG.lognormal(0.0, 0.55) * 0.5
        y[k:k + g_len] += a * np.sin(2 * np.pi * f * tt + RNG.uniform(0, 6.28)) * np.exp(-tt / dec)
    y = ss.sosfilt(ss.butter(4, [lo * 0.7, hi], btype='band', fs=SR, output='sos'), y)
    for f, q in ((1850, 14), (2950, 16)):
        b, a_ = ss.iirpeak(f, q, fs=SR)
        y = y + 0.5 * ss.lfilter(b, a_, y)
    lvl = np.where(sp > 0.2, 0.35 + 0.65 * np.clip(sp / 25.0, 0, 1) ** 0.6, 0.0)
    lvl = ss.sosfiltfilt(ss.butter(1, 30, fs=SR, output='sos'), lvl)
    return y * lvl * gain * rough * 1.15


def s_rotate(speed):
    """Plug turning in its bore: low-mid micro-slip ticks (speed in deg/s)."""
    n = len(speed)
    sp = np.abs(speed)
    cum = np.cumsum(sp) / SR
    marks = np.searchsorted(cum, np.arange(0.12, cum[-1], 0.12))
    y = np.zeros(n)
    g_len = int(0.016 * SR)
    tt = np.arange(g_len) / SR
    for k in marks:
        if k + g_len >= n:
            break
        f = math.exp(RNG.uniform(math.log(420), math.log(2300)))
        dec = RNG.uniform(0.002, 0.005)
        y[k:k + g_len] += RNG.lognormal(0, 0.5) * 0.5 * np.sin(2 * np.pi * f * tt + RNG.uniform(0, 6.28)) * np.exp(-tt / dec)
    y = ss.sosfilt(ss.butter(4, [300, 2800], btype='band', fs=SR, output='sos'), y)
    b, a_ = ss.iirpeak(980, 10, fs=SR)
    y = y + 0.7 * ss.lfilter(b, a_, y)
    lvl = np.where(sp > 0.5, 0.4 + 0.6 * np.clip(sp / 60.0, 0, 1) ** 0.5, 0.0)
    lvl = ss.sosfiltfilt(ss.butter(1, 25, fs=SR, output='sos'), lvl)
    return y * lvl * 0.2


def s_cam_click():
    y = modal([(jitter(2250), 0.016, 1.0), (jitter(3480), 0.010, 0.5), (jitter(1120), 0.02, 0.4)], 0.1)
    return norm(mix(y, 0.3 * burst(0.006, 1500, 7000, 0.001))) * 0.42


def s_spring(dur, f=(880, 2300, 3900)):
    n = int(dur * SR)
    t = np.arange(n) / SR
    exc = RNG.standard_normal(n) * (0.4 + 0.6 * np.sin(np.pi * np.clip(t / dur, 0, 1)))
    exc *= (RNG.uniform(size=n) < 0.02)
    y = np.zeros(n)
    for ff in f:
        b, a_ = ss.iirpeak(jitter(ff), 35, fs=SR)
        y += ss.lfilter(b, a_, exc)
    return lowpass(norm(y), 6000) * 0.12


def s_pop():
    """Shackle released: spring zip, hit on the heel stop with a steel ring, small rebound."""
    zip_n = int(0.085 * SR)
    t = np.arange(zip_n) / SR
    f = 900 + 2600 * (t / t[-1]) ** 1.5
    zipc = np.sin(2 * np.pi * np.cumsum(f) / SR) * (t / t[-1]) ** 2 * 0.25
    zipc += 0.2 * burst(0.085, 1200, 6000, 0.05) * (t / t[-1])
    hit = modal([(jitter(1780), 0.42, 1.0), (jitter(2890), 0.30, 0.7), (jitter(4390), 0.20, 0.45),
                 (jitter(6120), 0.11, 0.25), (jitter(640), 0.08, 0.5), (140, 0.05, 0.5)], 1.2)
    hit = mix(hit, 0.6 * burst(0.01, 1500, 9000, 0.0015))
    y = np.zeros(zip_n + len(hit) + int(0.2 * SR))
    y[:zip_n] += zipc
    y[zip_n:zip_n + len(hit)] += 0.9 * hit
    for dt, a in ((0.055, 0.22), (0.105, 0.09)):
        k = zip_n + int(dt * SR)
        r = modal([(jitter(1780), 0.15, 1.0), (jitter(2890), 0.1, 0.6)], 0.4)
        y[k:k + len(r)] += a * r
    return lowpass(y, 10000) * 0.8, zip_n


def s_stop(soft=1.0):
    y = modal([(jitter(1380), 0.03, 1.0), (jitter(2240), 0.02, 0.5), (jitter(690), 0.04, 0.5)], 0.18)
    return norm(mix(y, 0.25 * burst(0.006, 1000, 6000, 0.001))) * 0.4 * soft


def s_bolt_return():
    y = modal([(jitter(1960), 0.04, 1.0), (jitter(3050), 0.025, 0.6), (jitter(980), 0.05, 0.5)], 0.25)
    return norm(mix(y, 0.35 * burst(0.006, 1200, 8000, 0.001))) * 0.5


def s_clink(a=1.0):
    y = modal([(jitter(2620, 0.06), 0.11, 1.0), (jitter(4130, 0.06), 0.07, 0.55), (jitter(5960, 0.06), 0.04, 0.3)], 0.35)
    return norm(mix(y, 0.2 * burst(0.004, 2000, 9000, 0.0008))) * 0.16 * a


def s_tap():
    y = modal([(jitter(3100), 0.05, 1.0), (jitter(4700), 0.035, 0.5), (jitter(6400), 0.02, 0.25)], 0.2)
    return norm(mix(y, 0.2 * burst(0.004, 2500, 9000, 0.0008))) * 0.24


def s_touch():
    y = mix(modal([(185, 0.025, 1.0), (420, 0.015, 0.4)], 0.08), 0.3 * lowpass(burst(0.01, 100, 1500, 0.004), 1500))
    return norm(y) * 0.18


def s_click_final():
    y = modal([(jitter(2420), 0.045, 1.0), (jitter(3710), 0.03, 0.6), (jitter(5230), 0.018, 0.35),
               (jitter(760), 0.07, 0.6), (150, 0.05, 0.45)], 0.6)
    tail = modal([(2420, 0.22, 0.12), (3710, 0.15, 0.06)], 0.6)
    return norm(lowpass(mix(y, 0.55 * burst(0.008, 1500, 9000, 0.0012), tail), 10000)) * 0.9


def s_shimmer(dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    y = np.zeros(n)
    for f, a in ((1830, 0.5), (2710, 0.6), (3970, 0.45), (5230, 0.3), (6880, 0.15)):
        ph = RNG.uniform(0, 6.28)
        am = 0.75 + 0.25 * np.sin(2 * np.pi * RNG.uniform(5, 9) * t + ph)
        y += a * np.sin(2 * np.pi * jitter(f, 0.01) * t + ph) * am
    e = np.minimum(1, t / 0.12) * np.exp(-np.maximum(0, t - 0.12) / (dur * 0.45))
    return norm(y * e) * 0.085


def s_cover_slide(dur, closing=False):
    n = int(dur * SR)
    sp = np.full(n, 9.0) * np.sin(np.pi * np.linspace(0, 1, n)) ** 0.8
    y = s_slide(sp, lo=600, hi=3800, gain=0.5)
    tuk = modal([(jitter(880), 0.045, 1.0), (jitter(1690), 0.03, 0.6), (jitter(2620), 0.02, 0.35),
                 (160, 0.04, 0.6)], 0.25)
    tuk = norm(mix(tuk, 0.3 * burst(0.006, 800, 6000, 0.0015))) * (0.42 if closing else 0.22)
    out = np.zeros(n + len(tuk))
    out[:n] += y
    out[n:] += tuk
    return out, n


# ------------------------------------------------------------------ mixing helpers
L = np.zeros(N)
R = np.zeros(N)


def place(sig, t, pan=0.0, gain=1.0, name='', kind='event', onset=None):
    """Add sig starting at time t (s). pan -1..1. onset: sample offset inside sig of the audible attack."""
    k = int(round(t * SR))
    if onset:
        k -= onset
    a = max(0, -k)
    k = max(0, k)
    n = min(len(sig) - a, N - k)
    if n <= 0:
        return
    s = sig[a:a + n] * gain
    gl = math.cos((pan + 1) * math.pi / 4)
    gr = math.sin((pan + 1) * math.pi / 4)
    L[k:k + n] += s * gl * 1.4142 / 2 + s * 0.5 * (1 - abs(pan)) * 0
    R[k:k + n] += s * gr * 1.4142 / 2
    if name:
        EVENTS.append(dict(t=round(float(t), 4), name=name, kind=kind, pan=round(pan, 2)))


def place_bed(sig, t0, pan=0.0, name=''):
    place(sig, t0, pan=pan, name=name, kind='continuous')


# ------------------------------------------------------------------ build from the motion model
def build():
    fs = 1000.0
    T = np.arange(0, DUR, 1 / fs)
    kp = MO.key_pin_bottoms(T)                  # (n, 5)
    rot = MO.plug_rot(T)
    red = MO.red_tip(T)
    br = MO.brass_tip(T)
    # ---- pin events
    for i in range(5):
        u = kp[:, i]
        v = np.gradient(u, 1 / fs)
        moving_down = v < -3.0
        moving_up = v > 3.0
        for k in range(1, len(T) - 1):
            # landing: descending then stopped / reversing
            if moving_down[k - 1] and not moving_down[k]:
                vb = -np.min(v[max(0, k - 25):k])
                EVENTS_PIN.append((T[k], i, 'land', min(1.0, vb / 60.0)))
            # lift start from rest or from a valley
            if moving_up[k] and not moving_up[k - 1]:
                EVENTS_PIN.append((T[k], i, 'lift', 0.3))
    # de-duplicate close events per pin
    EVENTS_PIN.sort()
    last = {}
    for t, i, kind, sgt in EVENTS_PIN:
        if t - last.get((i, kind), -1) < 0.03:
            continue
        last[(i, kind)] = t
        pan = 0.25 + 0.06 * (i - 2)
        if kind == 'land':
            place(s_pin_tick(i, sgt), t, pan, name=f'pin{i} land', kind='contact')
        else:
            place(s_pin_lift(i), t, pan, name=f'pin{i} lift', kind='contact')
    # ---- key slides (only while the blade is in the keyway)
    for tip, nm in ((red, 'red key slide'), (br, 'brass key slide')):
        v = np.gradient(tip, 1 / fs)
        inside = (tip > 0.0) & (tip < 26.5)
        sp = np.where(inside, v, 0.0)
        sp_s = np.interp(np.arange(N) / SR, T, sp)
        y = s_slide(sp_s, gain=0.2)
        L[:] += y * 0.72
        R[:] += y * 0.68
        EVENTS.append(dict(t=float(T[np.argmax(np.abs(sp) > 0.5)]), name=nm, kind='continuous'))
    # key enters / exits the keyway face
    for tip, nm in ((red, 'red'), (br, 'brass')):
        cross = np.where((tip[:-1] < 0) & (tip[1:] >= 0))[0]
        for k in cross:
            place(s_tap(), T[k], 0.0, name=f'{nm} key tip meets keyway', kind='contact')
        cross = np.where((tip[:-1] >= 0) & (tip[1:] < 0))[0]
        for k in cross:
            place(s_tap() * 0.7, T[k], 0.0, name=f'{nm} key tip leaves keyway', kind='contact')
    # seats
    place(s_seat(0.9), MO.T_RED_SEAT, 0.05, name='red key seats', kind='contact')
    for t0, du, amp in MO.JIGGLES:
        place(s_seat(0.45), t0 + du, 0.05, name='red key re-seats (jiggle)', kind='contact')
        place(s_pin_tick(2, 0.2), t0 + du * 0.5, 0.3, name='jiggle pin tick', kind='contact')
    place(s_seat(1.0), MO.T_BR_SEAT, 0.05, name='brass key seats', kind='contact')
    place(s_align(), MO.T_BR_SEAT + 0.012, 0.22, name='five splits align at the shear line', kind='contact')
    place(s_glint(), 6.85, 0.2, name='shear line shows blocking driver', kind='accent')
    # blocked turns
    place(s_creak(0.20), 8.90, 0.1, name='torque creak 1', kind='continuous')
    place(s_knock(1.0), MO.KNOCKS[0], 0.15, name='blocked knock 1', kind='contact')
    place(s_creak(0.19), 9.36, 0.1, name='torque creak 2', kind='continuous')
    place(s_knock(1.15), MO.KNOCKS[1], 0.15, name='blocked knock 2', kind='contact')
    place(s_stop(0.5), 9.92, 0.1, name='plug springs back to zero', kind='contact')
    # rotation
    v = np.gradient(rot, 1 / fs)
    wig = np.gradient(MO.key_wiggle(T), 1 / fs)
    sp = np.where(T > 12.0, v, np.where((T > 8.85) & (T < 9.98), v * 1.6, 0.0)) + 4.0 * wig
    y = s_rotate(np.interp(np.arange(N) / SR, T, sp))
    L[:] += y * 0.7
    R[:] += y * 0.7
    EVENTS.append(dict(t=16.2, name='plug rotation (out and back)', kind='continuous'))
    # drivers slide off onto the plug surface (|rot| crosses 13.6 deg)
    cr = np.where((np.abs(rot[:-1]) < 13.6) & (np.abs(rot[1:]) >= 13.6) & (T[:-1] > 12))[0]
    for k in cr:
        for i in range(5):
            place(s_pin_tick(i, 0.25) * 0.8, T[k] + 0.004 * i, 0.25, name=f'driver {i} onto plug surface', kind='contact')
    cr = np.where((np.abs(rot[:-1]) >= 13.6) & (np.abs(rot[1:]) < 13.6) & (T[:-1] > 12))[0]
    for k in cr:
        for i in range(5):
            place(s_pin_tick(i, 0.35), T[k] + 0.005 * i, 0.25, name=f'driver {i} back over its chamber', kind='contact')
    # cam meets the bolt tab, bolt pulls back (spring), shackle pops
    nose = MO.cam_push_nose(T)
    moving = np.where((nose[:-1] >= G.BOLT_NOSE_LOCKED - 1e-6) & (nose[1:] < G.BOLT_NOSE_LOCKED - 1e-6))[0]
    t_cam = float(T[moving[0]]) if len(moving) else 19.2
    place(s_cam_click(), t_cam, -0.05, name='cam lobe meets bolt', kind='contact')
    place(s_spring(MO.T_POP - t_cam), t_cam, -0.1, name='latch spring compresses', kind='continuous')
    pop, zn = s_pop()
    place(pop, MO.T_POP, -0.05, name='shackle springs open (hits stop +0.085 s)', kind='contact')
    EVENTS.append(dict(t=round(MO.T_POP + MO.POP_DUR, 4), name='shackle hits heel stop', kind='contact'))
    place(s_spring(0.5, f=(620, 1450, 2480)), MO.T_POP + 0.02, -0.25, name='heel spring extends', kind='continuous')
    place(s_stop(0.8), MO.ROT_T[9], 0.0, name='plug reaches 90 deg stop', kind='contact')
    # bolt returns when the cam backs off (turn back)
    back = np.where((nose[:-1] < G.BOLT_NOSE_LOCKED - 1e-6) & (nose[1:] >= G.BOLT_NOSE_LOCKED - 1e-6) & (T[:-1] > 21))[0]
    if len(back):
        place(s_bolt_return(), float(T[back[0]]), -0.1, name='bolt springs forward', kind='contact')
    place(s_stop(0.9), MO.ROT_T[-1], 0.0, name='plug back at zero', kind='contact')
    # explode / reveal / reconstruct
    place(s_shimmer(0.75), 2.40, 0.0, name='housing turns transparent', kind='accent')
    cs, n = s_cover_slide(0.55)
    place(cs, 2.50, 0.0, name='covers slide apart', kind='continuous')
    cs, n = s_cover_slide(0.80, closing=True)
    place(cs, 24.15, 0.0, name='covers slide back, seat at 24.95', kind='continuous')
    place(s_shimmer(0.9), 24.25, 0.0, name='housing turns solid', kind='accent')
    # open shackle swings on its heel leg: friction in the bore follows the swing speed
    yw = np.gradient(MO.shackle_yaw(T), 1 / fs)
    yv = np.interp(np.arange(N) / SR, T, yw * 14.0)
    y = s_rotate(yv) * 0.85
    L[:] += y * 0.8
    R[:] += y * 0.6
    EVENTS.append(dict(t=float(MO.WOBBLE_T[0]), name='open shackle swings on its heel leg', kind='continuous'))
    # open shackle wobbles
    for k, tw in enumerate(MO.WOBBLE_T[1:-1]):
        place(s_clink(0.9 - 0.12 * k), tw, -0.15, name='open shackle clinks in its bore', kind='contact')
    # thumb press and final click
    place(s_touch(), MO.T_PRESS0, -0.05, name='thumb touches shackle', kind='contact')
    n = int((MO.T_CLICK - MO.T_PRESS0) * SR)
    sp = np.full(n, 22.0) * np.sin(np.pi * np.linspace(0, 1, n)) ** 0.5
    place(s_slide(sp, lo=700, hi=3600, gain=0.45), MO.T_PRESS0, -0.05, name='shackle slides down', kind='continuous')
    place(s_creak(0.30) * 0.8, MO.T_CLICK - 0.30, 0.05, name='toe cams the bolt back', kind='continuous')
    place(s_click_final(), MO.T_CLICK, 0.0, name='latch snaps into the notch: locked', kind='contact')
    # springs ring softly after the red key leaves (pins reset)
    for i in range(5):
        place(s_spring(0.45, f=(960 + 70 * i, 2480 + 90 * i, 4100 + 60 * i)) * 1.3, 10.98 + 0.03 * i, 0.3,
              name=f'spring {i} rings after reset', kind='continuous')
    # wrong key wiggling in the keyway: a tick at each reversal
    for tw in MO.WIG_T[1:-1]:
        if abs(MO.key_wiggle(tw)) > 0.2:
            place(s_pin_tick(2, 0.25) * 0.9, tw, 0.1, name='key play tick (wiggle)', kind='contact')
    # shackle toe clears the body top after the pop; toe re-enters its bore on the press
    place(s_clink(0.8), MO.T_PRESS0 + 0.08, -0.1, name='toe re-enters its bore', kind='contact')
    # hand holding padlock: tiny skin/brass settles early and late
    place(s_touch() * 0.35, 0.02, -0.3, name='grip settles', kind='contact')


EVENTS_PIN = []


def limit(x, thr_db, look=0.002, rel=0.060):
    """Lookahead peak limiter on 4x-oversampled peaks: smooth gain, no clipping."""
    thr = 10 ** (thr_db / 20)
    up = ss.resample_poly(np.max(np.abs(x), axis=1), 4, 1)
    pk = np.max(up.reshape(-1, 4), axis=1)[:len(x)]
    need = np.minimum(1.0, thr / np.maximum(pk, 1e-9))
    la = int(look * SR)
    from scipy.ndimage import minimum_filter1d
    g = minimum_filter1d(need, size=2 * la + 1, mode='nearest')
    # release smoothing (one-pole, only upward) + attack already covered by the lookahead window
    a = math.exp(-1.0 / (rel * SR))
    out = np.empty_like(g)
    cur = 1.0
    for i in range(len(g)):
        cur = g[i] if g[i] < cur else a * cur + (1 - a) * g[i]
        out[i] = cur
    return x * out[:, None]


def measure(x):
    import pyloudnorm as pyln
    meter = pyln.Meter(SR)
    lufs = meter.integrated_loudness(x)
    up = ss.resample_poly(x, 4, 1, axis=0)
    tp = 20 * np.log10(np.max(np.abs(up)) + 1e-12)
    return lufs, tp


def gaps(x, thr_db=-50.0, win=0.01):
    mono = np.sqrt(np.mean(x ** 2, axis=1))
    w = int(win * SR)
    n = len(mono) // w
    rms = np.sqrt(np.mean(mono[:n * w].reshape(n, w) ** 2, axis=1) + 1e-20)
    db = 20 * np.log10(rms)
    quiet = db < thr_db
    runs, cur, start = [], 0, 0
    for i, q in enumerate(quiet):
        if q:
            if cur == 0:
                start = i
            cur += 1
        else:
            if cur:
                runs.append((start * win, cur * win))
            cur = 0
    if cur:
        runs.append((start * win, cur * win))
    cov = float(np.mean(db >= -45.0))
    return runs, cov, db


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    build()
    x = np.stack([L, R], 1)
    # gentle glue: soft-knee compressor-ish saturation
    lufs, tp = measure(x)
    target = -17.5
    x *= 10 ** ((target - lufs) / 20)
    lufs2, tp2 = measure(x)
    for _ in range(4):
        if tp2 <= -2.3:
            break
        x = limit(x, -2.6)
        lufs2, tp2 = measure(x)
        x *= 10 ** ((target - lufs2) / 20)
        lufs2, tp2 = measure(x)
    runs, cov, db = gaps(x)
    runs_sorted = sorted(runs, key=lambda r: -r[1])
    sf.write(os.path.join(out, 'sfx_mix.wav'), x.astype(np.float32), SR, subtype='FLOAT')
    json.dump(sorted(EVENTS, key=lambda e: e['t']), open(os.path.join(out, 'events.json'), 'w'), indent=0)
    rep = dict(lufs=round(lufs2, 2), true_peak_dbtp=round(tp2, 2), coverage_45dB=round(cov, 4),
               longest_gaps_below_50dB=[(round(a, 2), round(b, 2)) for a, b in runs_sorted[:8]],
               n_events=len(EVENTS), n_contacts=sum(1 for e in EVENTS if e['kind'] == 'contact'))
    json.dump(rep, open(os.path.join(out, 'audio_report.json'), 'w'), indent=1)
    print(json.dumps(rep, indent=1))


if __name__ == '__main__':
    main()
