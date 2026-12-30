"""Full QA of the delivered MP4 (picture + sound), with evidence written to QA_DIR.

usage: python qa.py FINAL.mp4 QA_DIR BUILD_DIR CAPS_DIR
"""
import hashlib
import json
import os
import re
import subprocess
import sys

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cues as C  # noqa: E402

FF = os.environ.get('FFMPEG', 'ffmpeg')
FP = os.environ.get('FFPROBE', 'ffprobe')


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def probe(mp4):
    p = run([FP, '-v', 'error', '-show_format', '-show_streams', '-of', 'json', mp4])
    j = json.loads(p.stdout)
    cnt = run([FP, '-v', 'error', '-count_frames', '-select_streams', 'v:0', '-show_entries', 'stream=nb_read_frames',
               '-of', 'csv=p=0', mp4]).stdout.strip()
    v = [s for s in j['streams'] if s['codec_type'] == 'video'][0]
    a = [s for s in j['streams'] if s['codec_type'] == 'audio'][0]
    sha = hashlib.sha256(open(mp4, 'rb').read()).hexdigest()
    res = {
        'file': os.path.basename(mp4), 'size_bytes': os.path.getsize(mp4), 'sha256': sha,
        'container_duration_s': float(j['format']['duration']), 'bit_rate': int(j['format']['bit_rate']),
        'video': {'codec': v['codec_name'], 'profile': v.get('profile'), 'width': v['width'], 'height': v['height'],
                  'pix_fmt': v['pix_fmt'], 'r_frame_rate': v['r_frame_rate'], 'avg_frame_rate': v['avg_frame_rate'],
                  'nb_frames': int(v.get('nb_frames', 0)), 'counted_frames': int(cnt), 'duration_s': float(v['duration']),
                  'color': [v.get('color_space'), v.get('color_primaries'), v.get('color_transfer')], 'bit_rate': int(v.get('bit_rate', 0))},
        'audio': {'codec': a['codec_name'], 'profile': a.get('profile'), 'sample_rate': int(a['sample_rate']),
                  'channels': a['channels'], 'duration_s': float(a['duration']), 'bit_rate': int(a.get('bit_rate', 0))},
    }
    ok = (res['video']['width'] == 1080 and res['video']['height'] == 1920 and res['video']['r_frame_rate'] == '30/1'
          and res['video']['avg_frame_rate'] == '30/1' and res['video']['counted_frames'] == 840
          and abs(res['video']['duration_s'] - 28.0) < 1e-6 and abs(res['container_duration_s'] - 28.0) < 0.0005
          and res['video']['codec'] == 'h264' and res['audio']['codec'] == 'aac' and res['audio']['sample_rate'] == 48000)
    res['pass'] = bool(ok)
    return res


def decode_frames(mp4, outdir, times):
    os.makedirs(outdir, exist_ok=True)
    paths = []
    for t in times:
        f = int(round(t * C.FPS))
        p = os.path.join(outdir, f'qa_f{f + 1:04d}_t{t:05.2f}.png')
        run([FF, '-v', 'error', '-y', '-i', mp4, '-vf', f'select=eq(n\\,{f})', '-vframes', '1', p])
        paths.append(p)
    return paths


