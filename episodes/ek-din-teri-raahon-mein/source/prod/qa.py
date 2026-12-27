"""QA of the final MP4 with numbers.

usage: PYTHONPATH=prod python qa.py FINAL.mp4 SCORE.wav OUT.json
"""
import json
import pickle
import re
import subprocess
import sys
import wave

import numpy as np

ROOT = '/projects/sandbox/.scratch'
FF = ROOT + '/bin/ffmpeg'
FP = ROOT + '/bin/ffprobe'
W, H, NF, FPS = 1080, 1920, 1005, 30


def probe(mp4):
    r = subprocess.run([FP, '-v', 'error', '-count_frames', '-show_streams', '-show_format', '-of', 'json', mp4],
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def loudness(mp4):
    r = subprocess.run([FF, '-nostats', '-i', mp4, '-map', '0:a', '-af', 'ebur128=peak=sample+true', '-f', 'null',
                        '-'], capture_output=True, text=True)
    s = r.stderr[r.stderr.rfind('Summary:'):]
    g = lambda pat: float(re.search(pat, s, re.S).group(1))
    return {'integrated_lufs': g(r'I:\s+(-?[\d.]+) LUFS'), 'lra_lu': g(r'LRA:\s+(-?[\d.]+) LU'),
            'sample_peak_dbfs': g(r'Sample peak:\s+Peak:\s+(-?[\d.]+) dBFS'),
            'true_peak_dbtp': g(r'True peak:\s+Peak:\s+(-?[\d.]+) dBFS')}


def frames_gray(mp4):
    p = subprocess.Popen([FF, '-v', 'error', '-i', mp4, '-map', '0:v:0', '-f', 'rawvideo', '-pix_fmt', 'gray', '-'],
                         stdout=subprocess.PIPE)
    n = W * H
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        yield np.frombuffer(b, np.uint8).reshape(H, W)
    p.wait()


def scan(mp4):
    means, mad, clip_lo, clip_hi = [], [], [], []
    first = prev = None
    for f in frames_gray(mp4):
        f16 = f.astype(np.int16)
        means.append(float(f.mean()))
        clip_lo.append(float((f <= 1).mean()))
        clip_hi.append(float((f >= 254).mean()))
        if prev is not None:
            mad.append(float(np.abs(f16 - prev).mean()))
        if first is None:
            first = f16
        prev = f16
    loop_mad = float(np.abs(prev - first).mean())
    return np.array(means), np.array(mad), np.array(clip_lo), np.array(clip_hi), loop_mad, first, prev


def spikes(mad, win=10, ratio=3.0, floor=6.0):
    out = []
    for i in range(len(mad)):
        a, b = max(0, i - win), min(len(mad), i + win + 1)
        nb = np.concatenate([mad[a:i], mad[i + 1:b]])
        med = float(np.median(nb))
        if mad[i] > floor and mad[i] > ratio * med:
            out.append({'frame': i + 1, 'mad': round(float(mad[i]), 3), 'local_median': round(med, 3)})
    return out


def png_clipping():
    from PIL import Image
    hi, lo = [], []
    for fi in range(0, NF, 5):
        a = np.asarray(Image.open(f'{ROOT}/ek/render/f{fi:05d}.png').convert('RGB'))
        hi.append(float((a.max(axis=2) >= 255).mean()))
        lo.append(float((a.max(axis=2) <= 0).mean()))
    return np.array(hi), np.array(lo)


def audio_pcm(mp4):
    r = subprocess.run([FF, '-v', 'error', '-i', mp4, '-map', '0:a:0', '-f', 'f32le', '-ac', '2', '-ar', '48000', '-'],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, '<f4').reshape(-1, 2).T


def seam(x):
    d = np.abs(np.diff(x, axis=1))
    return {'samples': int(x.shape[1]), 'seam_step': round(float(np.abs(x[:, 0] - x[:, -1]).max()), 5),
            'median_step': round(float(np.median(d)), 5), 'p99_step': round(float(np.percentile(d, 99)), 5),
            'rms_first_50ms_db': round(float(20 * np.log10(np.sqrt((x[:, :2400] ** 2).mean()) + 1e-12)), 2),
            'rms_last_50ms_db': round(float(20 * np.log10(np.sqrt((x[:, -2400:] ** 2).mean()) + 1e-12)), 2)}


def cloth_check():
    import timeline as TL
    S = pickle.load(open(ROOT + '/ek/cache.pkl', 'rb'))
    st = S['dup_states']
    ks = np.array(sorted(st.keys()))
    pos, fr = [], []
    for fi in range(NF):
        tf = fi / FPS
        j = np.nonzero(np.abs(ks - (tf - TL.SHUTTER / 2)) < 1e-4)[0]
        if len(j):
            pos.append(st[ks[j[0]]])
            fr.append(fi)
    pos = np.array(pos)
    disp = np.linalg.norm(np.diff(pos, axis=0), axis=2)       # per particle, per frame (m)
    vmax = disp.max(axis=1) * FPS
    vmed = np.median(disp, axis=1) * FPS
    acc = np.abs(np.diff(vmed)) * FPS
    return {'frames_simulated': f'{fr[0]}-{fr[-1]}', 'particles': int(pos.shape[1]),
            'median_particle_speed_mps': {'min': round(float(vmed.min()), 3), 'median': round(float(np.median(vmed)), 3),
                                          'max': round(float(vmed.max()), 3)},
            'max_particle_speed_mps': round(float(vmax.max()), 3),
            'frames_with_no_motion': int((vmed < 1e-4).sum()),
            'max_frame_to_frame_change_of_median_speed_mps2': round(float(acc.max()), 2),
            'max_single_frame_jump_m': round(float(disp.max()), 4)}


def ride_check():
    import shots as SH
    import timeline as TL
    gc = SH.GlobalCam()
    ts = np.arange(int(TL.T_SIT[1] * FPS), int(gc.t_out * FPS)) / FPS
    P = np.array([gc.path.eval(t)[:3] for t in ts])
    v = np.linalg.norm(np.diff(P, axis=0), axis=1) * FPS
    a = np.abs(np.diff(v)) * FPS
    B = np.array([SH.bike_state(t)[0].t for t in ts])
    bv = np.linalg.norm(np.diff(B, axis=0), axis=1) * FPS
    ba = np.abs(np.diff(bv)) * FPS
    return {'frames': f'{int(ts[0] * FPS)}-{int(ts[-1] * FPS)}', 'bike_distance_m': round(float(np.sum(bv) / FPS), 2),
            'bike_speed_mps': {'max': round(float(bv.max()), 2), 'mean': round(float(bv.mean()), 2)},
            'bike_max_accel_mps2': round(float(ba.max()), 2),
            'camera_speed_mps': {'max': round(float(v.max()), 2), 'mean': round(float(v.mean()), 2)},
            'camera_max_accel_mps2': round(float(a.max()), 2),
            'camera_speed_relative_to_bike_mps_max': round(float(np.abs(v - bv).max()), 2)}


def main():
    mp4, wav, out = sys.argv[1], sys.argv[2], sys.argv[3]
    R = {'file': mp4}
    pr = probe(mp4)
    vs = [s for s in pr['streams'] if s['codec_type'] == 'video'][0]
    au = [s for s in pr['streams'] if s['codec_type'] == 'audio'][0]
    R['container'] = {'format': pr['format']['format_name'], 'duration_s': float(pr['format']['duration']),
                      'size_bytes': int(pr['format']['size']), 'bit_rate_bps': int(pr['format']['bit_rate'])}
    R['video'] = {k: vs.get(k) for k in ('codec_name', 'profile', 'level', 'width', 'height', 'pix_fmt', 'color_space',
                                         'color_primaries', 'color_transfer', 'color_range', 'r_frame_rate',
                                         'avg_frame_rate', 'nb_read_frames', 'duration', 'bit_rate')}
    R['audio'] = {k: au.get(k) for k in ('codec_name', 'profile', 'sample_rate', 'channels', 'channel_layout',
                                         'duration', 'bit_rate')}
    R['loudness'] = loudness(mp4)
    means, mad, clo, chi, loop_mad, f0, f1 = scan(mp4)
    R['frames_decoded'] = int(len(means))
    R['black_frames'] = [int(i) for i in np.nonzero(means < 10)[0]]
    R['frozen_or_duplicate_frames'] = [int(i + 1) for i in np.nonzero(mad < 0.05)[0]]
    R['luma_mean'] = {'min': round(float(means.min()), 2), 'max': round(float(means.max()), 2)}
    R['luma_clipping_fraction'] = {'max_crushed_black': round(float(clo.max()), 5),
                                   'max_blown_white': round(float(chi.max()), 5),
                                   'frame_of_max_blown_white': int(np.argmax(chi))}
    ph, pl = png_clipping()
    R['rgb_master_clipping_fraction_every_5th_frame'] = {'max_any_channel_255': round(float(ph.max()), 5),
                                                         'mean_any_channel_255': round(float(ph.mean()), 6),
                                                         'max_all_channels_0': round(float(pl.max()), 5)}
    R['consecutive_frame_mad'] = {'median': round(float(np.median(mad)), 3), 'p95': round(float(np.percentile(mad, 95)), 3),
                                  'max': round(float(mad.max()), 3), 'frame_of_max': int(np.argmax(mad) + 1)}
    R['pop_spikes'] = spikes(mad)
    R['loop'] = {'mad_last_vs_first': round(loop_mad, 3), 'median_consecutive_mad': round(float(np.median(mad)), 3),
                 'ratio': round(loop_mad / float(np.median(mad)), 3)}
    import timeline as TL
    m0, m1 = int((TL.T_MORPH - 0.5) * FPS), int((TL.T_MORPH_END + 0.5) * FPS)
    R['morph_window'] = {'frames': f'{m0}-{m1}', 'mad_median': round(float(np.median(mad[m0:m1])), 3),
                         'mad_max': round(float(mad[m0:m1].max()), 3),
                         'max_over_local_median': round(float(max(mad[i] / np.median(mad[max(0, i - 10):i + 11])
                                                                  for i in range(m0, m1))), 3)}
    sw = int(round(TL.T_PORTAL_SWITCH * FPS))
    R['portal_switch'] = {'frame': sw, 'mad_around': [round(float(x), 3) for x in mad[sw - 3:sw + 3]]}
    x = audio_pcm(mp4)
    R['audio_seam_decoded_mp4'] = seam(x)
    with wave.open(wav) as w:
        xw = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2).T / 32768.0
    R['audio_seam_master_wav'] = seam(xw)
    R['cloth'] = cloth_check()
    R['ride'] = ride_check()
    json.dump(R, open(out, 'w'), indent=1)
    np.save(out[:-5] + '_mad.npy', mad)
    print(json.dumps(R, indent=1))


if __name__ == '__main__':
    main()
