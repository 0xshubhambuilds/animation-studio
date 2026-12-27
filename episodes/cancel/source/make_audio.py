"""Sound for Cancel: an original synthesized score, synthesized effects cued to the picture, a few starter-library
clips, ducking under the voice, and the master at -14 LUFS integrated with true peak at or under -1.5 dBTP.

python make_audio.py
Reads  ../../../studio/public/cancel/voice.wav (place_voice.py) and ../../../studio/library/sfx (4 clips)
Writes build/ (stems: voice, music, sfx, mix_master.wav 48 kHz 24-bit), sfx_events.json, audio_report.json
Everything is seeded and deterministic. No samples were downloaded; no ElevenLabs credits were used.
"""
import json, pathlib, subprocess
import numpy as np
import soundfile as sf
import pyloudnorm as pyln
from scipy import signal

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE / 'build'
OUT.mkdir(exist_ok=True)
FF = '/root/.cache/cancel/tools/bin/ffmpeg'
SR = 48000
DUR = 90.0
N = int(SR * DUR)
FPS = 30
rng = np.random.default_rng(20261227)


def T(n):
    return np.arange(n) / SR


# Butterworth filters in second-order sections (stable even at a few Hz at 48 kHz)
def lp(x, hz, order=2):
    return signal.sosfilt(signal.butter(order, min(hz, SR * 0.45) / (SR / 2), 'low', output='sos'), x, axis=0)


def hp(x, hz, order=2):
    return signal.sosfilt(signal.butter(order, hz / (SR / 2), 'high', output='sos'), x, axis=0)


def bp(x, lo, hi, order=2):
    return signal.sosfilt(signal.butter(order, [lo / (SR / 2), min(hi, SR * 0.45) / (SR / 2)], 'band', output='sos'), x, axis=0)


def env_ad(n, a, d, curve=1.0):
    t = T(n)
    e = np.minimum(1, t / max(a, 1e-4)) * np.exp(-np.maximum(0, t - a) / max(d, 1e-4)) ** curve
    return e


def fade(x, a=0.005, b=0.02):
    x = x.copy()
    na, nb = int(a * SR), int(b * SR)
    if na:
        x[:na] *= np.linspace(0, 1, na)
    if nb:
        x[-nb:] *= np.linspace(1, 0, nb)
    return x


def norm(x, peak=1.0):
    m = np.abs(x).max()
    return x * (peak / m) if m > 0 else x


def mixa(*xs):
    """sum mono arrays of different lengths (zero-padded to the longest)"""
    n = max(len(x) for x in xs)
    out = np.zeros(n)
    for x in xs:
        out[: len(x)] += x
    return out


def pan(x, p):
    """mono -> stereo with constant-power pan p in -1..1"""
    a = (p + 1) * np.pi / 4
    return np.stack([x * np.cos(a), x * np.sin(a)], 1)


def noise(n):
    return rng.standard_normal(n)


def reverb_ir(rt60=1.6, pre=0.012, damp=5000, seed=1):
    r = np.random.default_rng(seed)
    n = int(rt60 * SR)
    t = T(n)
    irs = []
    for ch in range(2):
        e = r.standard_normal(n) * np.exp(-6.9 * t / rt60)
        e = lp(e, damp) * 0.6 + lp(e, damp * 0.4) * 0.4
        e = np.concatenate([np.zeros(int(pre * SR)), e])
        irs.append(e / np.sqrt(np.sum(e ** 2)))
    return np.stack(irs, 1)


def conv_st(x, ir, wet=0.25):
    """x stereo (n,2) -> x + wet reverb"""
    y = np.stack([signal.fftconvolve(x[:, c], ir[:, c])[: len(x)] for c in range(2)], 1)
    return x * (1 - wet * 0.3) + y * wet


# ------------------------------------------------------------------ instruments
def saw(f, n, k=14):
    t = T(n)
    out = np.zeros(n)
    for h in range(1, k + 1):
        if f * h > 9000:
            break
        out += np.sin(2 * np.pi * f * h * t) / h
    return out


def pluck(f, dur=0.5, bright=0.35, n=None):
    n = n or int(dur * SR)
    t = T(n)
    x = np.sin(2 * np.pi * f * t) + bright * np.sin(2 * np.pi * f * 4 * t) * np.exp(-t / 0.05) + 0.18 * np.sin(2 * np.pi * f * 2 * t) * np.exp(-t / 0.12)
    return fade(x * env_ad(n, 0.002, dur * 0.42), 0.0, 0.01)


def bell(f, dur=1.6, amp=1.0):
    n = int(dur * SR)
    t = T(n)
    parts = [(1, 1, dur * 0.5), (2.76, 0.4, dur * 0.18), (5.4, 0.2, dur * 0.08), (8.9, 0.08, dur * 0.04)]
    x = sum(a * np.sin(2 * np.pi * f * m * t) * np.exp(-t / d) for m, a, d in parts)
    return fade(amp * x * np.minimum(1, t / 0.003), 0, 0.02)


def pad_chord(freqs, dur, cutoff=2200, att=0.5, rel=0.8):
    n = int((dur + rel) * SR)
    out = np.zeros(n)
    for f in freqs:
        for det in (-0.07, 0.0, 0.06):
            out += saw(f * 2 ** (det / 12), n, 10)
    out = lp(out, cutoff)
    t = T(n)
    e = np.minimum(1, t / att) * np.where(t < dur, 1, np.exp(-(t - dur) / (rel * 0.4)))
    return out * e / len(freqs)