def sheet(paths, out, cols, w=270, labels=None):
    ims = [Image.open(p).convert('RGB') for p in paths]
    h = int(ims[0].height * w / ims[0].width)
    rows = (len(ims) + cols - 1) // cols
    S = Image.new('RGB', (cols * w, rows * (h + 24)), (18, 18, 22))
    d = ImageDraw.Draw(S)
    try:
        f = ImageFont.truetype('/usr/share/fonts/dejavu/DejaVuSans.ttf', 15)
    except OSError:
        f = ImageFont.load_default()
    for i, im in enumerate(ims):
        x, y = (i % cols) * w, (i // cols) * (h + 24)
        S.paste(im.resize((w, h), Image.LANCZOS), (x, y + 24))
        d.text((x + 6, y + 4), labels[i] if labels else os.path.basename(paths[i]), fill=(235, 235, 235), font=f)
    S.save(out, quality=90)
    return out


def picture_scan(mp4):
    """Decode every frame (small): black/frozen frames, cut-aware motion spikes."""
    p = subprocess.run([FF, '-v', 'error', '-i', mp4, '-vf', 'scale=108:192,format=gray', '-f', 'rawvideo', '-'],
                       capture_output=True)
    a = np.frombuffer(p.stdout, np.uint8).reshape(-1, 192, 108).astype(np.float32)
    n = len(a)
    luma = a.mean((1, 2))
    diffs = np.abs(np.diff(a, axis=0)).mean((1, 2))
    cuts = {int(round(s['t0'] * C.FPS)) for s in C.SHOTS[1:]}
    within = [(i + 1, float(d)) for i, d in enumerate(diffs) if (i + 1) not in cuts]
    vals = np.array([d for _, d in within])
    spikes = []
    for k, (f, d) in enumerate(within):
        med = float(np.median(vals[max(0, k - 6):k + 7]))
        if d > max(2.5, 2.8 * med):
            spikes.append({'frame_index': f, 't': round(f / C.FPS, 3), 'mad': round(d, 2), 'local_median': round(med, 2)})
    frozen_runs = []
    run_ = 0
    for i, d in enumerate(diffs):
        run_ = run_ + 1 if d < 0.05 else 0
        if run_ == 10:
            frozen_runs.append(round((i - 9) / C.FPS, 2))
    return {'decoded_frames': n, 'min_mean_luma': round(float(luma.min()), 1), 'black_frames': int((luma < 12).sum()),
            'median_frame_change': round(float(np.median(diffs)), 2), 'cut_changes': [round(float(diffs[c - 1]), 1) for c in sorted(cuts)],
            'motion_spikes_inside_shots': spikes, 'frozen_runs_ge_10_frames_start_s': frozen_runs}


def audio_checks(mp4, qa):
    wav = os.path.join(qa, 'final_audio.wav')
    run([FF, '-v', 'error', '-y', '-i', mp4, '-map', '0:a:0', '-c:a', 'pcm_f32le', wav])
    x, sr = sf.read(wav, dtype='float64')
    e = run([FF, '-hide_banner', '-nostats', '-i', mp4, '-map', '0:a:0', '-af', 'ebur128=peak=true:framelog=quiet', '-f', 'null', '-']).stderr
    I = float(re.findall(r'I:\s+(-?\d+\.\d+) LUFS', e)[-1])
    LRA = float(re.findall(r'LRA:\s+(-?\d+\.\d+) LU', e)[-1])
    TP = float(re.findall(r'Peak:\s+(-?\d+\.\d+) dBFS', e)[-1])
    st = run([FF, '-hide_banner', '-nostats', '-i', mp4, '-map', '0:a:0', '-af', 'astats=metadata=0', '-f', 'null', '-']).stderr
    peak_level = [float(v) for v in re.findall(r'Peak level dB:\s+(-?\d+\.\d+|-inf)', st) if v != '-inf']
    clip = int(np.sum(np.abs(x) >= 0.999))
    sil = run([FF, '-hide_banner', '-nostats', '-i', mp4, '-map', '0:a:0', '-af', 'silencedetect=noise=-50dB:d=0.6', '-f', 'null', '-']).stderr
    gaps = [(float(a), float(b)) for a, b in re.findall(r'silence_start: (-?\d+\.?\d*)[\s\S]*?silence_end: (\d+\.?\d*)', sil)]
    # click check: sample-to-sample jumps far above the local signal slope
    mono = x.mean(1)
    dd = np.abs(np.diff(mono))
    clicks = int(np.sum(dd > 0.35))
    return {'integrated_lufs': I, 'true_peak_dbtp': TP, 'lra_lu': LRA, 'sample_peak_db': max(peak_level) if peak_level else None,
            'clipped_samples': clip, 'silences_ge_0.6s_at_-50dB': gaps, 'sample_jumps_gt_0.35': clicks,
            'pass': bool(-16.6 <= I <= -15.4 and TP <= -1.0 and clip == 0 and clicks == 0 and not [g for g in gaps if g[0] > 0.2 and g[1] < 27.9])}, wav


def cue_onsets(build):
    """Onset of each phrase in the VO stem (energy > -40 dBFS), compared with its cue."""
    x, sr = sf.read(os.path.join(build, 'stem_vo.wav'), dtype='float64')
    m = x.mean(1)
    win = int(0.005 * sr)
    n = len(m) // win
    db = 20 * np.log10(np.sqrt((m[:n * win].reshape(n, win) ** 2).mean(1)) + 1e-9)
    out = []
    for i, p in enumerate(C.PHRASES):
        a = int(p['t0'] / 0.005)
        b = int(min(p['t1'], C.DUR) / 0.005)
        seg = db[a:b]
        on = np.where(seg > -40)[0]
        onset = (a + on[0]) * 0.005 if len(on) else None
        last = (a + on[-1] + 1) * 0.005 if len(on) else None
        out.append({'i': i, 'cue': p['t0'], 'onset': round(onset, 3) if onset is not None else None,
                    'offset': round(last, 3) if last is not None else None,
                    'delta_ms': round((onset - p['t0']) * 1000) if onset is not None else None, 'text': p['text']})
    return out


def sfx_levels(build):
    """K-weighted momentary (400 ms) loudness of each SFX on the SFX stem vs the VO's integrated loudness."""
    import pyloudnorm as pyln
    vo, sr = sf.read(os.path.join(build, 'stem_vo.wav'), dtype='float64')
    sfx, _ = sf.read(os.path.join(build, 'stem_sfx.wav'), dtype='float64')
    meter = pyln.Meter(sr)
    vl = meter.integrated_loudness(vo)
    res = []
    for ev in C.SFX:
        a = max(0, int((ev['t'] - 0.2) * sr))
        best = -120
        for k in range(0, int(0.5 * sr), int(0.05 * sr)):
            seg = sfx[a + k:a + k + int(0.4 * sr)]
            if len(seg) < int(0.4 * sr):
                break
            try:
                l = meter.integrated_loudness(seg)
            except Exception:
                continue
            best = max(best, l)
        res.append({'t': ev['t'], 'kind': ev['kind'], 'momentary_lufs': round(best, 1), 'below_vo_db': round(vl - best, 1)})
    return {'vo_integrated_lufs': round(vl, 2), 'events': res,
            'pass': all(14.0 <= r['below_vo_db'] <= 18.0 for r in res)}


def captions_check(caps):
    meta = json.load(open(os.path.join(caps, 'captions.json')))
    script = [p['text'] for p in C.PHRASES]
    texts = [m['text'] for m in meta]
    must = ['माँ', 'धोऊँगा', 'कॉन्टेक्स्ट', 'अंदाज़ा', 'आएगा']
    joined = ' '.join(texts)
    found = {w: joined.count(w) for w in must}
    cues_ok = all(abs(m['t0'] - p['t0']) < 1e-9 and abs(m['t1'] - p['t1']) < 1e-9 for m, p in zip(meta, C.PHRASES))
    words = sum(len(t.split()) for t in texts)
    return {'captions': len(meta), 'exact_text_match': texts == script, 'words': words, 'required_spellings': found,
            'cue_times_match': cues_ok, 'max_lines': max(m['lines'] for m in meta),
            'all_inside_safe_area': all(m.get('inside_safe') for m in meta),
            'boxes': [m['bbox_abs'] for m in meta], 'pass': texts == script and words == 71 and all(found.values()) and cues_ok}


def main():
    mp4, qa, build, caps = sys.argv[1:5]
    os.makedirs(qa, exist_ok=True)
    R = {}
    R['probe'] = probe(mp4)
    print('probe', json.dumps(R['probe'], indent=1))
    # frames: contact sheet (every 0.5 s + last), and both sides of every cut
    times = [round(0.25 + 0.5 * k, 2) for k in range(56)] + [27.98]
    fr = decode_frames(mp4, os.path.join(qa, 'frames'), times)
    sheet(fr, os.path.join(qa, 'contact-sheet.jpg'), 8, labels=[f'{t:.2f}s' for t in times])
    cut_t = []
    for s in C.SHOTS[1:]:
        cut_t += [round(s['t0'] - 1 / C.FPS, 4), s['t0']]
    cf = decode_frames(mp4, os.path.join(qa, 'cuts'), cut_t)
    sheet(cf, os.path.join(qa, 'cuts-sheet.jpg'), 6, labels=[f'{t:.3f}s' for t in cut_t])
    R['picture'] = picture_scan(mp4)
    print('picture', json.dumps(R['picture'], indent=1))
    R['audio'], wav = audio_checks(mp4, qa)
    print('audio', json.dumps(R['audio'], indent=1))
    R['cue_onsets'] = cue_onsets(build)
    R['sfx_levels'] = sfx_levels(build)
    print('sfx', json.dumps(R['sfx_levels'], indent=1))
    R['captions'] = captions_check(caps)
    print('captions', json.dumps({k: v for k, v in R['captions'].items() if k != 'boxes'}, ensure_ascii=False, indent=1))
    json.dump(R, open(os.path.join(qa, 'qa.json'), 'w'), ensure_ascii=False, indent=1)
    for o in R['cue_onsets']:
        print(f"  cue {o['cue']:5.2f} onset {o['onset']} ({o['delta_ms']:+d} ms) end {o['offset']}  {o['text']}")


if __name__ == '__main__':
    main()
