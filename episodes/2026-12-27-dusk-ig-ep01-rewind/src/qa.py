"""QA of the delivered MP4, forward and backward. Writes build/qa/qa.json plus contact sheets.

Picture
  - decodes every frame (full res), forward pass: mean luma, frame-to-frame difference, black frames, frozen runs
  - backward pass: reads the frames end-to-start and re-checks the cut list and every non-cut jump (a pop in
    continuity shows as a jump that is not at a planned cut)
  - encode fidelity: VMAF / SSIM / PSNR of the MP4 against the lossless chunks, every frame
  - caption sync: Whisper word onsets on the delivered audio vs the caption word onsets
  - safe margins: rendered text boxes (from the chunk manifests) inside the IG safe area
Sound: ebur128 integrated / true peak / LRA, silence detect, A/V offset vs the master
Sheets: contact-sheet-final.jpg (every 1 s + last frame, labelled), contact-sheet-reverse.jpg (end to start)"""
import hashlib
import json
import math
import pathlib
import re
import subprocess
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from core import BUILD, ROOT, SAFE  # noqa: E402

FF, FP = '/projects/sandbox/.bin/ffmpeg', '/projects/sandbox/.bin/ffprobe'
MP4 = ROOT / 'deliver' / 'dusk-ig-ep01-rewind.mp4'
OUT = BUILD / 'qa'
W, H, FPS = 1080, 1920, 30


