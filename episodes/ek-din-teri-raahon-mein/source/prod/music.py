"""Original synthesized instrumental for the short (no samples, no downloaded audio, no existing melody).

Instruments are built from equations in numpy/scipy: santoor-like hammered strings (additive, paired detuned
strings, hammer noise), bansuri-like flute (phase-modulated sine + breath noise + vibrato + glides), tanpura drone,
string pad, bass, tabla-like drums, shaker and story SFX (wind, bicycle bell, sparkle, morph shimmer, whooshes).
Key D, Bhupali-flavoured major pentatonic, 85.97 BPM, 12 bars = 33.5 s.

Loop: every event is placed in two consecutive periods and the second period is kept, so reverb and note tails
from the end of the film are already present at its start.

usage: python music.py OUT.wav   (also writes OUT.json with the cue list)
"""
import json
import sys

import numpy as np
import scipy.signal as sg

SR = 48000
DUR = 33.5
N = int(round(DUR * SR))            # 1,608,000 samples
BPM = 48 * 60 / DUR                 # 85.97
BEAT = 60.0 / BPM
BAR = 4 * BEAT
S16 = BEAT / 4
rng = np.random.default_rng(20261227)


def bar(b, beat=0.0):
    return (b - 1) * BAR + beat * BEAT


def mtof(m):
    return 440.0 * 2 ** ((m - 69) / 12.0)


NOTE = {'D4': 62, 'E4': 64, 'F#4': 66, 'G4': 67, 'A4': 69, 'B4': 71, 'C#5': 73, 'D5': 74, 'E5': 76,
        'F#5': 78, 'G5': 79, 'A5': 81, 'B5': 83, 'C#6': 85, 'D6': 86, 'E6': 88, 'F#6': 90, 'A6': 93,
        'D2': 38, 'E2': 40, 'F#2': 42, 'G2': 43, 'A2': 45, 'B1': 35, 'G1': 31, 'A1': 33, 'D3': 50, 'A3': 57,
        'B2': 47, 'F#3': 54, 'D1': 26}


# ----------------------------------------------------------------------------- buses (2 periods)
L2 = 2 * N + SR
BUS = {k: np.zeros((2, L2)) for k in ('santoor', 'flute', 'drone', 'pad', 'bass', 'perc', 'sfx', 'shimmer')}
SEND = {'santoor': 0.30, 'flute': 0.42, 'drone': 0.25, 'pad': 0.35, 'bass': 0.05, 'perc': 0.12, 'sfx': 0.25,
        'shimmer': 0.65}
CUES = []


def place(bus, x, t, pan=0.0, gain=1.0, both=True):
    """add mono or stereo signal x at time t (seconds) in both periods"""
    if x.ndim == 1:
        a = np.pi / 4 * (pan + 1)
        x = np.stack([x * np.cos(a), x * np.sin(a)]) * np.sqrt(2)
    for per in ((0, 1) if both else (0,)):
        i0 = int(round((t + per * DUR) * SR))
        if i0 >= L2:
            continue
        i1 = min(L2, i0 + x.shape[1])
        s0 = 0
        if i0 < 0:
            s0 = -i0
            i0 = 0
        if i1 > i0:
            BUS[bus][:, i0:i1] += gain * x[:, s0:s0 + (i1 - i0)]


def env_adsr(n, a=0.005, d=0.1, s=0.7, r=0.2, hold=None):
    t = np.arange(n) / SR
    hold = n / SR - r if hold is None else hold
    e = np.where(t < a, t / max(a, 1e-6), 1.0)
    dd = np.clip((t - a) / max(d, 1e-6), 0, 1)
    e = np.where(t >= a, 1 - (1 - s) * dd, e)
    rel = np.clip((t - hold) / max(r, 1e-6), 0, 1)
    return e * (1 - rel)


def lp(x, fc, order=2):
    b, a = sg.butter(order, fc / (SR / 2), 'low')
    return sg.lfilter(b, a, x)


def bp(x, f1, f2, order=2):
    b, a = sg.butter(order, [f1 / (SR / 2), f2 / (SR / 2)], 'band')
    return sg.lfilter(b, a, x)


def hp(x, fc, order=2):
    b, a = sg.butter(order, fc / (SR / 2), 'high')
    return sg.lfilter(b, a, x)


