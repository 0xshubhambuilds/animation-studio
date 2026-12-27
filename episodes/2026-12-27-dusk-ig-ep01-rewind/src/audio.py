"""Sound: an original score and every effect synthesised here (numpy/scipy, fixed seeds, no samples), mixed under the
narration and mastered to -14 LUFS integrated, true peak under -1.5 dBTP.

Score: a music-box waltz in A minor at 60 dotted-quarter beats a minute (one beat per second: the watch's tick), over
a low string pad, with stings on the slip, the hunger, the 84 and the end card. Effects follow the picture's cues."""
import json
import math
import pathlib
import sys

import numpy as np
import soundfile as sf
from scipy import signal

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from core import BUILD  # noqa: E402

SR = 48000
TL = json.load(open(BUILD / 'timeline.json'))
DUR = TL['duration']
N = int(DUR * SR)
END = TL['end_card']
rng = np.random.default_rng(2026)


def t_(d):
    return np.arange(int(d * SR)) / SR


def env(n, a=0.005, r=0.2, curve=4.0):
    e = np.ones(n)
    na = max(1, int(a * SR))
    e[:na] = np.linspace(0, 1, na)
    e *= np.exp(-np.arange(n) / SR * curve / max(r, 1e-3))
    return e


def place(buf, x, at, gain=1.0, pan=0.0):
    i = int(at * SR)
    if i >= len(buf) or i + len(x) <= 0:
        return
    j0 = max(0, -i)
    x = x[j0:]
    i = max(0, i)
    n = min(len(x), len(buf) - i)
    l, r = math.cos((pan + 1) * math.pi / 4), math.sin((pan + 1) * math.pi / 4)
    buf[i:i + n, 0] += x[:n] * gain * l * 1.414
    buf[i:i + n, 1] += x[:n] * gain * r * 1.414


def bp(x, lo, hi, order=2):
    sos = signal.butter(order, [lo / (SR / 2), min(hi / (SR / 2), 0.99)], 'band', output='sos')
    return signal.sosfilt(sos, x)


def lp(x, f, order=2):
    return signal.sosfilt(signal.butter(order, f / (SR / 2), 'low', output='sos'), x)


def hp(x, f, order=2):
    return signal.sosfilt(signal.butter(order, f / (SR / 2), 'high', output='sos'), x)


def mixa(*xs):
    """Sum clips of different lengths (zero-padded to the longest)."""
    n = max(len(x) for x in xs)
    out = np.zeros(n)
    for x in xs:
        out[:len(x)] += x
    return out


def noise(d):
    return rng.standard_normal(int(d * SR))


def midi(m):
    return 440.0 * 2 ** ((m - 69) / 12)


# ------------------------------------------------------------------------------------------------ instruments
def musicbox(f, d=1.6, vel=1.0):
    t = t_(d)
    x = np.zeros_like(t)
    for k, (h, a, dec) in enumerate([(1, 1.0, 2.2), (2.0, 0.35, 3.5), (3.01, 0.18, 5.0), (4.2, 0.12, 7.0),
                                     (5.43, 0.06, 9.0)]):
        x += a * np.sin(2 * math.pi * f * h * t + k) * np.exp(-t * dec)
    x += 0.3 * noise(d) * np.exp(-t * 300)
    return x * vel * env(len(t), 0.001, d, 0.5)


def pad(f, d, bright=0.5):
    t = t_(d)
    x = np.zeros_like(t)
    for det in (-0.08, 0.0, 0.07):
        ph = rng.uniform(0, 2 * math.pi)
        saw = signal.sawtooth(2 * math.pi * f * (1 + det / 12) * t + ph)
        x += saw
    x = lp(x, 400 + 1400 * bright)
    a = np.minimum(1, t / 1.2) * np.minimum(1, (d - t) / 1.2)
    return x * a / 3


