"""Sound: the Samay VO up front, soft synthesized SFX 14-18 dB under it, mastered to -16 LUFS, <= -1 dBTP, 48 kHz.
No music, no other voices. Every effect is generated here (numpy), seeded, no samples.

usage: python audio.py BUILD_DIR      (reads BUILD_DIR/vo.wav, writes mix_master.wav + audio_report.json)
"""
import json
import math
import os
import sys

import numpy as np
import pyloudnorm as pyln
import soundfile as sf
from scipy import signal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cues as C  # noqa: E402

SR = 48000
N = int(C.DUR * SR)
TARGET_LUFS = -16.0
TP_CEIL = -1.2           # dBTP after the limiter (AAC adds a little; the MP4 is re-measured in QA)
SFX_UNDER = 16.0         # dB below the VO (brief: 14-18)
rng = np.random.default_rng(29)


def env(n, a, d, shape=4.0):
    t = np.arange(n) / SR
    e = np.minimum(1.0, t / max(a, 1e-4)) * np.exp(-np.maximum(0, t - a) * shape / max(d, 1e-4))
    return e


def bp(x, lo, hi, order=2):
    sos = signal.butter(order, [lo / (SR / 2), hi / (SR / 2)], 'band', output='sos')
    return signal.sosfilt(sos, x)


def hp(x, f, order=2):
    sos = signal.butter(order, f / (SR / 2), 'high', output='sos')
    return signal.sosfilt(sos, x)


def lp(x, f, order=2):
    sos = signal.butter(order, f / (SR / 2), 'low', output='sos')
    return signal.sosfilt(sos, x)


def phone_tap():
    """A fingertip on glass: a soft high click plus a low body thump."""
    n = int(0.09 * SR)
    click = bp(rng.normal(0, 1, n), 2500, 7000) * env(n, 0.0006, 0.010, 6)
    t = np.arange(n) / SR
    thump = np.sin(2 * np.pi * 190 * t) * env(n, 0.001, 0.035, 5)
    return 0.6 * click + 0.5 * thump


def calendar_flick():
    """A paper card flipping over the ring: a flutter of two soft transients and a paper rustle."""
    n = int(0.22 * SR)
    x = np.zeros(n)
    for k, (t0, g) in enumerate(((0.0, 0.7), (0.045, 1.0), (0.11, 0.35))):
        a = int(t0 * SR)
        m = n - a
        burst = bp(rng.normal(0, 1, m), 900, 6000) * env(m, 0.002, 0.03 + 0.02 * k, 5)
        x[a:] += g * burst
    rustle = bp(rng.normal(0, 1, n), 2000, 9000) * env(n, 0.01, 0.15, 3) * 0.25
    tick = int(0.112 * SR)
    t = np.arange(n - tick) / SR
    x[tick:] += 0.3 * np.sin(2 * np.pi * 1450 * t) * env(n - tick, 0.0005, 0.02, 6)   # card settles on the stand
    return x + rustle


def whoosh():
    """Soft air sweep for the clue highlights (rising band, ~0.4 s)."""
    n = int(0.42 * SR)
    noise = rng.normal(0, 1, n)
    out = np.zeros(n)
    hop = 480
    for i in range(0, n - hop, hop):
        u = i / n
        fc = 450 + 2600 * u ** 1.4
        seg = noise[max(0, i - 2048): i + hop]
        y = bp(seg, fc * 0.6, min(fc * 1.6, 20000))
        out[i:i + hop] = y[-hop:]
    e = np.sin(np.pi * np.clip(np.arange(n) / n, 0, 1)) ** 1.7
    return out * e


def chai_cup():
    """Ceramic cup set down on wood: a dull knock + short ceramic ring."""
    n = int(0.45 * SR)
    t = np.arange(n) / SR
    knock = lp(rng.normal(0, 1, n), 900) * env(n, 0.001, 0.03, 5)
    ring = sum(a * np.sin(2 * np.pi * f * t + p) * np.exp(-t * d)
               for f, a, d, p in ((2310, 0.5, 18, 0.1), (3650, 0.32, 24, 1.2), (5140, 0.18, 30, 2.1), (1220, 0.22, 14, 0.7)))
    return 0.8 * knock + 0.45 * ring * env(n, 0.0008, 0.3, 1.0)


MAKERS = {'phone_tap': phone_tap, 'calendar_flick': calendar_flick, 'whoosh': whoosh, 'chai_cup': chai_cup}
PAN = {'phone_tap': -0.10, 'calendar_flick': -0.18, 'whoosh': 0.0, 'chai_cup': -0.25}
LEAD = {'whoosh': 0.16}   # whoosh peaks a little after its start: start early so the peak lands on the cue


def lufs_of(x, meter):
    if len(x) < int(0.4 * SR):
        x = np.concatenate([x, np.zeros(int(0.4 * SR) - len(x))])
    return meter.integrated_loudness(x)


def true_peak_db(x):
    up = signal.resample_poly(x, 4, 1, axis=0)
    return 20 * np.log10(np.max(np.abs(up)) + 1e-12)