# ----------------------------------------------------------------------------- instruments
def santoor(m, vel=1.0, ring=2.4, bright=1.0):
    f0 = mtof(m)
    n = int(ring * SR)
    t = np.arange(n) / SR
    y = np.zeros(n)
    B = 0.00035
    for k in range(1, 14):
        fk = k * f0 * np.sqrt(1 + B * k * k)
        if fk > 15000:
            break
        amp = (1.0 / k ** 1.15) * (0.55 + 0.45 * bright) ** (k - 1)
        if k == 2:
            amp *= 1.15
        dec = 1.25 + 0.55 * k + 0.004 * f0
        for det, ph in ((-2.2, rng.uniform(0, 6.28)), (2.6, rng.uniform(0, 6.28))):
            y += amp * np.exp(-dec * t) * np.sin(2 * np.pi * fk * 2 ** (det / 1200) * t + ph)
    hn = int(0.012 * SR)
    ham = bp(rng.normal(size=hn), 1800, 6500) * np.exp(-np.arange(hn) / (0.0025 * SR))
    y[:hn] += ham * 0.9 * bright
    y *= np.minimum(1.0, t / 0.0015)
    y *= np.minimum(1.0, (n / SR - t) / 0.05)
    return y * vel * 0.16


def santoor_note(t, m, dur_beats, vel=0.8, pan=0.0, tremolo=True):
    """long notes are sustained with a soft tremolo roll, as santoor players do"""
    place('santoor', santoor(m, vel), t, pan)
    if tremolo and dur_beats >= 1.0:
        k = 1
        tt = t + S16 * 0.5
        while tt < t + dur_beats * BEAT - S16 * 0.6:
            place('santoor', santoor(m, vel * (0.32 + 0.06 * (k % 2)), ring=1.2, bright=0.6), tt,
                  pan + (0.08 if k % 2 else -0.08))
            tt += S16 * 0.5
            k += 1


def flute_phrase(notes, t0, vel=0.7, pan=0.1, bus='flute'):
    """notes: list of (start_beat, dur_beats, midi) relative to t0; legato notes glide"""
    notes = sorted(notes)
    start = t0 + notes[0][0] * BEAT
    end = t0 + (notes[-1][0] + notes[-1][1]) * BEAT + 0.25
    n = int((end - start) * SR)
    t = np.arange(n) / SR + start
    f = np.zeros(n)
    amp = np.zeros(n)
    vib_on = np.zeros(n)
    for i, (sb, db, m) in enumerate(notes):
        a = t0 + sb * BEAT
        b = a + db * BEAT
        sel = (t >= a) & (t < b + (0.0 if i + 1 < len(notes) else 0.25))
        f[sel] = mtof(m)
        vib_on[sel] = np.clip((t[sel] - a - 0.22) / 0.35, 0, 1)
        nxt = notes[i + 1] if i + 1 < len(notes) else None
        legato = nxt is not None and abs(nxt[0] - (sb + db)) < 0.05
        att = 0.07 if (i == 0 or not legato_prev(notes, i)) else 0.0
        e = np.ones(sel.sum())
        tt = t[sel] - a
        if att > 0:
            e *= np.minimum(1.0, tt / att)
        if not legato:
            rel = 0.16
            e *= np.clip((b - t[sel]) / rel, 0, 1) if nxt is not None else np.clip((b + 0.25 - t[sel]) / 0.4, 0, 1)
        amp[sel] = np.maximum(amp[sel], e)
    # glides: smooth the pitch curve over ~45 ms (portamento / meend)
    w = int(0.045 * SR)
    kern = np.hanning(w)
    kern /= kern.sum()
    fz = np.where(f > 0, f, np.nan)
    idx = np.where(~np.isnan(fz), np.arange(n), 0)
    np.maximum.accumulate(idx, out=idx)
    fz = fz[idx]
    fz = np.nan_to_num(fz, nan=mtof(notes[0][2]))
    lf = np.convolve(np.log(fz), kern, mode='same')
    vib = 1 + vib_on * 0.0075 * np.sin(2 * np.pi * 5.1 * t + 0.6 * np.sin(2 * np.pi * 0.37 * t))
    fr = np.exp(lf) * vib
    ph = 2 * np.pi * np.cumsum(fr) / SR
    amp = np.convolve(amp, np.hanning(int(0.02 * SR)) / (0.01 * SR), mode='same')
    tone = np.sin(ph) + 0.22 * np.sin(2 * ph + 0.4) + 0.07 * np.sin(3 * ph + 1.1) + 0.03 * np.sin(4 * ph)
    breath = bp(rng.normal(size=n), 1400, 5200) * 0.05 * (0.5 + 0.5 * amp)
    y = (tone * amp + breath * amp) * vel * 0.13
    y = lp(y, 7000)
    place(bus, y, start, pan)


def legato_prev(notes, i):
    if i == 0:
        return False
    p = notes[i - 1]
    return abs(notes[i][0] - (p[0] + p[1])) < 0.05