def kick(amp=1.0):
    n = int(0.42 * SR)
    t = T(n)
    f = 46 + 90 * np.exp(-t / 0.035)
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) * np.exp(-t / 0.16) + 0.25 * noise(n) * np.exp(-t / 0.004)
    return amp * fade(x, 0, 0.02)


def snap(amp=1.0):
    n = int(0.16 * SR)
    x = bp(noise(n), 1200, 5200) * env_ad(n, 0.001, 0.035)
    return amp * x


def hat(amp=1.0, d=0.03):
    n = int(0.09 * SR)
    return amp * hp(noise(n), 7000) * env_ad(n, 0.0005, d)


def sub_boom(amp=1.0, dur=1.4, f0=52):
    n = int(dur * SR)
    t = T(n)
    f = f0 + 30 * np.exp(-t / 0.08)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / (dur * 0.35)) + 0.4 * lp(noise(n), 900) * np.exp(-t / 0.07)
    return amp * fade(x, 0, 0.05)


def riser(dur, f0=200, f1=2400, amp=1.0):
    n = int(dur * SR)
    t = T(n)
    u = t / dur
    x = np.zeros(n)
    # swept band of noise, built in short blocks
    blk = 2048
    nz = noise(n)
    for i in range(0, n, blk):
        c = f0 * (f1 / f0) ** (i / n)
        seg = nz[max(0, i - 512): i + blk]
        y = bp(seg, c * 0.7, c * 1.4)
        x[i: i + blk] = y[-len(x[i: i + blk]):]
    tone = np.sin(2 * np.pi * np.cumsum(f0 * 0.5 * (f1 / f0) ** u) / SR) * 0.25
    return amp * fade((x * 1.3 + tone) * u ** 2.2, 0.01, 0.01)


# notes
def hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


NOTE = {'C': 0, 'C#': 1, 'D': 2, 'D#': 3, 'E': 4, 'F': 5, 'F#': 6, 'G': 7, 'G#': 8, 'A': 9, 'A#': 10, 'B': 11}


def nm(s):
    name, octv = s[:-1], int(s[-1])
    return hz(12 * (octv + 1) + NOTE[name])


# ------------------------------------------------------------------ the score (112 bpm)
BPM = 112
BEAT = 60 / BPM
BAR = 4 * BEAT


def add(buf, x, at, gain=1.0, p=0.0):
    i = int(round(at * SR))
    if i >= len(buf):
        return
    if x.ndim == 1:
        x = pan(x, p)
    j = min(len(buf), i + len(x))
    buf[i:j] += gain * x[: j - i]


music = np.zeros((N, 2))
pads = np.zeros((N, 2))
CH = {
    'D': ['D3', 'F#3', 'A3'], 'A': ['C#3', 'E3', 'A3'], 'Bm': ['B2', 'D3', 'F#3'], 'G': ['B2', 'D3', 'G3'],
    'Em': ['B2', 'E3', 'G3'], 'F#': ['C#3', 'F#3', 'A#3'], 'Dadd9': ['D3', 'F#3', 'A3', 'E4'],
}
ROOT_ = {'D': 'D2', 'A': 'A1', 'Bm': 'B1', 'G': 'G1', 'Em': 'E2', 'F#': 'F#1', 'Dadd9': 'D2'}


def section(t0, t1, prog, style):
    k = 0
    t = t0
    while t < t1 - 0.05:
        ch = prog[k % len(prog)]
        dur = min(BAR, t1 - t)
        fs = [nm(x) for x in CH[ch]]
        cut = {'bright': 2600, 'tense': 1500, 'night': 1100, 'outro': 2200}[style]
        add(pads, np.stack([pad_chord(fs, dur, cut), pad_chord([f * 1.002 for f in fs], dur, cut)], 1), t, {'bright': 0.16, 'tense': 0.15, 'night': 0.17, 'outro': 0.18}[style])
        root = nm(ROOT_[ch])
        if style == 'bright':
            # bouncing bass on 1 and 3, a marimba arpeggio in eighths, kick 1/3, snap 2/4, shaker eighths
            for b in range(4):
                tb = t + b * BEAT
                if tb >= t1:
                    break
                if b in (0, 2):
                    add(music, np.tanh(1.5 * pluck(root, 0.45, 0.05)), tb, 0.55)
                    add(music, kick(), tb, 0.5)
                else:
                    add(music, snap(), tb, 0.22, 0.15)
            arp = [0, 1, 2, 1, 0, 2, 1, 2]
            for e in range(8):
                te = t + e * BEAT / 2
                if te >= t1:
                    break
                f = fs[arp[e]] * 4
                add(music, pluck(f, 0.32, 0.3), te, 0.2, -0.3 + 0.6 * (e % 2))
                add(music, hat(1, 0.02), te + 0.004, 0.08, 0.4)
        elif style == 'tense':
            for e in range(8):
                te = t + e * BEAT / 2
                if te >= t1:
                    break
                add(music, np.tanh(2.2 * pluck(root, 0.24, 0.02)), te, 0.42)
                add(music, hat(1, 0.015), te, 0.05 + 0.03 * (e % 2), 0.35)
            add(music, kick(0.9), t, 0.45)
            if t + 2 * BEAT < t1:
                add(music, snap(0.8), t + 2 * BEAT, 0.16, -0.2)
            # a high bell motif every other bar
            if k % 2 == 0:
                for j, m in enumerate([fs[2] * 4, fs[1] * 4, fs[0] * 4]):
                    if t + j * BEAT * 0.75 < t1:
                        add(music, bell(m, 1.2, 0.5), t + j * BEAT * 0.75, 0.07, 0.3)
        elif style == 'night':
            for e in range(8):
                te = t + e * BEAT / 2
                if te >= t1:
                    break
                add(music, np.tanh(2.5 * pluck(root, 0.22, 0.01)), te, 0.4)
            for s16 in range(16):
                ts = t + s16 * BEAT / 4
                if ts >= t1 or ts < 52.0:
                    continue
                add(music, hat(1, 0.012), ts, 0.035 + 0.025 * (s16 % 4 == 2), 0.45)
            # heartbeat kick: lub-dub on beat 1
            if t >= 45.5:
                add(music, kick(0.9), t, 0.42)
                add(music, kick(0.6), t + BEAT * 0.42, 0.3)
        elif style == 'outro':
            for b in range(4):
                tb = t + b * BEAT
                if tb >= t1:
                    break
                if b in (0, 2):
                    add(music, kick(0.8), tb, 0.38)
                    add(music, np.tanh(1.5 * pluck(root, 0.5, 0.05)), tb, 0.5)
                else:
                    add(music, snap(), tb, 0.16, 0.15)
            for e, j in enumerate([2, 1, 0, 1, 2, 1, 0, 2]):
                te = t + e * BEAT / 2
                if te < t1:
                    add(music, pluck(fs[j] * 4, 0.34, 0.28), te, 0.17, -0.3 + 0.6 * (e % 2))
        t += BAR
        k += 1