def bell(f, d=4.0):
    t = t_(d)
    x = np.zeros_like(t)
    for h, a, dec in [(1, 1, 0.9), (2.76, 0.5, 1.6), (5.4, 0.3, 2.6), (8.9, 0.15, 4)]:
        x += a * np.sin(2 * math.pi * f * h * t) * np.exp(-t * dec)
    return x * env(len(t), 0.002, d, 0.2)


def timpani(f=55, d=2.5):
    t = t_(d)
    fr = f * (1 + 0.15 * np.exp(-t * 8))
    x = np.sin(2 * math.pi * np.cumsum(fr) / SR) * np.exp(-t * 1.6)
    x += 0.3 * lp(noise(d), 300) * np.exp(-t * 12)
    return x


# ------------------------------------------------------------------------------------------------ effects
def tick(hi=True):
    d = 0.05
    t = t_(d)
    x = bp(noise(d), 2500 if hi else 1800, 7000) * np.exp(-t * 180)
    x += 0.5 * np.sin(2 * math.pi * (3100 if hi else 2400) * t) * np.exp(-t * 220)
    return x


def ratchet(d=1.0, rate=22):
    out = np.zeros(int(d * SR))
    n = int(d * rate)
    for k in range(n):
        u = k / max(1, n - 1)
        at = int((u ** 0.9) * (d - 0.05) * SR)
        c = tick(k % 2 == 0) * (0.6 + 0.4 * math.sin(u * math.pi))
        out[at:at + len(c)] += c[:len(out) - at]
    return out


def reverse_swell(d=1.2, f0=300, f1=2400):
    t = t_(d)
    x = bp(noise(d), f0, f1) * (t / d) ** 2.2
    x += 0.25 * np.sin(2 * math.pi * np.cumsum(np.linspace(f1 / 4, f0 / 4, len(t))) / SR) * (t / d) ** 2
    return x


def whoosh(d=0.6, f=800):
    t = t_(d)
    x = bp(noise(d), f * 0.4, f * 2.5) * np.sin(math.pi * t / d) ** 2
    return x


def clink():
    return mixa(bell(2900, 0.6) * 0.5, bell(4300, 0.4) * 0.3)


def splash(d=0.7):
    t = t_(d)
    x = bp(noise(d), 300, 5000) * np.exp(-t * 5) * (1 - np.exp(-t * 80))
    x += 0.4 * lp(noise(d), 600) * np.exp(-t * 8)
    return x


def chuff(d=0.25):
    t = t_(d)
    return bp(noise(d), 200, 2500) * np.exp(-t * 14) * (1 - np.exp(-t * 200))


def whistle(d=1.1):
    t = t_(d)
    a = np.minimum(1, t / 0.08) * np.minimum(1, (d - t) / 0.2)
    x = sum(np.sin(2 * math.pi * f * t + 0.5 * np.sin(2 * math.pi * 5 * t)) for f in (740, 932, 1108))
    return (x / 3 + 0.15 * bp(noise(d), 600, 2000)) * a


def step():
    d = 0.12
    t = t_(d)
    return lp(noise(d), 900) * np.exp(-t * 40) + 0.5 * np.sin(2 * math.pi * 90 * t) * np.exp(-t * 50)


def thud(f=70, d=0.4):
    t = t_(d)
    return np.sin(2 * math.pi * f * t * (1 + 0.6 * np.exp(-t * 20))) * np.exp(-t * 12) + 0.3 * lp(noise(d), 400) * np.exp(-t * 20)


def fire(d=1.0):
    t = t_(d)
    x = bp(noise(d), 200, 3000) * 0.4 * np.sin(math.pi * t / d)
    for k in range(int(d * 35)):
        at = int(rng.uniform(0, d - 0.03) * SR)
        c = bp(noise(0.02), 1500, 8000) * np.exp(-t_(0.02) * 200)
        x[at:at + len(c)] += c * rng.uniform(0.3, 1.0)
    return x


def phone_ring(d=0.55):
    t = t_(d)
    hammer = (np.sin(2 * math.pi * 20 * t) > 0).astype(float)
    x = (np.sin(2 * math.pi * 1250 * t) + 0.6 * np.sin(2 * math.pi * 1680 * t)) * (0.6 + 0.4 * hammer)
    return x * np.minimum(1, t / 0.01) * np.minimum(1, (d - t) / 0.05)


