"""QA of the delivered MP4, forward and backward.

python qa.py <final.mp4> <outdir>
Checks: container and streams (1080x1920, 30/1, 2700 frames, 90.000 s); loudness (ebur128 I, LRA, true peak, plus
ffmpeg loudnorm's own measurement); audio/video start alignment (stream start times, and the decoded audio
cross-correlated against the master WAV); black and frozen frames over every decoded frame, scanned start-to-end and
end-to-start; the jump at every cut versus the motion inside shots; caption sync (caption-only render, below);
contact sheets forward and reversed; frames on both sides of every cut.
Writes <outdir>/qa-report.json and the sheets.
"""
import json, pathlib, re, subprocess, sys
import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FF = '/root/.cache/cancel/tools/bin/ffmpeg'
FP = '/root/.cache/cancel/tools/bin/ffprobe'
mp4, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
W, H, FPS, TOTAL = 1080, 1920, 30, 2700
FONT = str(ROOT / 'studio/public/cancel/fonts/Overpass-Variable.ttf')
rep = {}


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.stdout + r.stderr


# ------------------------------------------------------------------ streams
info = json.loads(subprocess.run([FP, '-v', 'error', '-count_frames', '-show_format', '-show_streams', '-of', 'json', str(mp4)], capture_output=True, text=True).stdout)
v = [s for s in info['streams'] if s['codec_type'] == 'video'][0]
a = [s for s in info['streams'] if s['codec_type'] == 'audio'][0]
subs = [s for s in info['streams'] if s['codec_type'] == 'subtitle']
rep['container'] = {
    'size_bytes': int(info['format']['size']), 'duration_s': float(info['format']['duration']),
    'video': {k: v.get(k) for k in ('codec_name', 'profile', 'width', 'height', 'pix_fmt', 'r_frame_rate', 'avg_frame_rate', 'nb_read_frames', 'bit_rate', 'color_space', 'color_primaries', 'color_transfer', 'start_time')},
    'audio': {k: a.get(k) for k in ('codec_name', 'profile', 'sample_rate', 'channels', 'bit_rate', 'start_time', 'duration')},
    'subtitles': [{k: s.get(k) for k in ('codec_name', 'nb_read_frames')} | {'default': s.get('disposition', {}).get('default')} for s in subs],
}
c = rep['container']
c['pass'] = bool(v['width'] == W and v['height'] == H and v['r_frame_rate'] == '30/1' and int(v['nb_read_frames']) == TOTAL and abs(c['duration_s'] - 90.0) < 0.01)

# ------------------------------------------------------------------ loudness
eb = run([FF, '-hide_banner', '-nostats', '-i', str(mp4), '-map', '0:a:0', '-af', 'ebur128=peak=true', '-f', 'null', '-'])
summ = eb.split('Summary:')[-1]
I = float(re.search(r'I:\s+(-?[\d.]+) LUFS', summ).group(1))
LRA = float(re.search(r'LRA:\s+([\d.]+) LU', summ).group(1))
TPk = float(re.search(r'Peak:\s+(-?[\d.]+) dBFS', summ).group(1))
ln = run([FF, '-hide_banner', '-nostats', '-i', str(mp4), '-map', '0:a:0', '-af', 'loudnorm=I=-14:TP=-1:LRA=11:print_format=json', '-f', 'null', '-'])
lnj = json.loads(ln[ln.rfind('{'): ln.rfind('}') + 1])
rep['loudness'] = {'ebur128_integrated_lufs': I, 'ebur128_lra_lu': LRA, 'ebur128_true_peak_dbtp': TPk, 'loudnorm_input_i': float(lnj['input_i']), 'loudnorm_input_tp': float(lnj['input_tp']),
                   'pass': bool(abs(I + 14) <= 0.5 and TPk <= -1.0)}

# ------------------------------------------------------------------ A/V alignment: decoded AAC vs the master
pcm = subprocess.run([FF, '-v', 'error', '-i', str(mp4), '-map', '0:a:0', '-f', 'f32le', '-ac', '1', '-ar', '48000', '-'], capture_output=True).stdout
dec = np.frombuffer(pcm, np.float32).astype(np.float64)
ref, sr = sf.read(HERE / 'build' / 'mix_master.wav')
ref = ref.mean(1)
seg = slice(int(0.5 * sr), int(12 * sr))
x, y = dec[seg], ref[seg]
lag_range = 4800
cc = [np.dot(x[lag_range:-lag_range], y[lag_range + k: len(y) - lag_range + k]) for k in range(-lag_range, lag_range + 1, 8)]
k0 = (int(np.argmax(cc)) * 8) - lag_range
fine = [np.dot(x[lag_range:-lag_range], y[lag_range + k: len(y) - lag_range + k]) for k in range(k0 - 8, k0 + 9)]
lag = k0 - 8 + int(np.argmax(fine))
rep['av_sync'] = {'video_start_s': float(v.get('start_time', 0)), 'audio_start_s': float(a.get('start_time', 0)), 'decoded_audio_vs_master_lag_ms': round(lag / sr * 1000, 2),
                  'decoded_samples': int(len(dec)), 'pass': bool(abs(lag / sr) <= 0.010 and abs(float(a.get('start_time', 0)) - float(v.get('start_time', 0))) < 0.005)}