section(0.0, 23.0, ['D', 'A', 'Bm', 'G'], 'bright')
section(23.0, 42.6, ['Bm', 'G', 'Em', 'F#'], 'tense')
section(42.6, 69.6, ['Bm', 'G', 'D', 'F#'], 'night')
section(77.5, 88.2, ['Bm', 'G', 'D', 'A'], 'outro')
# drones, risers, hits and the final chord
dr = np.stack([lp(saw(nm('B1'), int(8.4 * SR), 6), 400), lp(saw(nm('B1') * 1.003, int(8.4 * SR), 6), 400)], 1)
dr *= np.minimum(1, T(len(dr)) / 1.5)[:, None] * np.where(T(len(dr)) > 7.6, np.exp(-(T(len(dr)) - 7.6) / 0.15), 1)[:, None]
add(music, dr, 69.4, 0.32)
for i, tb in enumerate(np.cumsum([0.95, 0.85, 0.75, 0.66, 0.58, 0.5, 0.44, 0.4, 0.36, 0.33, 0.3, 0.28])):
    if 70.6 + tb < 77.2:
        add(music, kick(0.8), 70.6 + tb, 0.32 + i * 0.015)
add(music, riser(6.2, 160, 3200), 71.1, 0.22)
add(music, riser(2.0, 300, 2600), 61.4, 0.1)
add(music, riser(1.6, 400, 4000), 21.4, 0.12)
add(music, riser(1.3, 400, 3600), 41.3, 0.1)
fin = pad_chord([nm(x) for x in CH['Dadd9']], 1.8, 2400, 0.05, 1.6)
add(pads, np.stack([fin, fin], 1), 88.2, 0.2)
add(music, bell(nm('A5'), 2.0, 0.6), 88.2, 0.12, -0.2)
add(music, bell(nm('D6'), 2.0, 0.6), 88.45, 0.1, 0.2)
IR_M = reverb_ir(1.9, 0.02, 4500, 3)
music = music + conv_st(pads, IR_M, 0.45)
music = conv_st(music, reverb_ir(1.2, 0.01, 6000, 4), 0.12)
# act levels: the outro is the only part with no voice, so it sits higher
tm = T(N)
lvl = np.interp(tm, [0, 22.6, 23.4, 42.4, 43.0, 69.4, 70.0, 77.3, 77.5, 88.0, 89.6, 90.0], [1.0, 1.0, 0.9, 0.9, 1.0, 1.0, 0.85, 0.95, 1.45, 1.45, 0.25, 0.0])
music *= lvl[:, None]

# ------------------------------------------------------------------ sound effects (synthesized)
def whoosh(dur=0.6, up=True, lo=300, hi=3500, amp=1.0):
    n = int(dur * SR)
    t = T(n)
    u = t / dur
    nz = noise(n)
    blk = 1024
    x = np.zeros(n)
    for i in range(0, n, blk):
        k = i / n
        c = lo * (hi / lo) ** (k if up else 1 - k)
        seg = nz[max(0, i - 256): i + blk]
        x[i: i + blk] = bp(seg, c * 0.6, c * 1.6)[-len(x[i: i + blk]):]
    e = np.sin(np.pi * np.clip(u, 0, 1)) ** 1.5
    return amp * fade(x * e, 0.003, 0.01)


def beep():
    parts = []
    for f, d in [(1760, 0.075), (0, 0.03), (2349, 0.11)]:
        n = int(d * SR)
        t = T(n)
        if f == 0:
            parts.append(np.zeros(n))
        else:
            x = np.sin(2 * np.pi * f * t) + 0.14 * np.sin(2 * np.pi * 3 * f * t)
            parts.append(fade(x, 0.003, 0.008))
    tick = np.zeros(int(0.03 * SR))
    tt = T(len(tick))
    tick += np.sin(2 * np.pi * 320 * tt) * np.exp(-tt / 0.006)
    out = np.concatenate([tick * 0.8, np.concatenate(parts)])
    return out


def thud(amp=1.0, f0=58):
    n = int(0.6 * SR)
    t = T(n)
    f = f0 + 50 * np.exp(-t / 0.03)
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.12) + 0.5 * lp(noise(n), 1200) * np.exp(-t / 0.03)
    return amp * fade(x, 0, 0.03)


