"""Frame-by-frame QA of the final MP4, forward and backward, against the rendered masters.

usage: PYTHONPATH=prod python qa_deep.py FINAL.mp4 OUT.json

Forward pass (first -> last): per-frame luma, consecutive-frame MAD, luma steps, black / blank / frozen frames.
Backward pass (last -> first): the same differences recomputed in reverse order, plus a single-frame pop test
(a frame that differs from both neighbours while the neighbours agree with each other).
Master check: every decoded frame is compared with its own source PNG, and at every chunk seam / re-render edge also
with the neighbouring PNGs. That proves frame order and count (no dropped, duplicated or shifted frames), so the
picture stays on the score's timing.
Progress goes to stderr so an interrupted run shows how far it got.
"""
import json
import subprocess
import sys
import time
from multiprocessing import Pool

import numpy as np
from PIL import Image

ROOT = '/projects/sandbox/.scratch'
FF = ROOT + '/bin/ffmpeg'
W, H, NF, FPS = 1080, 1920, 1005, 30
T0 = time.time()


def log(msg):
    print('[%6.1fs] %s' % (time.time() - T0, msg), file=sys.stderr, flush=True)


def decode(mp4, fmt, ch):
    p = subprocess.Popen([FF, '-v', 'error', '-i', mp4, '-map', '0:v:0', '-f', 'rawvideo', '-pix_fmt', fmt, '-'],
                         stdout=subprocess.PIPE)
    n = W * H * ch
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        a = np.frombuffer(b, np.uint8)
        yield a.reshape(H, W, ch) if ch > 1 else a.reshape(H, W)
    p.wait()


def master(fi):
    return np.asarray(Image.open(f'{ROOT}/ek/render/f{fi:05d}.png').convert('RGB'))


def psnr(a, b):
    m = np.mean((a.astype(np.float32) - b.astype(np.float32)) ** 2)
    return 99.0 if m == 0 else float(10 * np.log10(255.0 ** 2 / m))


def mad(a, b):
    return float(np.abs(a.astype(np.int16) - b.astype(np.int16)).mean())


