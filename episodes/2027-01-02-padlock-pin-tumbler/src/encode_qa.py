"""Encode the final MP4 (H.264 High + AAC 48 kHz), then measure it: probe, decode checks, silence gaps,
coverage, loudness, event sync against the decoded audio, contact sheet.

usage: python encode_qa.py OUT_MP4
"""
import os
import sys
import json
import subprocess
import hashlib
import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import motion as MO  # noqa: E402

WORK = os.environ.get('PADLOCK_WORK', '/projects/sandbox/.work/padlock')
FF = '/projects/sandbox/.work/tools/ffmpeg-7.0.2-amd64-static/ffmpeg'
FP = '/projects/sandbox/.work/tools/ffmpeg-7.0.2-amd64-static/ffprobe'
QA = os.path.join(WORK, 'qa')


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


def encode(out):
    wav = os.path.join(WORK, 'audio', 'sfx_mix.wav')
    cmd = [FF, '-y', '-framerate', '30', '-i', os.path.join(WORK, 'final', 'f%04d.png'), '-i', wav,
           '-map', '0:v', '-map', '1:a',
           '-c:v', 'libx264', '-preset', 'slow', '-crf', '14', '-profile:v', 'high', '-pix_fmt', 'yuv420p',
           '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-color_range', 'tv',
           '-vf', 'scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p',
           '-x264-params', 'keyint=60:min-keyint=30',
           '-c:a', 'aac', '-b:a', '256k', '-ar', '48000', '-ac', '2',
           '-frames:v', str(MO.FRAMES), '-t', f'{MO.DUR:.3f}', '-movflags', '+faststart', out]
    run(cmd)


def probe(out):
    r = run([FP, '-v', 'error', '-show_format', '-show_streams', '-of', 'json', out])
    return json.loads(r.stdout)


def decoded_audio(out):
    wav = os.path.join(QA, 'decoded.wav')
    run([FF, '-y', '-i', out, '-vn', '-ac', '2', '-ar', '48000', '-c:a', 'pcm_f32le', wav])
    x, sr = sf.read(wav)
    return x, sr


def silence_stats(x, sr):
    mono = np.sqrt(np.mean(x ** 2, axis=1))
    out = {}
    for thr in (-50.0, -45.0):
        w = int(0.01 * sr)
        n = len(mono) // w
        rms = np.sqrt(np.mean(mono[:n * w].reshape(n, w) ** 2, axis=1) + 1e-20)
        db = 20 * np.log10(rms)
        quiet = db < thr
        best, cur, starts = 0, 0, []
        run_start = 0
        runs = []
        for i, q in enumerate(quiet):
            if q:
                if cur == 0:
                    run_start = i
                cur += 1
            else:
                if cur:
                    runs.append((run_start * 0.01, cur * 0.01))
                cur = 0
        if cur:
            runs.append((run_start * 0.01, cur * 0.01))
        runs.sort(key=lambda r: -r[1])
        out[f'{int(thr)}dBFS'] = dict(max_gap_s=round(runs[0][1], 3) if runs else 0.0,
                                      longest=[(round(a, 2), round(b, 2)) for a, b in runs[:5]],
                                      coverage=round(float(np.mean(~quiet)), 4))
    # coverage in 50 ms windows above -45 dBFS
    w = int(0.05 * sr)
    n = len(mono) // w
    rms = np.sqrt(np.mean(mono[:n * w].reshape(n, w) ** 2, axis=1) + 1e-20)
    out['coverage_50ms_-45dBFS'] = round(float(np.mean(20 * np.log10(rms) >= -45)), 4)
    return out


def ffmpeg_silencedetect(out):
    r = subprocess.run([FF, '-i', out, '-af', 'silencedetect=noise=-50dB:d=0.1', '-f', 'null', '-'],
                       capture_output=True, text=True)
    lines = [l for l in r.stderr.splitlines() if 'silence_' in l]
    return lines


