"""Benchmark at full resolution (1080x1920) on a representative segment, against the repo's premium references.

1. render speed (s/frame) at the candidate temporal-sample counts, on frames with a rewind (the heaviest path)
2. sample convergence: SSIM/PSNR of N samples vs a 32-sample reference on moving frames
3. encode quality: libx264 candidates vs the lossless render (VMAF, SSIM, PSNR, bitrate)
Writes build/bench/benchmark.json"""
import json
import pathlib
import subprocess
import sys
import time
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import render as R  # noqa: E402
from core import BUILD, FPS, H, W  # noqa: E402

FF, FP = R.FFMPEG, R.FFPROBE
OUT = BUILD / 'bench'
SEG = (300, 420)          # 10.0-14.0 s: the second-hand rewind, the cup: rewind look, macro detail, captions


def work(args):
    f, n = args
    return f, R.frame(f, n)


def ssim(a, b):
    import cv2
    a = cv2.cvtColor(a, cv2.COLOR_RGB2GRAY).astype(np.float64)
    b = cv2.cvtColor(b, cv2.COLOR_RGB2GRAY).astype(np.float64)
    C1, C2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mu1, mu2 = cv2.GaussianBlur(a, (11, 11), 1.5), cv2.GaussianBlur(b, (11, 11), 1.5)
    s1 = cv2.GaussianBlur(a * a, (11, 11), 1.5) - mu1 ** 2
    s2 = cv2.GaussianBlur(b * b, (11, 11), 1.5) - mu2 ** 2
    s12 = cv2.GaussianBlur(a * b, (11, 11), 1.5) - mu1 * mu2
    m = ((2 * mu1 * mu2 + C1) * (2 * s12 + C2)) / ((mu1 ** 2 + mu2 ** 2 + C1) * (s1 + s2 + C2))
    return float(m.mean())


def psnr(a, b):
    mse = np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2)
    return float(10 * np.log10(255 ** 2 / max(mse, 1e-9)))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    res = {'resolution': f'{W}x{H}', 'fps': FPS, 'segment_frames': list(SEG), 'cpu': '8 vCPU Xeon 8488C, no GPU'}
    # ---- 1. speed
    speed = {}
    with Pool(8) as pool:
        for n in (6, 12, 16):
            fs = [(f, n) for f in range(SEG[0], SEG[1])]
            t0 = time.time()
            frames = dict(pool.imap(work, fs, chunksize=1))
            dt = time.time() - t0
            speed[n] = {'wall_s': round(dt, 2), 'sec_per_frame_wall': round(dt / len(fs), 3),
                        'sec_per_frame_per_worker': round(dt / len(fs) * 8, 3),
                        'projected_full_render_min': round(dt / len(fs) * R.NF / 60, 1)}
            print('samples', n, speed[n], flush=True)
            if n == 16:
                lossless = frames
    res['speed'] = speed
    # ---- 2. convergence on moving frames (the rewind sweep, the cup, the run, the slip)
    probe = [318, 345, 465, 560, 1530, 2085]
    conv = {}
    with Pool(8) as pool:
        ref = dict(pool.imap(work, [(f, 32) for f in probe]))
        for n in (1, 6, 12, 16):
            got = dict(pool.imap(work, [(f, n) for f in probe]))
            conv[n] = {'ssim_vs_32': round(min(ssim(got[f], ref[f]) for f in probe), 5),
                       'psnr_vs_32_db': round(min(psnr(got[f], ref[f]) for f in probe), 2)}
            print('convergence', n, conv[n], flush=True)
    res['convergence_worst_of_6_moving_frames'] = conv
    # ---- 3. encode candidates vs the lossless 16-sample render
    raw = OUT / 'seg_lossless.mkv'
    enc = subprocess.Popen([FF, '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                            '-i', '-', '-c:v', 'ffv1', '-level', '3', '-g', '1', '-pix_fmt', 'bgr0', str(raw)],
                           stdin=subprocess.PIPE)
    for f in range(SEG[0], SEG[1]):
        enc.stdin.write(lossless[f].tobytes())
    enc.stdin.close()
    enc.wait()
    cands = []
    for crf, preset in ((18, 'slow'), (16, 'slow'), (14, 'slow'), (12, 'slow')):
        mp4 = OUT / f'seg_crf{crf}_{preset}.mp4'
        t0 = time.time()
        subprocess.run([FF, '-v', 'error', '-y', '-i', str(raw), '-vf', 'scale=out_color_matrix=bt709:out_range=tv',
                        '-c:v', 'libx264', '-preset', preset, '-crf', str(crf), '-profile:v', 'high', '-pix_fmt', 'yuv420p',
                        '-tune', 'film', '-x264-params', 'keyint=60:min-keyint=30:aq-mode=3',
                        '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709',
                        str(mp4)], check=True)
        et = time.time() - t0
        br = float(subprocess.run([FP, '-v', 'error', '-show_entries', 'format=bit_rate', '-of', 'csv=p=0', str(mp4)],
                                  capture_output=True, text=True).stdout.strip())
        log = OUT / f'vmaf_crf{crf}.json'
        p = subprocess.run([FF, '-hide_banner', '-i', str(mp4), '-i', str(raw), '-lavfi',
                            '[0:v]setpts=PTS-STARTPTS,format=yuv420p[d];[1:v]setpts=PTS-STARTPTS,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[r];'
                            f'[d][r]libvmaf=log_fmt=json:log_path={log}:n_threads=8:feature=name=psnr|name=float_ssim',
                            '-f', 'null', '-'], capture_output=True, text=True)
        try:
            m = json.load(open(log))['pooled_metrics']
            vm = {'vmaf_mean': round(m['vmaf']['mean'], 2), 'vmaf_min': round(m['vmaf']['min'], 2),
                  'ssim_mean': round(m['float_ssim']['mean'], 5), 'psnr_y_mean': round(m['psnr_y']['mean'], 2)}
        except Exception as e:
            vm = {'error': str(e), 'stderr': p.stderr[-400:]}
        row = {'crf': crf, 'preset': preset, 'video_kbps': round(br / 1000), 'encode_s': round(et, 1),
               'bits_per_pixel': round(br / (W * H * FPS), 4), **vm}
        cands.append(row)
        print('encode', row, flush=True)
    res['encode_candidates'] = cands
    res['repo_references'] = {
        'zipper-sfx-only (2026-12-26)': {'video_kbps': 5317, 'audio_kbps': 195, 'note': 'rendered 720x1280, Lanczos-upscaled',
                                          'bits_per_pixel': round(5316614 / (W * H * FPS), 4), 'lufs': -14.2, 'tp': -1.9},
        'otter-rock (2026-12-25)': {'video_kbps': 4561, 'audio_kbps': 197, 'note': '360x640 art grid x3 nearest',
                                     'bits_per_pixel': round(4560643 / (W * H * FPS), 4), 'lufs': -15.0},
        'master.py (What If pipeline)': {'audio': 'AAC 256 kb/s', 'lufs': -14.0, 'tp': -1.5},
    }
    json.dump(res, open(OUT / 'benchmark.json', 'w'), indent=1)
    print('wrote', OUT / 'benchmark.json')


if __name__ == '__main__':
    main()