def pickup():
    d = 0.15
    t = t_(d)
    return bp(noise(d), 800, 5000) * np.exp(-t * 50) + 0.6 * np.sin(2 * math.pi * 400 * t) * np.exp(-t * 60)


def squeak(d=0.35):
    t = t_(d)
    f = 1400 + 500 * np.sin(math.pi * t / d)
    return np.sin(2 * math.pi * np.cumsum(f) / SR) * np.sin(math.pi * t / d) * 0.5 + 0.2 * bp(noise(d), 2000, 6000) * np.sin(math.pi * t / d)


def wind(d):
    t = t_(d)
    x = bp(noise(d), 200, 1200)
    lfo = 0.6 + 0.4 * np.sin(2 * math.pi * 0.13 * t + 1) * np.sin(2 * math.pi * 0.07 * t)
    return x * lfo


def scrape(d=0.4):
    t = t_(d)
    return bp(noise(d), 600, 4000) * np.sin(math.pi * t / d) * (1 + 0.5 * np.sin(2 * math.pi * 40 * t))


def heartbeat():
    return mixa(thud(55, 0.25), 0.7 * np.pad(thud(50, 0.25), (int(0.22 * SR), 0)))


def glass_crack():
    d = 0.9
    t = t_(d)
    x = hp(noise(d), 3000) * np.exp(-t * 9)
    for f in (3900, 5200, 6800, 8100):
        x += 0.25 * np.sin(2 * math.pi * f * t) * np.exp(-t * rng.uniform(6, 14))
    x[:int(0.01 * SR)] *= 3
    return mixa(x, 0.6 * thud(120, 0.3))


def gear_grind(d):
    t = t_(d)
    x = np.zeros_like(t)
    for k in range(int(d * 18)):
        at = int(k / 18 * SR)
        c = tick(k % 3 == 0) * 0.5
        x[at:at + len(c)] += c[:len(x) - at]
    x += 0.35 * bp(noise(d), 80, 400) * (0.6 + 0.4 * np.sin(2 * math.pi * 3 * t))
    x += 0.3 * np.sin(2 * math.pi * 46 * t) * (0.5 + 0.5 * np.sin(2 * math.pi * 0.8 * t))
    return x


def curtain_swish(d=1.6):
    t = t_(d)
    return bp(noise(d), 150, 2000) * np.sin(math.pi * t / d) ** 1.5 * 0.8


def reverb(x, decay=1.6, mix=0.25):
    n = int(decay * SR)
    ir = rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 6.9 / decay)
    ir = lp(ir, 5000)
    y = signal.fftconvolve(x, ir)[:len(x)]
    y /= (np.abs(ir).sum() ** 0.5) * 6
    return x * (1 - mix) + y * mix