def loudness(out):
    r = subprocess.run([FF, '-i', out, '-af', 'ebur128=peak=true', '-f', 'null', '-'], capture_output=True, text=True)
    tail = r.stderr[r.stderr.rfind('Summary:'):]
    return tail.strip()


def global_offset(x, sr):
    """Offset (ms) of the decoded MP4 audio against the placed mix (cross-correlation, 5 s excerpts)."""
    ref, rsr = sf.read(os.path.join(WORK, 'audio', 'sfx_mix.wav'))
    import scipy.signal as ss
    offs = []
    for t0 in (2.0, 9.0, 15.5, 20.0, 27.0):
        a, b = int(t0 * sr), int((t0 + 0.8) * sr)
        r = ref[a:b, 0]
        d = x[a - 2400:b + 2400, 0]
        c = ss.correlate(d, r, mode='valid')
        k = int(np.argmax(c)) - 2400
        offs.append(k / sr * 1000)
    return [round(o, 3) for o in offs]


def hero_onsets(x, sr):
    """Onset of isolated hero contacts in the decoded audio vs the motion-model contact time."""
    import scipy.signal as ss
    ev = json.load(open(os.path.join(WORK, 'audio', 'events.json')))
    names = ['red key tip meets keyway', 'red key seats', 'blocked knock 1', 'blocked knock 2', 'plug springs back to zero',
             'brass key seats', 'cam lobe meets bolt', 'shackle springs open (hits stop +0.085 s)', 'plug reaches 90 deg stop',
             'bolt springs forward', 'plug back at zero', 'thumb touches shackle', 'latch snaps into the notch: locked']
    mono = x.mean(axis=1)
    hp = ss.sosfilt(ss.butter(2, 700, btype='high', fs=sr, output='sos'), mono)
    out = []
    for e in ev:
        if e['name'] not in names:
            continue
        t = e['t']
        a, b = int((t - 0.025) * sr), int((t + 0.025) * sr)
        seg = np.abs(hp[a:b])
        base = np.percentile(np.abs(hp[int((t - 0.08) * sr):a]), 90) + 1e-9
        peak = seg.max()
        thr = base + 0.2 * (peak - base)
        k = int(np.argmax(seg > thr))
        out.append((e['name'], t, round(((a + k) / sr - t) * 1000, 1)))
    return out


def sync_check(x, sr):
    """For every contact event, find the attack onset in the decoded audio near the event (+-60 ms)."""
    ev = json.load(open(os.path.join(WORK, 'audio', 'events.json')))
    mono = x.mean(axis=1)
    # high-passed envelope (attacks)
    import scipy.signal as ss
    hp = ss.sosfilt(ss.butter(2, 1500, btype='high', fs=sr, output='sos'), mono)
    env = np.abs(hp)
    env = ss.sosfiltfilt(ss.butter(1, 400, fs=sr, output='sos'), env)
    res = []
    for e in ev:
        if e['kind'] != 'contact':
            continue
        t = e['t']
        a, b = int((t - 0.06) * sr), int((t + 0.06) * sr)
        a, b = max(a, 1), min(b, len(env) - 1)
        seg = env[a:b]
        if len(seg) < 10:
            continue
        pre = np.median(env[max(0, a - int(0.05 * sr)):a]) + 1e-9
        d = np.diff(seg)
        k = int(np.argmax(d))
        onset = (a + k) / sr
        res.append((t, onset - t, e['name']))
    off = np.array([r[1] for r in res])
    return dict(n=len(res), median_ms=round(float(np.median(off) * 1000), 2),
                p95_abs_ms=round(float(np.percentile(np.abs(off), 95) * 1000), 2),
                max_abs_ms=round(float(np.max(np.abs(off)) * 1000), 2),
                within_1_frame=int(np.sum(np.abs(off) <= 1 / 30)), worst=[(round(a, 3), round(b * 1000, 1), c)
                                                                         for a, b, c in sorted(res, key=lambda r: -abs(r[1]))[:5]])


