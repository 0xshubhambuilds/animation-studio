import json, subprocess, wave
import numpy as np
FF = '/projects/sandbox/.scratch/bin/ffmpeg'
r = subprocess.run([FF, '-v', 'error', '-i', 'ek/final.mp4', '-map', '0:a:0', '-f', 'f32le', '-ac', '2', '-ar', '48000', '-'],
                   capture_output=True, check=True)
x = np.frombuffer(r.stdout, '<f4').reshape(-1, 2).T.astype(np.float64)
with wave.open('ek/music_v3.wav') as w:
    sr = w.getframerate(); m = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2).T / 32768.0
n = m.shape[1]
# best lag (decoded vs master), +-4800 samples, on the mid signal over the whole piece
a = x[:, :n].mean(0); b = m.mean(0)
lags = np.arange(-4800, 4801, 1)
seg = slice(48000, n - 48000)
def corr(l):
    return float(np.dot(a[seg.start + l:seg.stop + l], b[seg]))
coarse = [(corr(l), l) for l in lags[::16]]
l0 = max(coarse)[1]
fine = max((corr(l), l) for l in range(l0 - 20, l0 + 21))
lag = fine[1]
d = x[:, :n] - m
snr = 10 * np.log10((m ** 2).sum() / (d ** 2).sum())
# dropouts: runs of near-silence (|x| < -80 dBFS) longer than 10 ms inside the piece
env = np.abs(x[:, :n]).max(0)
quiet = env < 1e-4
runs, cur = [], 0
for i, q in enumerate(quiet):
    if q: cur += 1
    else:
        if cur > 480: runs.append((i - cur, cur))
        cur = 0
if cur > 480: runs.append((n - cur, cur))
# 50 ms RMS envelope: decoded vs master
k = 2400
ex = np.sqrt((x[:, :n // k * k].reshape(2, -1, k) ** 2).mean(2)).mean(0)
em = np.sqrt((m[:, :n // k * k].reshape(2, -1, k) ** 2).mean(2)).mean(0)
R = {'sample_rate': sr, 'master_samples': int(n), 'decoded_samples': int(x.shape[1]),
     'best_lag_samples': int(lag), 'best_lag_ms': round(lag / 48.0, 3),
     'decoded_vs_master_snr_db': round(float(snr), 2),
     'silence_runs_over_10ms': [(round(s / 48000, 3), round(c / 48000, 3)) for s, c in runs],
     'envelope_50ms_correlation': round(float(np.corrcoef(ex, em)[0, 1]), 5),
     'envelope_max_abs_diff_db': round(float(np.max(np.abs(20 * np.log10((ex + 1e-6) / (em + 1e-6))))), 2),
     'clipped_samples': int((np.abs(x) >= 0.999).sum())}
json.dump(R, open('ek/audio_check.json', 'w'), indent=1)
print(json.dumps(R, indent=1))