# ------------------------------------------------------------------------------------------------ the score
def score():
    m = np.zeros((N, 2))
    A, C, D, E, F, G, B = 57, 60, 62, 64, 65, 67, 59
    # chords per two-second bar (6/8 at one dotted-quarter a second): Am F C E  Am Dm E Am
    prog = [(A, [A, C, E]), (F - 12, [F, A, C]), (C - 12, [C, E, G]), (E - 12, [E, 68, B]),
            (A, [A, C, E]), (D - 12, [D, F, A]), (E - 12, [E, 68, B]), (A, [A, C, E])]
    melody = [76, 72, 69, 72, 76, 77, 76, 72, 69, 71, 72, 74, 76, 74, 72, 71, 69, 71, 72, 69, 68, 71, 76, 74]

    def section(t0, t1, level=1.0, box=True, padlvl=1.0, darker=0.0):
        bar = 2.0
        nb = int((t1 - t0) / bar)
        for b in range(nb):
            root, ch = prog[b % len(prog)]
            at = t0 + b * bar
            p = pad(midi(root - 12), bar + 1.2, 0.4 - 0.3 * darker) * 0.5 + pad(midi(ch[1] - 12), bar + 1.2, 0.3) * 0.3
            place(m, p, at - 0.3, 0.16 * padlvl * level, -0.2)
            place(m, pad(midi(ch[2] - 12), bar + 1.2, 0.3), at - 0.3, 0.05 * padlvl * level, 0.3)
            if box:
                # arpeggio in eighths (three per beat), melody note on each beat
                for k in range(6):
                    nte = ch[k % 3] + (12 if k in (2, 5) else 0)
                    place(m, musicbox(midi(nte), 1.2, 0.55), at + k / 3, 0.05 * level, 0.35 - 0.1 * k)
                for k in range(2):
                    nte = melody[(b * 2 + k) % len(melody)]
                    place(m, musicbox(midi(nte), 2.0, 1.0), at + k, 0.075 * level, -0.15)

    section(0.0, 20.0, 1.0)                                  # the wonder: the twins, the power
    section(20.0, 34.0, 0.85, darker=0.4)                    # the cost
    section(34.0, 44.0, 0.75, darker=0.7)                    # the rewinds pile up
    section(46.6, 56.0, 0.7, box=False, padlvl=1.1, darker=1)  # the roof: pad only, wind does the rest
    section(56.0, 63.9, 0.8, box=False, padlvl=1.0, darker=1)  # the hunger (kept under the 84 line)
    section(63.9, 80.0, 0.8, darker=0.5)                     # the choice
    section(80.0, 90.0, 0.9)                                 # the end card: the waltz returns
    # stings
    place(m, timpani(55, 3.0), 50.26, 0.5)                   # the slip
    place(m, bell(midi(45), 5.0), 50.26, 0.10)
    place(m, timpani(49, 3.0), 62.02, 0.55)                  # eighty-four
    place(m, bell(midi(40), 6.0), 62.02, 0.12)
    place(m, bell(midi(57), 5.0), END, 0.10)                 # the end card
    place(m, bell(midi(64), 5.0), END + 0.02, 0.07)
    m[:, 0] = reverb(m[:, 0], 2.2, 0.3)
    m[:, 1] = reverb(m[:, 1], 2.3, 0.3)
    # fade at the very end
    fe = int(1.5 * SR)
    m[-fe:] *= np.linspace(1, 0, fe)[:, None]
    return m