def tanpura_pluck(m, vel=1.0, ring=4.0):
    f0 = mtof(m)
    n = int(ring * SR)
    t = np.arange(n) / SR
    y = np.zeros(n)
    for k in range(1, 26):
        fk = k * f0
        if fk > 9000:
            break
        # jawari: upper partials bloom a little after the pluck and then fade (moving brightness)
        bloom = 1 + 1.3 * np.exp(-((t - 0.25 - 0.03 * k) / (0.35 + 0.02 * k)) ** 2) * min(1.0, k / 6)
        amp = 1.0 / k ** 0.85
        dec = 0.55 + 0.11 * k
        y += amp * bloom * np.exp(-dec * t) * np.sin(2 * np.pi * fk * (1 + 0.0004 * np.sin(2 * np.pi * 0.7 * t)) * t
                                                       + rng.uniform(0, 6.28))
    y *= np.minimum(1.0, t / 0.004) * np.minimum(1.0, (n / SR - t) / 0.3)
    return y * vel * 0.02


def pad_chord(t, ms, dur, vel=0.5, att=0.6, rel=1.2):
    n = int((dur + rel) * SR)
    tt = np.arange(n) / SR
    e = np.minimum(1.0, tt / att) * np.clip((dur + rel - tt) / rel, 0, 1) ** 1.5
    out = np.zeros((2, n))
    for j, m in enumerate(ms):
        f0 = mtof(m)
        for v in range(5):
            det = (v - 2) * 4.5 + rng.normal() * 0.8
            f = f0 * 2 ** (det / 1200)
            ph = rng.uniform(0, 1)
            saw = 2 * ((f * tt + ph) % 1.0) - 1
            ch = v % 2
            out[ch] += saw * (0.6 if v == 2 else 0.45)
    out = np.stack([lp(lp(c, 1500), 2600) for c in out])
    out *= e[None] * vel * 0.02
    place('pad', out, t)


def bass_note(t, m, dur, vel=0.8):
    f0 = mtof(m)
    n = int((dur + 0.3) * SR)
    tt = np.arange(n) / SR
    e = env_adsr(n, a=0.008, d=0.25, s=0.75, r=0.25, hold=dur)
    y = np.sin(2 * np.pi * f0 * tt) + 0.35 * np.sin(4 * np.pi * f0 * tt + 0.3) + 0.12 * np.sin(6 * np.pi * f0 * tt)
    y = lp(y * e, 900) * vel * 0.2
    place('bass', y, t, 0.0)


def tabla(stroke, vel=1.0):
    n = int(0.9 * SR)
    t = np.arange(n) / SR
    y = np.zeros(n)
    f_dayan = mtof(74)  # dayan tuned to Sa (D5)

    def dayan(dec, modes=(1, 2, 3, 4), amps=(1, 0.55, 0.35, 0.2)):
        out = np.zeros(n)
        for k, a in zip(modes, amps):
            out += a * np.exp(-dec * k ** 0.6 * t) * np.sin(2 * np.pi * f_dayan * k * (1 + 0.003 * k) * t)
        return out

    def bayan(f1, f2, dec):
        f = f2 + (f1 - f2) * np.exp(-t / 0.06)
        return np.exp(-dec * t) * np.sin(2 * np.pi * np.cumsum(f) / SR)

    click = bp(rng.normal(size=n), 2000, 8000) * np.exp(-t / 0.002)
    if stroke == 'na':
        y = dayan(9.0) + 0.3 * click
    elif stroke == 'ti':
        y = dayan(26.0, (1, 2, 3, 5), (0.6, 0.6, 0.5, 0.3)) + 0.4 * click
    elif stroke == 'ge':
        f = 78 + 34 * np.clip(t / 0.25, 0, 1)
        y = 1.4 * np.exp(-4.0 * t) * np.sin(2 * np.pi * np.cumsum(f) / SR) + 0.1 * click
    elif stroke == 'ka':
        y = 0.9 * bayan(140, 90, 30.0) + 0.5 * lp(rng.normal(size=n), 1200) * np.exp(-t / 0.012)
    elif stroke == 'dha':
        y = dayan(8.0) + 1.3 * bayan(95, 72, 3.5) + 0.3 * click
    elif stroke == 'dhi':
        y = dayan(18.0) + 1.2 * bayan(92, 74, 4.0) + 0.3 * click
    y *= np.minimum(1.0, t / 0.0008)
    return y * vel * 0.10


def shaker(vel=1.0):
    n = int(0.09 * SR)
    t = np.arange(n) / SR
    e = np.minimum(1.0, t / 0.006) * np.exp(-t / 0.022)
    return hp(rng.normal(size=n), 5500) * e * vel * 0.025