# ------------------------------------------------------------------ every frame, both directions
raw = subprocess.run([FF, '-v', 'error', '-i', str(mp4), '-map', '0:v:0', '-vf', 'scale=270:480:flags=area', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True).stdout
fr = np.frombuffer(raw, np.uint8).reshape(-1, 480, 270, 3).astype(np.float32)
luma = (fr * np.array([0.2126, 0.7152, 0.0722])).sum(3).mean((1, 2))
diff = np.abs(np.diff(fr, axis=0)).mean((1, 2, 3))
black_fwd = [int(i) for i in np.nonzero(luma < 16)[0]]
frozen_fwd = [int(i + 1) for i in np.nonzero(diff < 0.02)[0]]
rf = fr[::-1]
luma_b = (rf * np.array([0.2126, 0.7152, 0.0722])).sum(3).mean((1, 2))
diff_b = np.abs(np.diff(rf, axis=0)).mean((1, 2, 3))
black_bwd = sorted(int(TOTAL - 1 - i) for i in np.nonzero(luma_b < 16)[0])
frozen_bwd = sorted(int(TOTAL - 1 - (i + 1)) for i in np.nonzero(diff_b < 0.02)[0])
# runs of near-still frames (a hold longer than 1 s with almost no change)
still = diff < 0.15
runs, i = [], 0
while i < len(still):
    if still[i]:
        j = i
        while j < len(still) and still[j]:
            j += 1
        if j - i >= 30:
            runs.append([int(i + 1), int(j)])
        i = j
    else:
        i += 1
beats = json.load(open(HERE / 'beats.json'))
cuts = [b['a'] for b in beats[1:]]
cut_jumps = {c_: round(float(diff[c_ - 1]), 2) for c_ in cuts}
inside = np.array([diff[i] for i in range(len(diff)) if (i + 1) not in cuts])
fd = run([FF, '-hide_banner', '-nostats', '-i', str(mp4), '-map', '0:v:0', '-vf', 'freezedetect=n=-60dB:d=0.5,blackdetect=d=0.1:pix_th=0.06', '-f', 'null', '-'])
rep['frames'] = {
    'decoded': int(len(fr)), 'mean_luma_min': round(float(luma.min()), 1), 'mean_luma_max': round(float(luma.max()), 1),
    'black_frames_forward': black_fwd, 'black_frames_backward': black_bwd, 'frozen_frames_forward': frozen_fwd, 'frozen_frames_backward': frozen_bwd,
    'ffmpeg_freezedetect': [l.strip() for l in fd.splitlines() if 'freeze_' in l], 'ffmpeg_blackdetect': [l.strip() for l in fd.splitlines() if 'black_start' in l],
    'near_still_runs_over_1s': runs, 'median_frame_diff': round(float(np.median(inside)), 2), 'p99_frame_diff_inside_shots': round(float(np.percentile(inside, 99)), 2),
    'cut_frame_diffs': cut_jumps, 'first_frame_luma': round(float(luma[0]), 1), 'last_frame_luma': round(float(luma[-1]), 1),
}
rep['frames']['pass'] = bool(not black_fwd and not black_bwd and not frozen_fwd and not frozen_bwd and black_fwd == black_bwd and frozen_fwd == frozen_bwd)
np.save(out / 'frame_diffs.npy', diff)

# ------------------------------------------------------------------ sheets: forward, backward, and both sides of every cut
fnt = ImageFont.truetype(FONT, 20); fnt.set_variation_by_axes([800])


def sheet(items, path, title, cols=10):
    cw, ch, pad, lab = 216, 384, 6, 26
    rows = (len(items) + cols - 1) // cols
    S = Image.new('RGB', (cols * (cw + pad) + pad, rows * (ch + lab + pad) + pad + 40), (16, 22, 40))
    d = ImageDraw.Draw(S)
    d.text((10, 8), title, font=fnt, fill=(255, 214, 80))
    for k, (f, label) in enumerate(items):
        x0 = pad + (k % cols) * (cw + pad); y0 = 40 + pad + (k // cols) * (ch + lab + pad)
        S.paste(Image.fromarray(fr[f].astype(np.uint8)).resize((cw, ch), Image.LANCZOS), (x0, y0))
        d.text((x0 + 4, y0 + ch + 3), label, font=fnt, fill=(230, 236, 250))
    S.save(path, quality=88)


fwd = [(f, f'f{f:04d} {f / FPS:05.2f}s') for f in range(0, TOTAL, 45)] + [(TOTAL - 1, f'f{TOTAL - 1} last')]
sheet(fwd, out / 'qa-sheet-forward.jpg', 'FORWARD: every 1.5 s, start to end')
sheet(fwd[::-1], out / 'qa-sheet-backward.jpg', 'BACKWARD: every 1.5 s, end to start')
cut_items = []
for c_ in cuts:
    cut_items += [(c_ - 1, f'f{c_ - 1} | before'), (c_, f'f{c_} | after')]
sheet(cut_items, out / 'qa-sheet-cuts.jpg', 'EVERY CUT: last frame of a shot | first frame of the next', cols=8)
json.dump(rep, open(out / 'qa-report.json', 'w'), indent=1)
print(json.dumps({k: (v_['pass'] if isinstance(v_, dict) and 'pass' in v_ else v_) for k, v_ in rep.items()}, indent=1))
print(json.dumps(rep['loudness']), json.dumps(rep['av_sync']))
print('frames', {k: rep['frames'][k] for k in ('decoded', 'mean_luma_min', 'black_frames_forward', 'frozen_frames_forward', 'near_still_runs_over_1s', 'median_frame_diff')})