# ------------------------------------------------------------------------------------------------ the effects track
def effects():
    fx = np.zeros((N, 2))
    amb = np.zeros((N, 2))
    # the watch's tick under everything that is not the roof: one per second, soft
    for s in range(0, int(DUR)):
        if 46.0 <= s < 52.0:
            continue
        place(fx, tick(s % 2 == 0), s + 0.0, 0.05, 0.1)
    # curtain
    place(fx, curtain_swish(2.0), 0.3, 0.35)
    place(fx, curtain_swish(1.2), 44.45, 0.35)
    place(fx, curtain_swish(1.4), 45.62, 0.3)
    place(fx, curtain_swish(1.1), END, 0.35)
    # S04 the watch swings: louder ticks
    for s in (6.5, 7.5, 8.0):
        place(fx, tick(True), s, 0.14, 0.0)
    # rewinds: a ratchet backwards plus a reversed swell into the moment it lands
    import shots as SH
    for (r0, r1) in SH.REWINDS:
        d = r1 - r0
        spoken = any(w['s'] < r1 and w['e'] > r0 for w in TL['words'])
        place(fx, ratchet(d, 26), r0, 0.10 if spoken else 0.16, 0.2)
        place(fx, reverse_swell(d + 0.15, 300, 2600), r0 - 0.05, 0.07 if spoken else 0.10, -0.2)
        place(fx, bell(1760, 1.2), r1, 0.035)
    # S06 cup: tip clink, splash; rewind
    place(fx, clink(), 13.90, 0.18, -0.2)
    place(fx, splash(), 14.30, 0.20, 0.2)
    # S07 train: whistle, chuffs, footsteps
    place(fx, whistle(1.0), 17.15, 0.10, -0.4)
    for k in range(10):
        place(fx, chuff(), 17.2 + k * 0.14, 0.12, -0.3)
    for k in range(7):
        place(fx, step(), 17.3 + k * 0.18, 0.12, 0.4)
    for k in range(10):
        place(fx, chuff(), 20.0 + k * 0.14, 0.10, -0.3)
    place(amb, lp(noise(3.6), 800) * 0.5, 17.13, 0.08)
    # S08 the age window clacks
    for a in (21.42, 22.07, 22.72):
        place(fx, mixa(tick(False) * 2, thud(400, 0.06) * 0.5), a + 0.02, 0.07)
    # S09 the flown cloths: whooshes
    for at, d in ((25.15, 0.5), (26.20, 0.3), (26.55, 0.3), (26.90, 0.3)):
        place(fx, whoosh(d, 600), at - 0.1, 0.14)
    # S11 fall: thuds down the stairs
    for k in range(4):
        place(fx, thud(80 - k * 5, 0.3), 34.55 + k * 0.17, 0.16)
    # S12 fire
    place(fx, fire(0.8), 36.3, 0.18, 0.3)
    # S13 phone
    place(fx, phone_ring(0.5), 37.22, 0.07, -0.1)
    place(fx, pickup(), 37.75, 0.12)
    # S14 lipstick squeaks, one per bundle
    for at in (41.33, 41.85, 42.40, 42.95, 43.45, 43.95):
        place(fx, squeak(0.25), at + 0.25, 0.05, -0.3)
    # the roof: wind and a distant city
    place(amb, wind(18.0), 45.9, 0.06)
    place(amb, wind(26.0), 54.0, 0.03)
    place(fx, scrape(0.35), 50.20, 0.16, 0.3)
    # heartbeat under "ten seconds is all Bea needs" and the hunger
    for k in range(6):
        place(fx, heartbeat(), 50.9 + k * 0.92, 0.25)
    # S18-S19 the hunger: grinding gears, the age rolling
    place(fx, gear_grind(4.2), 55.6, 0.10)
    place(fx, ratchet(1.9, 40), 59.9, 0.10)
    # S20a the catch
    place(fx, thud(110, 0.25), 64.90, 0.18)
    # S20b morning: a faint bird? keep it warm: a soft bell
    place(fx, bell(1320, 2.0), 66.0, 0.03)
    # S21 the break
    place(fx, glass_crack(), 69.37, 0.30)
    place(fx, thud(60, 0.5), 69.37, 0.3)
    # S22 the grip on the rail
    place(fx, mixa(thud(220, 0.12), bell(880, 0.6) * 0.4), 73.50, 0.16)
    # S23 the second hand: loud ticks
    for s in (75.0, 76.0, 77.0):
        place(fx, tick(True), s, 0.16)
    # end card: ticking on, slightly louder
    for s in range(int(END) + 1, 90):
        place(fx, tick(s % 2 == 0), s, 0.09)
    fx[:, 0] = reverb(fx[:, 0], 1.0, 0.15)
    fx[:, 1] = reverb(fx[:, 1], 1.1, 0.15)
    return fx + amb


# ------------------------------------------------------------------------------------------------ mix and master
def lufs(x):
    import pyloudnorm as pyln
    return pyln.Meter(SR).integrated_loudness(x)


def true_peak_db(x):
    up = signal.resample_poly(x, 4, 1, axis=0)
    return 20 * np.log10(np.abs(up).max() + 1e-12)


def decay_max(x, a):
    """env[i] = max(x[i], a * env[i-1]) for x >= 0, vectorised: log env[i] = i log a + cummax(log x[j] - j log a)."""
    la = math.log(a)
    out = np.empty_like(x)
    B = 200000                                   # blocks keep the exponents small
    carry = 0.0
    for i0 in range(0, len(x), B):
        xb = np.maximum(x[i0:i0 + B], 1e-12)
        j = np.arange(len(xb), dtype=np.float64)
        v = np.log(xb) - j * la
        v[0] = max(v[0], math.log(max(carry * a, 1e-12)))
        env = np.exp(np.maximum.accumulate(v) + j * la)
        out[i0:i0 + B] = env
        carry = env[-1]
    return out