def crack(amp=1.0):
    n = int(0.45 * SR)
    x = np.zeros(n)
    for k in range(7):
        i = int(rng.uniform(0, 0.25) * SR)
        m = int(0.03 * SR)
        x[i: i + m] += hp(noise(m), 900) * np.exp(-T(m) / 0.006) * rng.uniform(0.4, 1)
    return amp * lp(x, 7000)


def crackle(dur, rate=40, amp=1.0, lo=2000, hi=7000):
    n = int(dur * SR)
    x = np.zeros(n)
    for _ in range(int(dur * rate)):
        i = int(rng.uniform(0, dur - 0.02) * SR)
        m = int(rng.uniform(0.002, 0.012) * SR)
        x[i: i + m] += noise(m) * np.exp(-T(m) / 0.003) * rng.uniform(0.2, 1)
    return amp * bp(x, lo, hi)


def buzz(dur, f=120, amp=1.0, gate_rate=0.0):
    n = int(dur * SR)
    t = T(n)
    x = np.sign(np.sin(2 * np.pi * f * t)) * 0.4 + np.sin(2 * np.pi * 2 * f * t) * 0.3 + 0.2 * noise(n)
    x = lp(x, 3000)
    if gate_rate:
        g = (rng.random(int(dur * gate_rate) + 1) > 0.35).astype(float)
        x *= np.repeat(g, int(SR / gate_rate) + 1)[:n]
    return amp * fade(x, 0.005, 0.02)


def shimmer(dur=1.0, amp=1.0, lo=3500, hi=9000, count=18):
    n = int(dur * SR)
    x = np.zeros(n)
    for k in range(count):
        f = rng.uniform(lo, hi)
        st = rng.uniform(0, dur * 0.6)
        b = bell(f, 0.5, rng.uniform(0.3, 1))
        i = int(st * SR)
        j = min(n, i + len(b))
        x[i:j] += b[: j - i]
    return amp * x


def glint(amp=1.0):
    n = int(0.9 * SR)
    t = T(n)
    x = sum(np.sin(2 * np.pi * f * t) * np.exp(-t / d) for f, d in [(3150, 0.3), (4720, 0.22), (6230, 0.16), (8100, 0.1)])
    return amp * fade(x * np.minimum(1, t / 0.002), 0, 0.02)


def rustle(dur, amp=1.0):
    n = int(dur * SR)
    x = crackle(dur, 140, 1, 1500, 9000) + 0.3 * bp(noise(n), 2000, 8000)
    return amp * x * env_ad(n, 0.01, dur * 0.4)


def popper(amp=1.0):
    n = int(0.08 * SR)
    x = lp(noise(n), 4000) * np.exp(-T(n) / 0.008) + 0.5 * np.sin(2 * np.pi * 180 * T(n)) * np.exp(-T(n) / 0.02)
    return amp * x


def creak(dur, amp=1.0, f0=190):
    n = int(dur * SR)
    t = T(n)
    f = f0 * (1 + 0.15 * np.sin(2 * np.pi * 1.3 * t) + 0.05 * np.sin(2 * np.pi * 7 * t))
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR)
    pulses = (np.sin(2 * np.pi * 38 * t) > 0.6).astype(float)
    x = bp(tone * pulses + 0.3 * noise(n) * pulses, 300, 2400)
    return amp * fade(x, 0.02, 0.05)


def engine(dur, amp=1.0, f0=42, speed=None):
    n = int(dur * SR)
    t = T(n)
    sp = np.ones(n) if speed is None else speed
    f = f0 * (0.85 + 0.5 * sp)
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) + 0.5 * np.sin(2 * ph) + 0.3 * np.sin(3 * ph + 0.3) + 0.6 * lp(noise(n), 300)
    return amp * fade(lp(x, 1500) * (0.5 + 0.5 * sp), 0.2, 0.3)


def hiss(dur, amp=1.0, lo=2500, d=0.18):
    n = int(dur * SR)
    return amp * bp(noise(n), lo, 9000) * env_ad(n, 0.004, d)


def chime_notes(notes, gap=0.12, amp=1.0, dur=1.2):
    out = np.zeros(int((gap * len(notes) + dur) * SR))
    for k, m in enumerate(notes):
        b = bell(nm(m), dur, 1)
        i = int(k * gap * SR)
        out[i: i + len(b)] += b
    return amp * out


def swell(dur=1.6, amp=1.0, f=55):
    n = int(dur * SR)
    t = T(n)
    u = t / dur
    x = (lp(noise(n), 600) * 0.7 + np.sin(2 * np.pi * f * t) * 0.6 + np.sin(2 * np.pi * f * 1.5 * t) * 0.25) * u ** 2.5
    return amp * fade(x, 0.01, 0.06)


def step(amp=1.0, soft=False):
    n = int(0.16 * SR)
    t = T(n)
    x = np.sin(2 * np.pi * (70 if soft else 95) * t) * np.exp(-t / 0.035) + (0.25 if soft else 0.5) * bp(noise(n), 400, 3000) * np.exp(-t / 0.02)
    return amp * x


def heartbeat(amp=1.0):
    a = thud(1, 50)[: int(0.3 * SR)]
    b = thud(0.65, 46)[: int(0.3 * SR)]
    out = np.zeros(int(0.75 * SR))
    out[: len(a)] += a
    i = int(0.24 * SR)
    out[i: i + len(b)] += b
    return amp * lp(out, 500)