def frames_iter(path, w=W, h=H):
    p = subprocess.Popen([FF, '-v', 'error', '-i', str(path), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{w}x{h}', '-'],
                         stdout=subprocess.PIPE, bufsize=10 ** 8)
    n = w * h * 3
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        yield np.frombuffer(b, np.uint8).reshape(h, w, 3)
    p.wait()


def frames_iter_seek(path, t, count, w=W, h=H):
    p = subprocess.Popen([FF, '-v', 'error', '-ss', f'{t:.4f}', '-i', str(path), '-frames:v', str(count),
                          '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE, bufsize=10 ** 8)
    nb = w * h * 3
    while True:
        b = p.stdout.read(nb)
        if len(b) < nb:
            break
        yield np.frombuffer(b, np.uint8).reshape(h, w, 3)
    p.wait()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    import cv2
    from PIL import Image, ImageDraw, ImageFont
    sys.path.insert(0, str(pathlib.Path(__file__).parent))
    import shots as SH
    q = {'file': MP4.name}
    info = json.loads(subprocess.run([FP, '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(MP4)],
                                     capture_output=True, text=True).stdout)
    v = next(s for s in info['streams'] if s['codec_type'] == 'video')
    a = next(s for s in info['streams'] if s['codec_type'] == 'audio')
    q['probe'] = {'size_bytes': int(info['format']['size']), 'duration_s': float(info['format']['duration']),
                  'video': f"{v['codec_name']} {v['profile']} L{v['level']} {v['width']}x{v['height']} {v['r_frame_rate']} "
                           f"{v['pix_fmt']} {v.get('color_space')} {int(v['bit_rate']) / 1e6:.2f} Mb/s",
                  'video_frames': int(v['nb_frames']), 'video_start': float(v['start_time']),
                  'audio': f"{a['codec_name']} {a['profile']} {a['sample_rate']} Hz {a['channels']} ch {int(a['bit_rate']) / 1e3:.0f} kb/s",
                  'audio_start': float(a['start_time'])}
    # ---------------------------------------------------------------- forward pass (full res)
    cuts = sorted(set(int(math.ceil(s['t0'] * FPS - 1e-9)) for s in SH.SHOTS))   # first frame of each shot
    # designed in-shot events that change most of the frame in one step
    events = {'flash: the 84 lands': (61.95, 62.25), 'impact flash + crack + shake: the watch breaks': (69.35, 69.55),
              'backcloths whip in (0.28 s flies)': (26.15, 27.2), 'backcloth flies in': (25.1, 25.7),
              'curtain': (44.4, 46.95)}
    lum, diff, thumbs, md5f = [], [], {}, []
    prev = None
    sheet_frames = set(range(0, 2700, 30)) | {2699}
    for i, fr in enumerate(frames_iter(MP4)):
        md5f.append(hashlib.md5(fr.tobytes()).hexdigest())
        g = cv2.cvtColor(fr, cv2.COLOR_RGB2GRAY).astype(np.float32)
        lum.append(float(g.mean()))
        if prev is not None:
            diff.append(float(np.abs(g - prev).mean()))
        prev = g
        if i in sheet_frames:
            thumbs[i] = cv2.resize(fr, (216, 384), interpolation=cv2.INTER_AREA)
    n = len(lum)
    diff = np.array(diff)
    black = [i for i, l in enumerate(lum) if l < 16]
    # frozen: runs of >= 10 identical-looking frames (diff < 0.05) outside the end-card hold
    frozen_runs, run = [], 0
    for i, d in enumerate(diff, start=1):
        run = run + 1 if d < 0.05 else 0
        if run == 10:
            frozen_runs.append(i - 9)
    q['forward'] = {'frames_decoded': n, 'mean_luma_min': round(min(lum), 1), 'mean_luma_max': round(max(lum), 1),
                    'black_frames_lt16': black, 'frozen_runs_ge10_frames': frozen_runs,
                    'min_consecutive_diff': round(float(diff.min()), 3), 'median_consecutive_diff': round(float(np.median(diff)), 3),
                    'frames_with_diff_lt_0.05': int((diff < 0.05).sum())}
    # ---------------------------------------------------------------- backward pass: jumps that are not planned cuts
    # an independent decode end-to-start: seek to each 2 s GOP from the last one back to the first, decode it alone,
    # walk its frames backwards, and require every frame to be bit-identical to the forward decode
    med = float(np.median(diff))
    gop = 60
    mism, decoded_back, jumps = [], 0, []
    prevb = None
    for g0 in range(((n - 1) // gop) * gop, -1, -gop):
        fr_list = list(frames_iter_seek(MP4, g0 / FPS, min(gop, n - g0)))
        for k in range(len(fr_list) - 1, -1, -1):
            f = g0 + k
            fr = fr_list[k]
            decoded_back += 1
            if hashlib.md5(fr.tobytes()).hexdigest() != md5f[f]:
                mism.append(f)
            gb = cv2.cvtColor(fr, cv2.COLOR_RGB2GRAY).astype(np.float32)
            if prevb is not None:
                d = float(np.abs(gb - prevb).mean())          # difference between frame f+1 and frame f
                ff = f + 1
                if d > max(18.0, med * 8) and ff not in cuts:
                    why = next((k2 for k2, (a, b) in events.items() if a <= ff / FPS <= b), None)
                    jumps.append({'frame': ff, 't': round(ff / FPS, 3), 'diff': round(d, 1), 'explained_by': why})
            prevb = gb
    cut_diffs = {c: round(float(diff[c - 1]), 1) for c in cuts if 0 < c < n}
    q['backward'] = {'decode': 'GOP by GOP from the end (45 independent seeks), frames walked end to start',
                     'frames_decoded': decoded_back, 'frames_not_bit_identical_to_forward': len(mism),
                     'planned_cuts': len(cuts) - 1, 'jumps_not_at_a_cut': jumps,
                     'unexplained_jumps': [j for j in jumps if not j['explained_by']],
                     'note': 'jump = consecutive-frame difference > 8x median and > 18/255'}
    # ---------------------------------------------------------------- contact sheets (forward, reverse)
    fnt = ImageFont.truetype(str(ROOT / 'fonts' / 'PlayfairDisplay[wght].ttf'), 16)

    def sheet(order, name):
        cols = 10
        rows = math.ceil(len(order) / cols)
        im = Image.new('RGB', (cols * 216, rows * 410), (14, 4, 7))
        d = ImageDraw.Draw(im)
        for k, f in enumerate(order):
            x, y = (k % cols) * 216, (k // cols) * 410
            im.paste(Image.fromarray(thumbs[f]), (x, y))
            d.text((x + 6, y + 388), f'{f / FPS:5.2f}s  f{f}', fill=(236, 196, 104), font=fnt)
        im.save(OUT / name, quality=88)
    order = sorted(thumbs)
    sheet(order, 'contact-sheet-final.jpg')
    sheet(order[::-1], 'contact-sheet-reverse.jpg')
    # ---------------------------------------------------------------- encode fidelity vs the lossless chunks
    lst = BUILD / 'concat.txt'
    log = OUT / 'vmaf_full.json'
    subprocess.run([FF, '-hide_banner', '-v', 'error', '-i', str(MP4), '-f', 'concat', '-safe', '0', '-i', str(lst), '-lavfi',
                    '[0:v]settb=1/30,setpts=N,format=yuv420p[d];[1:v]settb=1/30,setpts=N,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[r];'
                    f'[d][r]libvmaf=log_fmt=json:log_path={log}:n_threads=8:n_subsample=1:feature=name=psnr|name=float_ssim',
                    '-f', 'null', '-'], check=True)
    vm = json.load(open(log))
    pm = vm['pooled_metrics']
    q['encode_fidelity_vs_lossless'] = {'frames': len(vm['frames']), 'vmaf_mean': round(pm['vmaf']['mean'], 2),
                                        'vmaf_min': round(pm['vmaf']['min'], 2), 'vmaf_harmonic_mean': round(pm['vmaf']['harmonic_mean'], 2),
                                        'ssim_mean': round(pm['float_ssim']['mean'], 5), 'ssim_min': round(pm['float_ssim']['min'], 5),
                                        'psnr_y_mean': round(pm['psnr_y']['mean'], 2), 'psnr_y_min': round(pm['psnr_y']['min'], 2)}
    (OUT / 'vmaf_full.json').unlink()
    # ---------------------------------------------------------------- sound
    p = subprocess.run([FF, '-hide_banner', '-nostats', '-i', str(MP4), '-map', '0:a', '-af', 'ebur128=peak=true', '-f', 'null', '-'],
                       capture_output=True, text=True).stderr
    summ = p[p.rfind('Summary:'):]
    I = float(re.search(r'I:\s+(-?[\d.]+) LUFS', summ).group(1))
    LRA = float(re.search(r'LRA:\s+(-?[\d.]+) LU', summ).group(1))
    TP = float(re.search(r'Peak:\s+(-?[\d.]+) dBFS', summ).group(1))
    p = subprocess.run([FF, '-hide_banner', '-nostats', '-i', str(MP4), '-map', '0:a', '-af', 'silencedetect=noise=-50dB:d=1.5',
                        '-f', 'null', '-'], capture_output=True, text=True).stderr
    sil = re.findall(r'silence_start: ([\d.]+)', p)
    q['audio'] = {'integrated_lufs': I, 'true_peak_dbtp': TP, 'lra_lu': LRA, 'silences_ge_1.5s_below_-50dB': sil,
                  'target': '-14 LUFS integrated (+/-0.5), true peak <= -1.0 dBTP'}
    # ---------------------------------------------------------------- A/V offset (decoded audio vs master, three points)
    import soundfile as sf
    m, sr = sf.read(str(BUILD / 'master.wav'))
    raw = subprocess.run([FF, '-v', 'error', '-i', str(MP4), '-map', '0:a', '-f', 'f32le', '-ac', '1', '-ar', '48000', '-'],
                         capture_output=True).stdout
    dec = np.frombuffer(raw, np.float32)
    offs = []
    for t0 in (1.0, 45.0, 80.0):
        a0, nn = int(t0 * sr), int(3 * sr)

        def score(k):
            return float(np.dot(dec[a0 + k:a0 + k + nn], m[a0:a0 + nn, 0]))
        b = max(range(-2000, 2000, 4), key=score)
        b = max(range(b - 4, b + 5), key=score)
        offs.append(round(b / sr * 1000, 2))
    q['av_sync'] = {'decoded_audio_vs_master_ms_at_1_45_80s': offs, 'video_start_s': float(v['start_time']),
                    'audio_start_s': float(a['start_time'])}
    # ---------------------------------------------------------------- caption sync (Whisper on the delivered audio)
    import os
    os.environ.setdefault('HF_HOME', '/projects/sandbox/.scratch/hf')
    from faster_whisper import WhisperModel
    wav = OUT / 'delivered_audio.wav'
    subprocess.run([FF, '-v', 'error', '-y', '-i', str(MP4), '-map', '0:a', '-ac', '1', '-ar', '16000', str(wav)], check=True)
    model = WhisperModel('small.en', device='cpu', compute_type='int8', cpu_threads=8)
    segs, _ = model.transcribe(str(wav), word_timestamps=True, beam_size=5)
    asr = [{'w': w.word.strip(), 's': w.start, 'e': w.end} for s in segs for w in s.words]
    wav.unlink()
    tl = json.load(open(BUILD / 'timeline.json'))
    norm = lambda x: re.sub(r"[^a-z0-9']", '', x.lower().replace('-', ''))
    import difflib
    ref = [norm(w['w']) for w in tl['words']]
    hyp = [norm(w['w']) for w in asr]
    sm = difflib.SequenceMatcher(a=ref, b=hyp, autojunk=False)
    offs_c, diffs = [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            for k in range(i2 - i1):
                offs_c.append(asr[j1 + k]['s'] - tl['words'][i1 + k]['s'])
        else:
            diffs.append({'script': ' '.join(tl['words'][i]['w'] for i in range(i1, i2)), 'heard': ' '.join(asr[j]['w'] for j in range(j1, j2))})
    offs_c = np.array(offs_c)
    q['caption_sync'] = {'words_in_script': len(ref), 'words_matched_by_asr': len(offs_c),
                         'onset_offset_ms_median': round(float(np.median(offs_c)) * 1000),
                         'onset_offset_ms_mean_abs': round(float(np.mean(np.abs(offs_c))) * 1000),
                         'onset_offset_ms_p90_abs': round(float(np.percentile(np.abs(offs_c), 90)) * 1000),
                         'within_100ms': round(float(np.mean(np.abs(offs_c) <= 0.1)) * 100, 1),
                         'asr_disagreements': diffs, 'asr_text': ' '.join(w['w'] for w in asr)}
    # ---------------------------------------------------------------- safe margins (boxes logged at render time)
    bad, nbox = [], 0
    for k in range(18):
        mm = json.load(open(BUILD / 'chunks' / f'chunk_{k:03d}.json'))
        bad += mm.get('text_outside_safe', [])
    q['safe_area'] = {'area': SAFE, 'text_boxes_outside': len(bad)}
    json.dump(q, open(OUT / 'qa.json', 'w'), indent=1)
    print(json.dumps({k: v for k, v in q.items() if k != 'caption_sync'}, indent=1))
    cs = dict(q['caption_sync'])
    cs.pop('asr_text')
    print(json.dumps(cs, indent=1))


if __name__ == '__main__':
    main()