def bell_ring(vel=1.0):
    """bicycle bell: rotary striker hits a small dome ~22 times per second"""
    n = int(1.6 * SR)
    t = np.arange(n) / SR
    y = np.zeros(n)
    partials = [(2650, 1.0, 3.2), (3720, 0.55, 4.5), (5890, 0.35, 6.5), (7930, 0.18, 9.0), (2675, 0.6, 3.0)]
    hits = np.arange(0, 0.32, 1 / 22.0)
    for j, th in enumerate(hits):
        a = 1.0 - 0.5 * j / len(hits)
        tt = t - th
        m = tt >= 0
        for f, amp, dec in partials:
            y[m] += a * amp * np.exp(-dec * tt[m]) * np.sin(2 * np.pi * f * tt[m] + j)
    return lp(y, 11000) * vel * 0.010


def chime(m, vel=1.0, ring=2.5):
    f0 = mtof(m)
    n = int(ring * SR)
    t = np.arange(n) / SR
    y = np.zeros(n)
    for r, a, d in ((1.0, 1.0, 1.6), (2.76, 0.4, 3.0), (5.4, 0.2, 5.0), (8.93, 0.1, 8.0)):
        y += a * np.exp(-d * t) * np.sin(2 * np.pi * f0 * r * t + rng.uniform(0, 6.28))
    return y * np.minimum(1.0, t / 0.002) * vel * 0.03


def noise_sweep(dur, f_lo, f_hi, env, seed=0):
    """band-limited noise whoosh; env and band centre follow the given curves (arrays over dur)"""
    n = int(dur * SR)
    r = np.random.default_rng(seed)
    x = r.normal(size=(2, n))
    out = np.zeros((2, n))
    blk = 2048
    for c in range(2):
        zi = None
        for i in range(0, n, blk):
            u = i / max(1, n - 1)
            fc = f_lo + (f_hi - f_lo) * np.interp(u, np.linspace(0, 1, len(env)), env)
            b, a = sg.butter(2, [max(60, fc * 0.6) / (SR / 2), min(SR / 2 - 100, fc * 1.6) / (SR / 2)], 'band')
            if zi is None:
                zi = sg.lfilter_zi(b, a) * 0
            seg, zi = sg.lfilter(b, a, x[c, i:i + blk], zi=zi)
            out[c, i:i + blk] = seg
    e = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(env)), env)
    return out * e[None]