def frames_check(out):
    """Decode all frames at low res: black / frozen detection and a contact sheet every 0.5 s."""
    raw = subprocess.run([FF, '-v', 'error', '-i', out, '-vf', 'scale=108:192', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                         capture_output=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, 192, 108, 3).astype(np.float32)
    lum = fr.mean(axis=(1, 2, 3))
    diff = np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2, 3))
    frozen_runs = []
    cur = 0
    for i, d in enumerate(diff):
        if d < 0.05:
            cur += 1
        else:
            if cur >= 10:
                frozen_runs.append((i - cur, cur))
            cur = 0
    sheet_t = [i * 0.5 for i in range(56)] + [27.966]
    full = subprocess.run([FF, '-v', 'error', '-i', out, '-vf', 'scale=216:384', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                          capture_output=True).stdout
    F2 = np.frombuffer(full, np.uint8).reshape(-1, 384, 216, 3)
    cols = 12
    rows = (len(sheet_t) + cols - 1) // cols
    S = Image.new('RGB', (cols * 216, rows * 400), (12, 12, 12))
    d = ImageDraw.Draw(S)
    for i, t in enumerate(sheet_t):
        f = min(int(round(t * 30)), len(F2) - 1)
        x, y = (i % cols) * 216, (i // cols) * 400
        S.paste(Image.fromarray(F2[f]), (x, y + 16))
        d.text((x + 4, y + 2), f'{t:.1f}s f{f}', fill=(255, 220, 0))
    S.save(os.path.join(QA, 'contact-sheet.jpg'), quality=86)
    return dict(frames_decoded=int(len(fr)), black_frames=int(np.sum(lum < 8)), min_mean_luma=round(float(lum.min()), 1),
                frozen_runs_10plus=frozen_runs, median_frame_diff=round(float(np.median(diff)), 3))


def main():
    out = sys.argv[1]
    os.makedirs(QA, exist_ok=True)
    if '--noencode' not in sys.argv:
        encode(out)
    P = probe(out)
    v = [s for s in P['streams'] if s['codec_type'] == 'video'][0]
    a = [s for s in P['streams'] if s['codec_type'] == 'audio'][0]
    rep = dict(file=os.path.basename(out), size_bytes=os.path.getsize(out),
               sha256=hashlib.sha256(open(out, 'rb').read()).hexdigest(),
               video=dict(codec=v['codec_name'], profile=v.get('profile'), w=v['width'], h=v['height'],
                          fps=v['r_frame_rate'], avg_fps=v['avg_frame_rate'], frames=v.get('nb_frames'),
                          duration=v.get('duration'), pix_fmt=v.get('pix_fmt'), color=v.get('color_space')),
               audio=dict(codec=a['codec_name'], sr=a['sample_rate'], ch=a['channels'], duration=a.get('duration'),
                          bitrate=a.get('bit_rate')),
               container_duration=P['format']['duration'])
    x, sr = decoded_audio(out)
    rep['decoded_audio_s'] = round(len(x) / sr, 4)
    rep['silence'] = silence_stats(x, sr)
    rep['silencedetect_-50dB_0.1s'] = ffmpeg_silencedetect(out)
    rep['loudness'] = loudness(out)
    rep['sync_global_offset_ms'] = global_offset(x, sr)
    rep['sync_hero_onsets_ms'] = hero_onsets(x, sr)
    rep['sync_dense_naive'] = sync_check(x, sr)
    rep['frames'] = frames_check(out)
    json.dump(rep, open(os.path.join(QA, 'qa.json'), 'w'), indent=1)
    print(json.dumps({k: v for k, v in rep.items() if k != 'loudness'}, indent=1))
    print(rep['loudness'])


if __name__ == '__main__':
    main()