def horn(dur=0.9, amp=1.0):
    n = int(dur * SR)
    t = T(n)
    x = sum(np.sign(np.sin(2 * np.pi * f * t)) * 0.5 + np.sin(2 * np.pi * f * t) for f in (nm('A3'), nm('C#4')))
    return amp * fade(lp(x, 1800) * np.minimum(1, t / 0.03), 0.01, 0.12)


def squeal(dur=1.6, amp=1.0):
    n = int(dur * SR)
    t = T(n)
    f = 2900 + 120 * np.sin(2 * np.pi * 6 * t) - 300 * t / dur
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.6 + 0.3 * bp(noise(n), 2500, 4500)
    return amp * fade(x * env_ad(n, 0.08, dur * 0.6), 0.02, 0.1)


def load_lib(name):
    p = ROOT / 'studio' / 'library' / 'sfx' / name
    raw = subprocess.run([FF, '-v', 'error', '-i', str(p), '-ar', str(SR), '-ac', '2', '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).reshape(-1, 2).astype(np.float64)
    return x / (np.abs(x).max() + 1e-9)


# ambiences (stereo, decorrelated)
def amb(dur, kind):
    n = int(dur * SR)
    t = T(n)
    L, R = noise(n), noise(n)
    if kind == 'city':  # daytime plaza: soft traffic wash, air, a few birds
        x = np.stack([lp(L, 500) * 0.8 + bp(L, 800, 3000) * 0.08, lp(R, 500) * 0.8 + bp(R, 800, 3000) * 0.08], 1)
        for k in range(int(dur * 1.2)):
            st = rng.uniform(0, dur - 0.5)
            f0 = rng.uniform(2800, 4200)
            m = int(0.09 * SR)
            tt = T(m)
            chirp = np.sin(2 * np.pi * np.cumsum(f0 + 900 * np.sin(2 * np.pi * 14 * tt)) / SR) * np.sin(np.pi * tt / 0.09)
            i = int(st * SR)
            p = rng.uniform(-0.8, 0.8)
            x[i: i + m] += pan(chirp * 0.12, p)
        return x
    if kind == 'concourse':
        x = np.stack([lp(L, 900) * 0.6 + bp(L, 300, 2500) * 0.2, lp(R, 900) * 0.6 + bp(R, 300, 2500) * 0.2], 1)
        x *= (0.85 + 0.15 * np.sin(2 * np.pi * 0.21 * t))[:, None]
        return x
    if kind == 'underpass':
        hum = 0.12 * (np.sin(2 * np.pi * 120 * t) + 0.5 * np.sin(2 * np.pi * 240 * t) + 0.25 * np.sin(2 * np.pi * 360 * t))
        x = np.stack([lp(L, 350) * 0.5 + hum, lp(R, 350) * 0.5 + hum * 0.9], 1)
        for k in range(int(dur * 0.8)):
            b = bell(rng.uniform(1300, 2100), 0.4, 0.25)
            add_local(x, pan(b, rng.uniform(-0.7, 0.7)), rng.uniform(0, dur - 0.5))
        return x
    if kind == 'night':
        g = 0.7 + 0.3 * np.sin(2 * np.pi * 0.09 * t + 1)
        x = np.stack([lp(L, 420) * g + bp(L, 500, 1800) * 0.05, lp(R, 420) * g + bp(R, 500, 1800) * 0.05], 1)
        return x
    raise KeyError(kind)


def add_local(buf, x, at):
    i = int(at * SR)
    j = min(len(buf), i + len(x))
    buf[i:j] += x[: j - i]


sfx = np.zeros((N, 2))
events = []


def ev(frame, x, gain_db, p=0.0, name='', align='start'):
    """place a clip at a frame. align 'peak' puts the loudest point on the frame."""
    if x.ndim == 1:
        x = pan(norm(x), p)
    else:
        x = norm(x)
    at = frame / FPS
    if align == 'peak':
        at -= np.argmax(np.abs(x).sum(1)) / SR
    g = 10 ** (gain_db / 20)
    add(sfx, x, max(0.0, at), g)
    events.append({'frame': frame, 't': round(frame / FPS, 3), 'name': name, 'gain_db': gain_db, 'pan': p, 'align': align})


def amb_ev(f0, f1, kind, gain_db, name):
    d = (f1 - f0) / FPS
    x = amb(d + 0.6, kind)
    x = norm(x)
    n = len(x)
    e = np.ones(n)
    a = int(0.25 * SR)
    e[:a] = np.linspace(0, 1, a)
    e[-int(0.5 * SR):] = np.linspace(1, 0, int(0.5 * SR))
    add(sfx, x * e[:, None], f0 / FPS, 10 ** (gain_db / 20))
    events.append({'frame': f0, 'to_frame': f1, 't': round(f0 / FPS, 3), 'name': name, 'gain_db': gain_db, 'kind': 'ambience'})


LAUGH = load_lib('laugh-7d80a59f.mp3')
DIZZY = load_lib('dizzy-46ba6f40.mp3')
GASP = load_lib('gasp-372b408b.mp3')
PDOWN = load_lib('power_down-46ef6bed.mp3')

# ambiences per place
amb_ev(36, 152, 'concourse', -30, 'concourse air')
amb_ev(150, 690, 'city', -29, 'plaza / street day')
amb_ev(690, 1066, 'city', -30, 'city day (tense)')
amb_ev(1065, 1276, 'underpass', -29, 'underpass hum and drips')
amb_ev(1275, 2330, 'night', -28, 'night station wind')

# S01 card
ev(1, whoosh(0.5, True, 500, 5000), -14, -0.3, 'card flip whoosh')
ev(14, shimmer(1.0, 1, 4000, 9000, 14), -20, 0.25, 'card shine sparkle')
ev(16, chime_notes(['D6', 'A6'], 0.09, 1, 1.0), -21, 0.1, 'card chime')
# S02
ev(48, whoosh(0.35, True, 800, 4000), -24, -0.4, 'card raised swish')
ev(84, mixa(sub_boom(1, 0.8, 60) * 0.6, whoosh(0.5, False, 300, 2000) * 0.4), -26, 0, 'cancel pulse (low)')
ev(93, buzz(0.32, 120, 1, 30), -27, -0.6, 'poster power-off bzzt')
# S03 landing and the tap
ev(160, whoosh(0.55, False, 300, 3000), -16, 0.2, 'hero dive whoosh', 'peak')
ev(160, thud(1, 55), -10, 0.1, 'superhero landing thud')
ev(161, crack(1), -18, 0.1, 'paving crack')
ev(162, crackle(2.2, 30, 1), -27, 0.15, 'power crackle')
ev(166, GASP, -24, -0.5, 'crowd gasp (library)')
ev(190, beep(), -20, 0.05, 'CARD BEEP (the tap)')
ev(196, PDOWN, -29, 0.1, 'power down (library)')
# S04
ev(242, shimmer(1.4, 1, 4500, 9000, 16), -31, 0.0, 'power motes leaving')
# S05 party trick
ev(387, popper(1), -15, 0.0, 'confetti popper (after "trick:")')
ev(388, rustle(1.2), -25, 0.0, 'confetti rustle')
ev(389, LAUGH, -24, 0.3, 'kids cheer/laugh (library)')
# S06 strongman
ev(422, creak(1.7, 1, 180), -31, 0.1, 'chair creak (no lift)')
ev(462, creak(0.4, 1, 240), -28, 0.1, 'chair creak (big pull)')
ev(481, thud(1, 60), -12, -0.1, 'strongman falls on his bottom')
ev(484, DIZZY, -21, -0.1, 'dizzy (library)')
ev(486, LAUGH, -19, 0.4, 'kids laugh (library)')
# S07 flyer and bus
ev(532, whoosh(0.4, True, 400, 3000), -21, 0.0, 'jump attempt swish')
ev(550, step(1), -16, 0.0, 'lands flat')
spd = np.concatenate([np.linspace(1, 0.2, int(1.35 * SR)), np.full(int(0.5 * SR), 0.15)])
ev(548, engine(len(spd) / SR, 1, 42, spd), -31, -0.6, 'bus arriving engine')
ev(589, hiss(0.7, 1, 2200, 0.25), -21, 0.2, 'bus brakes hiss (after "bus.")')
ev(592, hiss(0.5, 1, 1800, 0.18) + 0.3 * thud(1, 90)[: int(0.5 * SR)], -22, 0.3, 'door opens pssh')
ev(603, beep(), -18, 0.3, 'transit card beep (flyer)')
ev(629, hiss(0.45, 1, 1800, 0.15) + 0.6 * thud(1, 80)[: int(0.45 * SR)], -20, 0.3, 'door shuts on his cape')
spd2 = np.linspace(0.15, 1.2, int(2.0 * SR))
ev(641, engine(2.0, 1, 40, spd2), -19, 0.5, 'bus pulls away')
# S08 the city notices
ev(689, whoosh(0.55, True, 300, 4000), -17, 0, 'transit stripe wipe', 'peak')
ev(693, chime_notes(['G5', 'C6', 'E6', 'G6'], 0.1, 1, 1.4), -22, 0.0, 'news sting')
ev(694, buzz(0.08, 240, 1), -26, -0.2, 'screen on click 1')
ev(704, buzz(0.08, 240, 1), -27, -0.7, 'screen on click 2')
ev(712, buzz(0.08, 240, 1), -27, 0.7, 'screen on click 3')
ev(716, buzz(2.4, 182, 1) * np.linspace(0.2, 1, int(2.4 * SR)), -31, 0.4, 'city drone hum')
# S09 the shadow left behind
ev(828, swell(1.6, 1, 49), -17, 0.1, 'shadow peels off the ground')
ev(884, glint(1), -24, 0.1, 'shadow eyes open (glint)')
# S10a, S10b
ev(921, creak(0.9, 1, 150), -38, 0.0, 'car lifted: metal groan')
ev(934, lp(whoosh(0.7, True, 150, 900), 400), -30, 0.0, 'car up whoomp (low)')
ev(962, whoosh(1.0, True, 300, 3000), -27, -0.6, 'shadow flyer streak (after "power,")')
for k, f in enumerate(range(991, 1062, 6)):
    ev(f, crackle(0.12, 120, 1, 1200, 5000), -27 + (k % 3), 0.3, 'leash handle scrape')
# S11 underpass
for k, f in enumerate([1066, 1075, 1084, 1093, 1102, 1111]):
    ev(f, step(1, True), -30, -0.4 + 0.16 * k, 'shadow footsteps (soft)')
for k, f in enumerate([1127, 1136, 1145, 1154]):
    ev(f, hiss(0.06, 1, 2500, 0.02), -21, -0.3 + 0.2 * k, 'power card flick')
for k, f in enumerate([1167, 1173, 1179, 1185]):
    ev(f, whoosh(0.22, True, 1500, 6000) + hiss(0.22, 1, 3000, 0.03), -20, -0.5 + 0.33 * k, 'card slides into the circle')
ev(1194, glint(1), -23, -0.1, 'bolt card flips')
ev(1209, crackle(0.5, 90, 1, 1500, 6000), -20, 0.1, 'cards fanned')
# S12 night stairs
ev(1274, whoosh(0.55, True, 300, 4000), -17, 0, 'transit stripe wipe 2', 'peak')
for k, f in enumerate(range(1282, 1370, 11)):
    ev(f, step(1), -27 + k * 0.3, (-0.3 if k % 2 else 0.3), 'shadows climbing the stairs')
ev(1316, buzz(1.8, 120, 1, 20), -27, 0.5, 'lights flicker')
# S13 burning
ev(1372, crackle(2.0, 60, 1, 2500, 8000) * np.linspace(0.3, 1, int(2.0 * SR)), -27, 0.0, 'card heat crackle')
ev(1372, hiss(2.0, 1, 4000, 1.4) * np.linspace(0.2, 1, int(2.0 * SR)), -32, 0.0, 'heat sizzle')
ev(1412, whoosh(0.4, False, 200, 1600) + crackle(0.4, 200, 1), -26, 0.0, 'hole burns through')
for k, f in enumerate([1450, 1474]):
    ev(f, heartbeat(1), -16, 0, 'heartbeat (after "pocket.")')
# S14 option A
ev(1495, pluck(nm('D5'), 0.3, 0.3) + pluck(nm('A5'), 0.3, 0.3) * 0.7, -22, -0.2, 'choice A pop')
ev(1556, glint(1), -31, -0.1, 'card glint (keep the card)')
ev(1650, whoosh(1.4, True, 200, 1400), -30, 0.5, 'searchlights sweep (after "heroes.")')
# S15 option B
ev(1690, mixa(swell(0.35, 1, 62), pluck(nm('B3'), 0.3, 0.2) * 0.6), -22, 0.2, 'choice B pop (dark)')
for k, f in enumerate([1702, 1714, 1726]):
    ev(f, step(1, True) + lp(noise(int(0.16 * SR)), 500) * 0.2, -29, 0.1, 'steps into the shadow')
ev(1738, beep(), -28, 0.0, 'CARD BEEP (he cancels himself)')
ev(1740, lp(sub_boom(1, 1.4, 48), 180), -18, 0.0, 'self-cancel boom (sub only, under the words)')
ev(1742, shimmer(1.6, 1, 6000, 9800, 22), -34, 0.0, 'self-cancel shimmer')
ev(1774, fade(lp(mixa(riser(1.6, 90, 600), whoosh(1.6, True, 100, 600)), 220), 0.01, 0.4), -28, 0.0, 'powers pulled into the card (low band, ends before "him")')
ev(1842, shimmer(1.4, 1, 2500, 7000, 20), -21, 0.0, 'he glows')
# S16 the train
tr = np.linspace(0.1, 1, int(3.4 * SR))
ev(1885, (lp(noise(len(tr)), 220) * 1.0 + bp(noise(len(tr)), 300, 1500) * 0.15) * tr ** 2.4, -15, 0.0, 'train approaching rumble')
for k, f in enumerate([1941, 1949, 1956, 1962, 1967, 1972, 1977, 1981]):
    ev(f, thud(1, 70)[: int(0.25 * SR)], -24 + k * 0.6, 0.0, 'rail clacks')
ev(1945, horn(0.95), -14, 0.0, 'train horn (after "arriving")')
# S17 smiles
ev(2034, mixa(glint(1) * 0.6, swell(0.5, 1, 70) * 0.4), -21, 0.0, 'the shadows grin')
# S18
ev(2078, heartbeat(1), -16, 0, 'heartbeat')
ev(2124, heartbeat(1), -14, 0, 'heartbeat after "choose"')
# S19 cliffhanger
ev(2142, squeal(1.8), -24, -0.5, 'brakes squeal')
ev(2142, (lp(noise(int(2.2 * SR)), 260) * np.linspace(1, 0.1, int(2.2 * SR))), -16, -0.3, 'train decelerating rumble')
ev(2212, hiss(0.6, 1, 1500, 0.25) + 0.4 * thud(1, 85)[: int(0.6 * SR)], -19, -0.3, 'doors slide open')
ev(2216, chime_notes(['E5', 'C5'], 0.32, 1, 1.4), -18, -0.2, 'door chime (ding-dong)')
ev(2318, mixa(sub_boom(1, 1.8, 44), whoosh(0.5, False, 200, 5000) * 0.5), -9, 0.0, 'end-card hit')
# S20 end card
ev(2335, whoosh(0.35, True, 500, 5000), -21, -0.6, 'A panel in')
ev(2343, whoosh(0.35, True, 400, 4000), -21, 0.6, 'B panel in')
ev(2357, pluck(nm('D5'), 0.5, 0.3) + pluck(nm('F#5'), 0.5, 0.3) + pluck(nm('A5'), 0.5, 0.3), -20, 0.0, 'comment prompt pop')

# a short room on the effects (the underpass gets more)
sfx = conv_st(sfx, reverb_ir(0.9, 0.008, 6000, 7), 0.16)

# ------------------------------------------------------------------ voice, ducking, mix and master
v, vsr = sf.read(ROOT / 'studio' / 'public' / 'cancel' / 'voice.wav')
assert vsr == SR and len(v) == N, (vsr, len(v))
v = hp(v, 70, 2)
# gentle presence lift and a 2:1 leveller (slow) so lines sit evenly
b, a = signal.iirpeak(3500 / (SR / 2), 1.2)
v = v + 0.12 * signal.lfilter(b, a, v)
env = np.sqrt(np.maximum(lp(v ** 2, 8), 0) + 1e-12)
lv = 20 * np.log10(env + 1e-9)
over = np.maximum(0, lv - (-26))
gr = -over * 0.5
gr = lp(gr, 4)
v = v * 10 ** (gr / 20)
V = pan(v, 0.0) * np.sqrt(2) * 0.5
VR = conv_st(V, reverb_ir(0.5, 0.005, 7000, 9), 0.06)

# ducking: music down while the voice speaks (attack 40 ms, release 350 ms), effects a little
act = (env > 10 ** (-48 / 20)).astype(float)
att, rel = np.exp(-1 / (0.04 * SR)), np.exp(-1 / (0.35 * SR))
g = np.zeros(N)
y = 0.0
for i in range(0, N, 48):  # 1 ms steps
    tgt = act[i]
    c = att if tgt > y else rel
    y = tgt + (y - tgt) * c ** 48
    g[i: i + 48] = y
duck_m = 10 ** (-8.5 * g / 20)
duck_s = 10 ** (-2.0 * g / 20)

meter = pyln.Meter(SR)


def lufs(x):
    return meter.integrated_loudness(x)


Lv = lufs(VR)
Lm = lufs(music)
Ls = lufs(sfx)
music_lu, sfx_lu = -10.5, -7.0  # stem loudness against the voice, before ducking
M = music * 10 ** ((Lv + music_lu - Lm) / 20) * duck_m[:, None]
S = sfx * 10 ** ((Lv + sfx_lu - Ls) / 20) * duck_s[:, None]
mix = VR + M + S


def true_peak_db(x):
    up = signal.resample_poly(x, 4, 1, axis=0)
    return 20 * np.log10(np.abs(up).max() + 1e-12)


def limiter(x, ceiling_db=-1.5, look=0.0015, release=0.08):
    """Look-ahead true-peak limiter. Gain needed is computed on the 4x-oversampled peak, held over the look-ahead
    window (so the gain is already down when the peak arrives), then released with a one-pole curve; the applied
    reduction is never less than what the held peak needs."""
    up = np.abs(signal.resample_poly(x, 4, 1, axis=0)).max(1)
    m = len(up) // 4 * 4
    pk = up[:m].reshape(-1, 4).max(1)
    if len(pk) < len(x):
        pk = np.concatenate([pk, np.full(len(x) - len(pk), pk[-1])])
    pk = pk[: len(x)]
    c = 10 ** (ceiling_db / 20)
    gr = np.maximum(0.0, 20 * np.log10(np.maximum(pk, 1e-9) / c))  # dB of reduction needed
    la = max(1, int(look * SR))
    held = np.lib.stride_tricks.sliding_window_view(np.concatenate([gr, np.zeros(la)]), la + 1).max(1)[: len(x)]
    a = np.exp(-1 / (release * SR))
    sm = signal.lfilter([1 - a], [1, -a], held)
    red = np.maximum(held, sm)
    return x * (10 ** (-red / 20))[:, None]


target = -14.0
ceiling = -1.5
y = mix.copy()
for it in range(4):
    L = lufs(y)
    y = y * 10 ** ((target - L) / 20)
    y = limiter(y, ceiling)
L, TP = lufs(y), true_peak_db(y)
sf.write(OUT / 'mix_master.wav', y.astype(np.float32), SR, subtype='PCM_24')
sf.write(OUT / 'stem_voice.wav', VR.astype(np.float32), SR, subtype='PCM_24')
sf.write(OUT / 'stem_music.wav', M.astype(np.float32), SR, subtype='PCM_24')
sf.write(OUT / 'stem_sfx.wav', S.astype(np.float32), SR, subtype='PCM_24')
rep = {'integrated_lufs': round(L, 2), 'true_peak_dbtp': round(TP, 2), 'sample_peak_dbfs': round(20 * np.log10(np.abs(y).max()), 2),
       'voice_lufs_stem': round(Lv, 2), 'music_vs_voice_lu': music_lu, 'sfx_vs_voice_lu': sfx_lu, 'events': len(events), 'duration_s': len(y) / SR,
       'library_clips': ['laugh-7d80a59f.mp3', 'dizzy-46ba6f40.mp3', 'gasp-372b408b.mp3', 'power_down-46ef6bed.mp3'], 'elevenlabs_credits': 0}
# mix check: in each spoken word's window, how far the music + effects sit under the voice
words = json.load(open(ROOT / 'studio' / 'src' / 'episodes' / 'cancel' / 'words.json'))
g_final = 10 ** ((target - lufs(mix)) / 20)
close = []
margins = []
# speech band only (250 Hz..5 kHz): sub-bass booms and rumble don't mask words; windows at least 120 ms
VB = bp(VR.mean(1), 250, 5000, 4)
BB = bp((M + S).mean(1), 250, 5000, 4)
for w in words:
    c = (w['s'] + w['e']) / 2
    half = max(0.06, (w['e'] - w['s']) / 2)
    a, b2 = int((c - half) * SR), int((c + half) * SR)
    ve = np.sqrt(np.mean(VB[a:b2] ** 2)) + 1e-12
    be = np.sqrt(np.mean(BB[a:b2] ** 2)) + 1e-12
    mdb = 20 * np.log10(ve / be)
    margins.append(mdb)
    if mdb < 3.0:
        close.append({'word': w['w'], 't': w['s'], 'margin_db': round(mdb, 1)})
rep['mixcheck'] = {'words_checked': len(margins), 'median_voice_margin_db': round(float(np.median(margins)), 1), 'min_voice_margin_db': round(float(np.min(margins)), 1), 'words_within_3db': close}
json.dump(events, open(HERE / 'sfx_events.json', 'w'), indent=1)
json.dump(rep, open(HERE / 'audio_report.json', 'w'), indent=1)
print(json.dumps(rep, indent=1))