# ----------------------------------------------------------------------------- score
def score():
    ev = json.load(open('/projects/sandbox/.scratch/ek/build_events.json'))
    land = np.array(ev['land'], float)
    dep = np.array(ev['dep'], float)
    # --- build arpeggio: one santoor 16th per landing slot, loudness follows how many cubes land
    pat = ['A5', 'D6', 'A5', 'B5', 'A5', 'F#5', 'A5', 'E5', 'D5', 'A5', 'E5', 'A5', 'F#5', 'A5', 'B5', 'A5']
    lmax = np.log1p(land.max())
    k = 0
    for s in range(len(land)):
        if land[s] <= 0:
            continue
        v = 0.24 + 0.32 * np.log1p(land[s]) / lmax
        if s % 4 == 0:
            v *= 1.12
        t = s * S16
        santoor_note(t, NOTE[pat[k % 16]], 0.25, vel=v, pan=0.35 * np.sin(k * 0.9), tremolo=False)
        CUES.append(('build_landing', round(t, 4), int(land[s])))
        k += 1
    # girl + dupatta build-in (no cube histogram): lighter 8ths continuing the figure
    for j, s in enumerate(range(24, 31, 2)):
        santoor_note(s * S16, NOTE[pat[(k + j) % 16]], 0.5, vel=0.34 - 0.03 * j, pan=-0.2 + 0.1 * j, tremolo=False)
    # --- unbuild (bar 12): descending figure on departure slots
    dpat = ['D6', 'B5', 'A5', 'F#5', 'E5', 'D5', 'B4', 'A4', 'F#4', 'E4', 'D4']
    dmax = np.log1p(dep.max())
    j = 0
    for s in range(len(dep)):
        if dep[s] <= 0:
            continue
        t = s * S16
        santoor_note(t, NOTE[dpat[j % len(dpat)]], 0.25, vel=0.22 + 0.26 * np.log1p(dep[s]) / dmax,
                     pan=-0.3 * np.sin(j * 0.8), tremolo=False)
        CUES.append(('unbuild_departure', round(t, 4), int(dep[s])))
        j += 1

    # --- tanpura drone all film long (P S' S' S cycle every bar), continuous through the loop point
    cyc = ['A3', 'D4', 'D4', 'D3']
    for b in range(1, 13):
        for i, nm in enumerate(cyc):
            t = bar(b, i)
            place('drone', tanpura_pluck(NOTE[nm], 0.9 if i == 0 else 0.75), t, pan=-0.25 + 0.17 * i)

    # --- pad chords
    CH = {'D': ['F#4', 'A4', 'D5'], 'Bm': ['F#4', 'B4', 'D5'], 'G': ['G4', 'B4', 'D5'], 'A': ['E4', 'A4', 'C#5'],
          'Dlow': ['D4', 'A4', 'F#4']}
    prog = {2: 'D', 3: 'Bm', 4: 'G', 5: 'D', 6: 'A', 7: 'D', 8: 'Bm', 9: 'G', 10: 'A', 11: 'G', 12: 'D'}
    for b, c in prog.items():
        if b == 2:
            pad_chord(bar(2, 2), [NOTE[x] for x in CH[c]], BAR * 0.5, vel=0.35, att=1.0)
        elif b == 12:
            pad_chord(bar(12), [NOTE[x] for x in CH['D']], BAR, vel=0.55, att=0.5, rel=2.2)
        else:
            pad_chord(bar(b), [NOTE[x] for x in CH[c]], BAR, vel=0.45 if b < 7 else 0.6, att=0.5)

    # --- loop bridge: a soft D chord and an A5 santoor roll carry the end of bar 12 across the loop point into
    # the first build notes (events may run past DUR; their continuation lands at the start of the kept period)
    pad_chord(bar(12, 2.4), [NOTE[x] for x in ('D4', 'A4', 'D5', 'F#5')], BAR * 0.5 + 0.9, vel=0.55, att=0.7, rel=1.0)
    tt = bar(12, 2.9)
    k2 = 0
    while tt < DUR + 0.62:
        u = (tt - bar(12, 2.9)) / (DUR + 0.62 - bar(12, 2.9))
        place('santoor', santoor(NOTE['A5'], 0.10 + 0.12 * np.sin(np.pi * u) ** 0.7, ring=1.0, bright=0.5), tt,
              pan=0.1 if k2 % 2 else -0.1)
        tt += S16 * 0.5
        k2 += 1
    # --- bass
    roots = {3: ('B1', 'F#2'), 4: ('G1', 'D2'), 5: ('D2', 'A1'), 6: ('A1', 'E2'), 7: ('D2', 'A2'),
             8: ('B1', 'F#2'), 9: ('G1', 'D2'), 10: ('A1', 'E2'), 11: ('G1', 'D2'), 12: ('D2', 'A1')}
    for b, (r, f) in roots.items():
        if b in (3, 4, 11):
            bass_note(bar(b), NOTE[r], BAR * 0.95, vel=0.5)
        elif b == 12:
            bass_note(bar(b), NOTE[r], BAR * 0.7, vel=0.45)
        else:
            bass_note(bar(b, 0), NOTE[r], BEAT * 1.4, vel=0.75)
            bass_note(bar(b, 1.5), NOTE[f], BEAT * 0.45, vel=0.55)
            bass_note(bar(b, 2), NOTE[r], BEAT * 0.9, vel=0.65)
            bass_note(bar(b, 3), NOTE[f] - 12 if b in (7, 9) else NOTE[r] + 12, BEAT * 0.9, vel=0.5)

    # --- flute: wind/dupatta phrase (bar 3), reach + touch (bar 4), counter-line in the ride, farewell (bar 11)
    flute_phrase([(0.15, 0.85, NOTE['F#5']), (1.0, 0.5, NOTE['A5']), (1.5, 1.5, NOTE['B5']), (3.0, 1.0, NOTE['A5'])],
                 bar(3), vel=0.62)
    flute_phrase([(0.0, 0.75, NOTE['B5']), (0.75, 0.25, NOTE['A5']), (1.0, 1.0, NOTE['F#5']),
                  (2.0, 2.0, NOTE['E5'])], bar(4), vel=0.6)
    flute_phrase([(0.5, 3.5, NOTE['F#5']), (4.0, 2.0, NOTE['D5']), (6.0, 2.0, NOTE['E5']), (8.0, 2.0, NOTE['D5']),
                  (10.0, 2.0, NOTE['B4']), (12.0, 2.0, NOTE['C#5']), (14.0, 2.0, NOTE['E5'])], bar(7), vel=0.46,
                 pan=-0.25)
    flute_phrase([(0.0, 2.0, NOTE['B5']), (2.0, 1.0, NOTE['A5']), (3.0, 1.0, NOTE['F#5']), (4.0, 2.5, NOTE['D5'])],
                 bar(11), vel=0.55)

    # --- santoor melody: the world opens (bar 5), the meeting (bar 6), the ride (bars 7-10)
    mel = [
        (5, 0.0, 0.5, 'D5'), (5, 0.5, 0.5, 'E5'), (5, 1.0, 1.0, 'F#5'), (5, 2.0, 0.5, 'A5'), (5, 2.5, 0.5, 'F#5'),
        (5, 3.0, 1.0, 'E5'),
        (6, 0.5, 0.5, 'E5'), (6, 1.0, 0.5, 'F#5'), (6, 1.5, 1.5, 'A5'), (6, 3.0, 0.5, 'B5'), (6, 3.5, 0.5, 'A5'),
        (7, 0.0, 1.5, 'A5'), (7, 1.5, 0.5, 'F#5'), (7, 2.0, 0.5, 'A5'), (7, 2.5, 0.5, 'B5'), (7, 3.0, 1.0, 'D6'),
        (8, 0.0, 1.5, 'B5'), (8, 1.5, 0.5, 'A5'), (8, 2.0, 1.0, 'F#5'), (8, 3.0, 0.5, 'E5'), (8, 3.5, 0.5, 'F#5'),
        (9, 0.0, 0.5, 'D5'), (9, 0.5, 0.5, 'E5'), (9, 1.0, 0.5, 'F#5'), (9, 1.5, 0.5, 'A5'), (9, 2.0, 1.5, 'B5'),
        (9, 3.5, 0.5, 'A5'),
        (10, 0.0, 1.0, 'A5'), (10, 1.0, 0.5, 'E5'), (10, 1.5, 0.5, 'F#5'), (10, 2.0, 2.0, 'E5'),
    ]
    for (b, sb, db, nm) in mel:
        v = 0.88 if b >= 7 else 0.68
        if sb == 0.0:
            v *= 1.08
        santoor_note(bar(b, sb), NOTE[nm], db, vel=v, pan=0.12)
        # octave-lower doubling in the chorus for body
        if b >= 7 and db >= 1.0:
            santoor_note(bar(b, sb), NOTE[nm] - 12, db, vel=v * 0.35, pan=-0.15, tremolo=False)
    # santoor answers in bar 11 (sparse) under the flute
    for sb, nm in ((0.5, 'D6'), (1.5, 'B5'), (2.5, 'A5'), (3.5, 'F#5')):
        santoor_note(bar(11, sb), NOTE[nm], 0.5, vel=0.4, pan=0.3, tremolo=False)

    # --- percussion: soft entry (bar 5), groove from the ride start (bar 6 beat 2) to bar 10, gentle bar 11
    kehe = [('dha', 1.0), ('ge', 0.55), ('na', 0.6), ('ti', 0.45), ('na', 0.55), ('ka', 0.4), ('dhi', 0.8),
            ('na', 0.6)]
    for b in (5,):
        for i in (0, 2):
            place('perc', tabla('ge', 0.6), bar(b, i), -0.1)
        for i in (1, 3):
            place('perc', tabla('ti', 0.35), bar(b, i + 0.5), 0.15)
    for i, (st, v) in enumerate([('ge', 0.6), ('ti', 0.4), ('na', 0.5), ('ti', 0.35)]):
        place('perc', tabla(st, v), bar(6, 0.5 * i), 0.1)
    # little fill into the ride
    for i, st in enumerate(['na', 'ti', 'na', 'ti', 'dha', 'ti', 'ka', 'na']):
        place('perc', tabla(st, 0.5 + 0.05 * i), bar(6, 2.0 + 0.25 * i), 0.1)
    for b in (7, 8, 9, 10):
        for i, (st, v) in enumerate(kehe):
            place('perc', tabla(st, v), bar(b, 0.5 * i), -0.05 + 0.1 * (i % 2))
        if b in (8, 10):
            for i, st in enumerate(['ti', 'ra', 'ki', 'ta']):
                place('perc', tabla('ti' if st != 'ki' else 'na', 0.32), bar(b, 3.0 + 0.25 * i), 0.2)
        for i in range(16):
            v = 0.9 if i % 4 == 2 else (0.6 if i % 2 else 0.45)
            place('perc', shaker(v), bar(b, 0.25 * i) + 0.004, 0.45)
    for i, (st, v) in enumerate([('dha', 0.7), ('ge', 0.4), ('na', 0.35), ('ti', 0.3)]):
        place('perc', tabla(st, v), bar(11, i), 0.0)
    place('perc', tabla('ge', 0.45), bar(12), 0.0)

    # --- SFX tied to the picture
    t_lights = bar(3)
    for i, nm in enumerate(['D6', 'F#6', 'A6']):
        place('shimmer', chime(NOTE[nm], 0.7), t_lights + 0.06 * i, pan=-0.4 + 0.4 * i)
    CUES.append(('lights_on', round(t_lights, 4)))
    # wind gusts on the terrace (matches the cloth sim's gust function), lighter breeze in the world
    t0, t1 = bar(3) - 0.3, bar(5, 0.5)
    tt = np.linspace(t0, t1, 200)
    gust = (0.55 + 0.30 * np.sin(tt * 1.9) + 0.18 * np.sin(tt * 4.7 + 1.0)) * np.clip((tt - t0) / 0.8, 0, 1)
    gust *= np.clip((t1 - tt) / 0.6, 0, 1)
    place('sfx', noise_sweep(t1 - t0, 350, 1300, gust / gust.max(), seed=3) * 0.020, t0)
    CUES.append(('wind', round(t0, 4), round(t1, 4)))
    tb0, tb1 = bar(5, 1), bar(11, 1)
    tt = np.linspace(0, 1, 300)
    breeze = 0.35 + 0.15 * np.sin(tt * 37) + 0.1 * np.sin(tt * 11)
    breeze *= np.clip(tt / 0.05, 0, 1) * np.clip((1 - tt) / 0.08, 0, 1)
    place('sfx', noise_sweep(tb1 - tb0, 500, 900, breeze, seed=4) * 0.010, tb0)
    # touch sparkle + morph shimmer (pentatonic grains, density swells then settles)
    t_touch = bar(4, 1.5)
    for i, nm in enumerate(['D6', 'E6', 'F#6', 'A6']):
        place('shimmer', chime(NOTE[nm], 0.6 - 0.08 * i, ring=1.8), t_touch + 0.045 * i, pan=0.2 * i - 0.3)
    CUES.append(('touch', round(t_touch, 4)))
    t_m0, t_m1 = bar(4, 2), bar(5, 3)
    penta = [NOTE[x] for x in ('D6', 'E6', 'F#6', 'A6', 'B5', 'A5')]
    tt = t_m0
    while tt < t_m1:
        u = (tt - t_m0) / (t_m1 - t_m0)
        dens = 4 + 26 * np.sin(np.pi * min(1.0, u * 1.3)) ** 1.5
        place('shimmer', chime(rng.choice(penta) + 12 * (rng.random() < 0.25), 0.22 + 0.2 * rng.random(), ring=1.2),
              tt, pan=rng.uniform(-0.8, 0.8))
        tt += rng.exponential(1.0 / dens)
    CUES.append(('morph', round(t_m0, 4), round(t_m1, 4)))
    env = np.concatenate([np.linspace(0, 1, 30), np.linspace(1, 0, 50)])
    place('sfx', noise_sweep(1.0, 400, 2600, env, seed=5) * 0.03, bar(5, 1) - 0.55)  # crossing the doorway
    CUES.append(('portal_in', round(bar(5, 1), 4)))
    # bicycle bell, twice
    t_bell = bar(6)
    place('sfx', bell_ring(1.0), t_bell, pan=0.25)
    place('sfx', bell_ring(0.8), t_bell + 0.42, pan=0.25)
    CUES.append(('bell', round(t_bell, 4)))
    # exit: backward whoosh through the frame, converging shimmer as the painting re-forms
    place('sfx', noise_sweep(1.1, 2400, 400, np.concatenate([np.linspace(0, 1, 40), np.linspace(1, 0, 40)]),
                             seed=6) * 0.028, bar(11) + 0.05)
    CUES.append(('portal_out', round(bar(11) + 0.4, 4)))
    tr0, tr1 = bar(11, 2), bar(11, 3.5)
    tt = tr0
    while tt < tr1:
        u = (tt - tr0) / (tr1 - tr0)
        dens = 5 + 22 * u
        place('shimmer', chime(rng.choice(penta), 0.18 + 0.18 * u, ring=1.0), tt, pan=rng.uniform(-0.7, 0.7))
        tt += rng.exponential(1.0 / dens)
    CUES.append(('reform', round(tr0, 4), round(tr1, 4)))
    # unbuild wind lifting the cubes away
    tu0 = bar(12) - 0.2
    env = np.concatenate([np.linspace(0, 1, 30), np.ones(30), np.linspace(1, 0, 60)])
    place('sfx', noise_sweep(2.6, 600, 1800, env, seed=7) * 0.016, tu0)
    CUES.append(('unbuild', round(bar(12), 4)))