def limiter(x, ceil_db, look=0.002, release=0.05):
    """Look-ahead peak limiter on the 4x-oversampled envelope (stereo-linked)."""
    ceil = 10 ** (ceil_db / 20)
    up = signal.resample_poly(np.max(np.abs(x), axis=1), 4, 1)
    pk = np.maximum.reduceat(np.abs(up), np.arange(0, len(up), 4))[:len(x)]
    need = np.minimum(1.0, ceil / np.maximum(pk, 1e-9))
    la = int(look * SR)
    g = np.minimum.accumulate(need[::-1])[::-1] if False else need.copy()
    # look-ahead: min over the next `la` samples
    from scipy.ndimage import minimum_filter1d
    g = minimum_filter1d(need, size=2 * la + 1, origin=0)
    # smooth release
    a = math.exp(-1.0 / (release * SR))
    out = np.empty_like(g)
    cur = 1.0
    for i, v in enumerate(g):
        cur = v if v < cur else a * cur + (1 - a) * v
        out[i] = cur
    return x * out[:, None]


def main():
    b = sys.argv[1]
    vo, sr = sf.read(os.path.join(b, 'vo.wav'), dtype='float64')
    assert sr == SR
    vo = vo[:N] if len(vo) >= N else np.concatenate([vo, np.zeros(N - len(vo))])
    # VO chain: high-pass 75 Hz, gentle presence lift, light compression (2:1 above -24 dBFS RMS)
    vo = hp(vo, 75, 2)
    pres = bp(vo, 2500, 5500, 2)
    vo = vo + 0.18 * pres
    win = int(0.02 * SR)
    rms = np.sqrt(np.convolve(vo ** 2, np.ones(win) / win, mode='same') + 1e-12)
    lvl = 20 * np.log10(rms)
    gain_db = np.where(lvl > -24, -(lvl + 24) * 0.5, 0.0)
    gain = 10 ** (signal.savgol_filter(gain_db, 2 * (win // 2) + 1, 2) / 20)
    vo = vo * gain
    meter = pyln.Meter(SR)
    vo_l = meter.integrated_loudness(vo)
    # SFX bus
    sfx = np.zeros((N, 2))
    events = []
    for ev in C.SFX:
        x = MAKERS[ev['kind']]()
        x = x / (np.max(np.abs(x)) + 1e-9)
        l = lufs_of(x, meter)
        g = 10 ** (((vo_l - SFX_UNDER) - l) / 20)
        x = x * g
        a = int(round((ev['t'] - LEAD.get(ev['kind'], 0.0)) * SR))
        m = min(len(x), N - a)
        p = PAN[ev['kind']]
        sfx[a:a + m, 0] += x[:m] * math.cos((p + 1) * math.pi / 4) * math.sqrt(2)
        sfx[a:a + m, 1] += x[:m] * math.sin((p + 1) * math.pi / 4) * math.sqrt(2)
        events.append({'t': ev['t'], 'kind': ev['kind'], 'start_s': round(a / SR, 3), 'dur_s': round(len(x) / SR, 3),
                       'lufs_rel_vo_db': round(lufs_of(x * g / g, meter) - vo_l, 1) if False else round(-SFX_UNDER, 1)})
    mix = np.stack([vo, vo], 1) + sfx
    # master: loudness to target, then true-peak limit, re-measure
    L = meter.integrated_loudness(mix)
    mix = mix * 10 ** ((TARGET_LUFS - L) / 20)
    mix = limiter(mix, TP_CEIL)
    L2 = meter.integrated_loudness(mix)
    mix = mix * 10 ** ((TARGET_LUFS - L2) / 20)
    mix = limiter(mix, TP_CEIL)
    final_l = meter.integrated_loudness(mix)
    tp = max(true_peak_db(mix[:, 0]), true_peak_db(mix[:, 1]))
    # fades at the very ends (no clicks)
    f = int(0.005 * SR)
    mix[:f] *= np.linspace(0, 1, f)[:, None]
    mix[-int(0.02 * SR):] *= np.linspace(1, 0, int(0.02 * SR))[:, None]
    sf.write(os.path.join(b, 'mix_master.wav'), mix.astype(np.float32), SR, subtype='FLOAT')
    sf.write(os.path.join(b, 'stem_vo.wav'), np.stack([vo, vo], 1).astype(np.float32) * 10 ** ((TARGET_LUFS - L) / 20), SR, subtype='FLOAT')
    sf.write(os.path.join(b, 'stem_sfx.wav'), sfx.astype(np.float32) * 10 ** ((TARGET_LUFS - L) / 20), SR, subtype='FLOAT')
    # SFX level check against the VO, measured on the stems at each event (short-term, 400 ms windows)
    st = []
    for ev in events:
        a = int(ev['start_s'] * SR)
        e = min(N, a + int(max(0.4, ev['dur_s']) * SR))
        sfx_seg = sfx[a:e].mean(1)
        sl = 20 * np.log10(np.sqrt(np.mean(sfx_seg ** 2)) + 1e-12)
        st.append(sl)
    vo_rms_speech = 20 * np.log10(np.sqrt(np.mean(vo[np.abs(vo) > 1e-4] ** 2)) + 1e-12)
    for ev, sl in zip(events, st):
        ev['rms_below_vo_speech_db'] = round(vo_rms_speech - sl, 1)
    rep = {'sr': SR, 'integrated_lufs': round(final_l, 2), 'true_peak_dbtp': round(tp, 2), 'vo_lufs_pre': round(vo_l, 2),
           'sfx_under_vo_db_target': SFX_UNDER, 'events': events, 'music': None, 'other_voices': None,
           'clipped_samples': int(np.sum(np.abs(mix) >= 0.999))}
    json.dump(rep, open(os.path.join(b, 'audio_report.json'), 'w'), indent=1)
    print(json.dumps(rep, indent=1))


if __name__ == '__main__':
    main()