def main():
    mp4, out = sys.argv[1], sys.argv[2]
    R = {'file': mp4}
    G = np.empty((NF + 5, H, W), np.uint8)
    n = 0
    for fr in decode(mp4, 'gray', 1):
        G[n] = fr
        n += 1
    G = G[:n]
    R['frames_decoded'] = int(n)
    log('decoded %d gray frames' % n)
    # per-frame stats one frame at a time (a whole-array float std would need ~17 GB)
    mean = np.array([float(G[i].mean(dtype=np.float64)) for i in range(n)])
    std = np.array([float(G[i].astype(np.float32).std()) for i in range(n)])
    # ---- forward pass
    fwd = np.array([mad(G[i + 1], G[i]) for i in range(n - 1)])
    step = np.diff(mean) / np.maximum(mean[:-1], 1) * 100
    log('forward pass done')
    # ---- backward pass, with the skip-one difference for single-frame pops
    bwd = np.zeros(n - 1)
    skip = np.zeros(n)
    for i in range(n - 1, 0, -1):
        bwd[i - 1] = mad(G[i - 1], G[i])
        if i < n - 1:
            skip[i] = mad(G[i + 1], G[i - 1])
    log('backward pass done')
    R['forward_backward_mad_identical'] = bool(np.allclose(fwd, bwd))
    pops = []
    for i in range(1, n - 1):
        a, b, s = fwd[i - 1], fwd[i], skip[i]
        if min(a, b) > 4.0 and min(a, b) > 2.5 * max(s, 0.5):
            pops.append({'frame': i, 'mad_prev': round(float(a), 2), 'mad_next': round(float(b), 2),
                         'mad_prev_to_next': round(float(s), 2)})
    R['single_frame_pops'] = pops
    med = np.array([np.median(np.concatenate([fwd[max(0, i - 10):i], fwd[i + 1:i + 11]])) for i in range(n - 1)])
    R['mad'] = {'median': round(float(np.median(fwd)), 3), 'p95': round(float(np.percentile(fwd, 95)), 3),
                'max': round(float(fwd.max()), 3), 'frame_of_max': int(np.argmax(fwd) + 1)}
    R['mad_spikes_vs_local_median'] = [
        {'frame': int(i + 1), 'mad': round(float(fwd[i]), 2), 'local_median': round(float(med[i]), 2)}
        for i in range(n - 1) if fwd[i] > 6.0 and fwd[i] > 3.0 * med[i]]
    order = np.argsort(-np.abs(step))[:12]
    R['largest_luma_steps_pct'] = [{'frame': int(i + 1), 'step_pct': round(float(step[i]), 2),
                                    'luma': [round(float(mean[i]), 1), round(float(mean[i + 1]), 1)]}
                                   for i in sorted(order)]
    R['black_frames'] = [int(i) for i in np.nonzero(mean < 10)[0]]
    R['blank_flat_frames'] = [int(i) for i in np.nonzero(std < 3)[0]]
    R['frozen_frames'] = [int(i + 1) for i in np.nonzero(fwd < 0.05)[0]]
    R['luma_mean_range'] = [round(float(mean.min()), 2), round(float(mean.max()), 2)]
    R['chunk_seams'] = [{'between': [c - 1, c], 'mad': round(float(fwd[c - 1]), 3),
                         'local_median': round(float(med[c - 1]), 3), 'luma_step_pct': round(float(step[c - 1]), 2)}
                        for c in range(100, 1001, 100)]

    def win(a, b):
        return [{'frame': int(i + 1), 'mad': round(float(fwd[i]), 2), 'luma_step_pct': round(float(step[i]), 2)}
                for i in range(a - 1, b)]
    R['transitions'] = {'portal_open_f294': win(291, 297), 'entry_exposure_f357': win(352, 362),
                        'walk_cloth_f373_374': win(369, 378), 'orbit_f452_455': win(448, 458),
                        'rerender_edges_f601_602_f615_616_f657_658': win(600, 603) + win(614, 617) + win(656, 659),
                        'rerender_edge_f825_826': win(824, 827), 'exit_exposure_f850': win(845, 855),
                        'canvas_reform_f911_912': win(906, 915)}
    R['loop'] = {'mad_f1004_to_f0': round(mad(G[-1], G[0]), 3),
                 'median_consecutive_mad': round(float(np.median(fwd)), 3),
                 'luma_f1004_f0': [round(float(mean[-1]), 2), round(float(mean[0]), 2)]}
    del G
    np.save(out[:-5] + '_curves.npy', np.stack([np.r_[fwd, 0], np.r_[step, 0], mean, std, skip], 1))
    json.dump(R, open(out, 'w'), indent=1)  # partial result (luma passes) in case the master check is interrupted
    log('luma passes written')
    # ---- every decoded frame vs its master PNG; neighbours too at seams / re-render edges
    spots = set(range(50, NF - 1, 50)) | {99, 100, 199, 200, 293, 294, 299, 300, 399, 400, 499, 500, 599, 600, 601,
                                          602, 615, 616, 657, 658, 699, 700, 799, 800, 825, 826, 899, 900, 910, 911}
    ps, mis = [], []
    with Pool(6) as pool:
        it = pool.imap(master, range(NF), chunksize=4)
        cache = {}
        for i, fr in enumerate(decode(mp4, 'rgb24', 3)):
            m = next(it)
            cache[i] = m
            own = psnr(fr, m)
            ps.append(own)
            if i in spots and 0 < i < NF - 1:
                prv, nxt = psnr(fr, cache[i - 1]), psnr(fr, master(i + 1))
                if not (own > prv and own > nxt):
                    mis.append({'frame': i, 'own': round(own, 2), 'prev': round(prv, 2), 'next': round(nxt, 2)})
            cache.pop(i - 1, None)
            if i % 200 == 0:
                log('master check frame %d' % i)
    ps = np.array(ps)
    R['decoded_vs_master_psnr_db'] = {'frames_compared': int(len(ps)), 'min': round(float(ps.min()), 2),
                                      'median': round(float(np.median(ps)), 2), 'frame_of_min': int(np.argmin(ps)),
                                      'frames_below_35db': [int(i) for i in np.nonzero(ps < 35)[0]]}
    R['frame_alignment_checks'] = {'frames_checked': sorted(spots), 'misaligned': mis}
    R['complete'] = True
    json.dump(R, open(out, 'w'), indent=1)
    np.save(out[:-5] + '_psnr.npy', ps)
    log('done')
    print(json.dumps({k: R[k] for k in R if k not in ('transitions', 'chunk_seams', 'frame_alignment_checks')},
                     indent=1))


if __name__ == '__main__':
    main()