# ----------------------------------------------------------------------------- mix + master
def reverb_ir(rt60=2.3, pre=0.018):
    n = int((rt60 * 1.1 + pre) * SR)
    t = np.arange(n) / SR
    r = np.random.default_rng(77)
    ir = r.normal(size=(2, n)) * np.exp(-6.91 * t / rt60)[None]
    ir[:, :int(pre * SR)] = 0
    ir = np.stack([lp(lp(c, 6000), 9000) for c in ir])
    # early reflections
    for d, g in ((0.011, 0.5), (0.019, 0.38), (0.027, 0.3), (0.041, 0.22)):
        ir[0, int((pre + d) * SR)] += g
        ir[1, int((pre + d * 1.13) * SR)] += g
    return ir / np.sqrt((ir ** 2).sum(axis=1, keepdims=True))


def k_weight(x):
    # ITU-R BS.1770 K-weighting (48 kHz coefficients)
    b1 = [1.53512485958697, -2.69169618940638, 1.19839281085285]
    a1 = [1.0, -1.69065929318241, 0.73248077421585]
    b2 = [1.0, -2.0, 1.0]
    a2 = [1.0, -1.99004745483398, 0.99007225036621]
    return sg.lfilter(b2, a2, sg.lfilter(b1, a1, x, axis=-1), axis=-1)