def limiter(x, ceiling_db=-1.6, look=0.004, release=0.08):
    """Look-ahead peak limiter on the 4x-oversampled signal, so true peaks stay under the ceiling."""
    c = 10 ** (ceiling_db / 20)
    up = signal.resample_poly(x, 4, 1, axis=0)
    pk = np.abs(up).max(1)
    need_db = np.maximum(0.0, 20 * np.log10(np.maximum(pk, 1e-9) / c))      # dB of reduction needed
    from scipy.ndimage import maximum_filter1d
    w = int(look * SR * 4)
    need_db = maximum_filter1d(need_db, size=2 * w + 1)                       # look-ahead (both sides)
    gr = decay_max(need_db, math.exp(-1 / (release * SR * 4)))
    g = 10 ** (-gr / 20)
    y = up * g[:, None]
    return signal.resample_poly(y, 1, 4, axis=0)


def duck(bed, voice, depth_db=6.0, att=0.012, rel=0.23):
    """Sidechain: a 30 ms RMS of the voice, rising fast (att) and falling slowly (rel), sets the bed's dip."""
    win = int(0.03 * SR)
    rms = np.sqrt(np.convolve(voice ** 2, np.ones(win) / win, mode='same'))
    # fast attack: a short look-ahead max; slow release: decaying max
    from scipy.ndimage import maximum_filter1d
    e = maximum_filter1d(rms, size=int(att * SR) * 2 + 1)
    e = decay_max(e, math.exp(-1 / (rel * SR)))
    lvl = np.clip(e / (np.percentile(e[e > 1e-6], 90) + 1e-9), 0, 1)
    g = 10 ** (-depth_db * lvl / 20)
    return bed * g[:, None]


def main():
    voice, sr = sf.read(str(BUILD / 'voice.wav'))
    assert sr == SR
    voice = voice[:N]
    voice = hp(voice, 80)
    v2 = np.stack([voice, voice], 1)
    mus = score()
    fx = effects()
    # levels: voice -> -17 LUFS, music bed ~16 dB under it, effects ~10 dB under, then duck the bed under speech
    import pyloudnorm as pyln
    meter = pyln.Meter(SR)
    lv = meter.integrated_loudness(v2)
    v2 *= 10 ** ((-17.0 - lv) / 20)
    lm = meter.integrated_loudness(mus)
    mus *= 10 ** ((-31.5 - lm) / 20)
    lf = meter.integrated_loudness(fx)
    fx *= 10 ** ((-28.0 - lf) / 20)
    mus = duck(mus, v2[:, 0], 6.0)
    fx_d = duck(fx, v2[:, 0], 3.0)
    mix = v2 + mus + fx_d
    sf.write(str(BUILD / 'stem_voice.wav'), v2, SR, subtype='FLOAT')
    sf.write(str(BUILD / 'stem_music.wav'), mus, SR, subtype='FLOAT')
    sf.write(str(BUILD / 'stem_fx.wav'), fx_d, SR, subtype='FLOAT')
    # master: gain to -14 LUFS, limit true peaks, re-measure and trim
    out = mix
    for _ in range(3):
        g = -14.0 - meter.integrated_loudness(out)
        out = limiter(out * 10 ** (g / 20), -1.6)
    final_l = meter.integrated_loudness(out)
    tp = true_peak_db(out)
    sf.write(str(BUILD / 'master.wav'), out.astype(np.float32), SR, subtype='FLOAT')
    rep = {'voice_lufs_premaster': round(lv, 2), 'music_under_voice_db': 14.5, 'fx_under_voice_db': 11.0,
           'master_lufs_i': round(final_l, 2), 'master_true_peak_dbtp': round(tp, 2)}
    json.dump(rep, open(BUILD / 'audio_master.json', 'w'), indent=1)
    print(rep)


if __name__ == '__main__':
    main()