def lufs(x):
    y = k_weight(x)
    blk, hop = int(0.4 * SR), int(0.1 * SR)
    ms = []
    for i in range(0, y.shape[1] - blk + 1, hop):
        ms.append((y[:, i:i + blk] ** 2).mean(axis=1).sum())
    ms = np.array(ms)
    l = -0.691 + 10 * np.log10(ms + 1e-12)
    g = ms[l > -70]
    lr = -0.691 + 10 * np.log10(g.mean()) - 10
    g2 = ms[(l > -70) & (l > lr)]
    return -0.691 + 10 * np.log10(g2.mean())


def true_peak_db(x):
    up = sg.resample_poly(x, 4, 1, axis=-1)
    return 20 * np.log10(np.abs(up).max() + 1e-12)


def limiter(x, ceiling_db=-1.7, look=0.005, rel=0.12):
    """look-ahead peak limiter on the 4x-oversampled (true) peak"""
    from scipy.ndimage import minimum_filter1d, uniform_filter1d
    up = sg.resample_poly(x, 4, 1, axis=-1)
    pk = np.abs(up).max(axis=0)[:4 * x.shape[1]].reshape(-1, 4).max(axis=1)
    c = 10 ** (ceiling_db / 20)
    need = np.minimum(1.0, c / np.maximum(pk, 1e-9))
    la = int(look * SR)
    g = minimum_filter1d(need, size=2 * la + 1)
    a = np.exp(-1.0 / (rel * SR))
    out = np.empty_like(g)
    cur = 1.0
    gl = g.tolist()
    for i, gi in enumerate(gl):
        cur = gi if gi < cur else a * cur + (1 - a) * gi
        out[i] = cur
    out = np.minimum(uniform_filter1d(out, size=la), g + (1 - g) * 0.0 + 0.0) if False else uniform_filter1d(out, la)
    out = np.minimum(out, minimum_filter1d(need, size=la // 2 * 2 + 1))
    return x * out[None]


def main():
    out = sys.argv[1]
    score()
    ir = reverb_ir()
    dry = np.zeros((2, L2))
    wet_in = np.zeros((2, L2))
    stem_gain = {'santoor': 1.0, 'flute': 0.95, 'drone': 0.8, 'pad': 1.5, 'bass': 0.9, 'perc': 1.0, 'sfx': 1.0,
                 'shimmer': 0.8}
    for k, b in BUS.items():
        dry += b * stem_gain[k]
        wet_in += b * stem_gain[k] * SEND[k]
    wet = np.stack([sg.fftconvolve(wet_in[c], ir[c])[:L2] for c in range(2)])
    mix = dry + 0.55 * wet
    mix = hp(mix, 28, order=2)
    gain_db = -14.0 - lufs(mix[:, N:2 * N])
    for it in range(8):
        pre = mix * 10 ** (gain_db / 20)
        full = limiter(pre, ceiling_db=-1.7)
        seg = full[:, N:2 * N]
        l2 = lufs(seg)
        if abs(l2 + 14.0) < 0.02:
            break
        gain_db += (-14.0 - l2)
    gr = 20 * np.log10(np.maximum(np.abs(full[:, N:2 * N]).max(axis=0), 1e-9) /
                       np.maximum(np.abs(pre[:, N:2 * N]).max(axis=0), 1e-9))
    print('gain %.2f dB after %d iterations; limiter GR max %.2f dB, >1 dB for %.2f%% of samples' % (
        gain_db, it + 1, -gr.min(), 100 * (gr < -1).mean()))
    print('integrated %.2f LUFS, true peak %.2f dBTP, sample peak %.2f dBFS' % (lufs(seg), true_peak_db(seg),
                                                                                20 * np.log10(np.abs(seg).max())))
    d_end = np.abs(seg[:, 0] - seg[:, -1]).max()
    d_med = np.median(np.abs(np.diff(seg, axis=1)))
    d_p99 = np.percentile(np.abs(np.diff(seg, axis=1)), 99)
    print('loop seam step %.5f, median step %.5f, p99 step %.5f' % (d_end, d_med, d_p99))
    pcm = np.clip(np.round(seg.T * 32767), -32768, 32767).astype('<i2')
    import wave
    with wave.open(out, 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    json.dump({'sr': SR, 'samples': int(seg.shape[1]), 'bpm': BPM, 'cues': CUES}, open(out[:-4] + '.json', 'w'),
              indent=1)


if __name__ == '__main__':
    main()
