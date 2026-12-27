"""Chunked, resumable, verified full-quality render of the Cancel composition (1080 x 1920, 30 fps, 2700 frames).

python render_chunks.py <chunk> [<chunk> ...]     render and verify these chunks (0..8), skipping verified ones
python render_chunks.py verify                     re-verify every chunk and print a table
python render_chunks.py --force <chunk>            re-render a chunk even if it passed (after a fix)

Each chunk is 300 frames rendered by Remotion to lossless PNG (image format png, scale 1, no JPEG step), then every
frame is decoded and checked: count, 1080 x 1920 RGB, not blank (mean luma), not identical to its neighbour by
accident (all-zero diff across the whole chunk), plus a sha256 per frame. A chunk is only marked done
(done.json) when all checks pass, so an interrupted render resumes at the first unverified chunk.
Run from studio/. Frames go to $CANCEL_FRAMES (default /root/.cache/cancel/frames), outside the repo.
"""
import hashlib, json, os, pathlib, shutil, subprocess, sys, time

import numpy as np
from PIL import Image

FR = pathlib.Path(os.environ.get('CANCEL_FRAMES', '/root/.cache/cancel/frames'))
TOTAL, CH = 2700, 300
W, H = 1080, 1920
CONC = os.environ.get('CANCEL_CONCURRENCY', '8')


def chunk_range(k):
    return k * CH, min(TOTAL, (k + 1) * CH) - 1


def verify(k):
    a, b = chunk_range(k)
    d = FR / f'chunk{k}'
    rep = {'chunk': k, 'frames': f'{a}-{b}', 'ok': False, 'problems': []}
    if not d.is_dir():
        rep['problems'].append('missing dir')
        return rep
    files = [d / f'f{n:04d}.png' for n in range(a, b + 1)]
    missing = [f.name for f in files if not f.exists()]
    if missing:
        rep['problems'].append(f'missing {len(missing)} frames, first {missing[:3]}')
        return rep
    lum, hashes, prev, zero_diffs = [], {}, None, 0
    for f in files:
        raw = f.read_bytes()
        hashes[f.name] = hashlib.sha256(raw).hexdigest()
        im = Image.open(f)
        if im.size != (W, H):
            rep['problems'].append(f'{f.name} size {im.size}')
            continue
        arr = np.asarray(im.convert('RGB').resize((270, 480)), dtype=np.float32)
        lum.append(float(arr.mean()))
        if prev is not None and float(np.abs(arr - prev).mean()) == 0.0:
            zero_diffs += 1
        prev = arr
    rep.update({'mean_luma_min': round(min(lum), 1), 'mean_luma_max': round(max(lum), 1), 'identical_neighbours': zero_diffs,
                'bytes': sum(f.stat().st_size for f in files)})
    if min(lum) < 8:
        rep['problems'].append(f'near-black frame (mean luma {min(lum):.1f})')
    if zero_diffs > CH * 0.5:
        rep['problems'].append(f'{zero_diffs} identical neighbours: frozen?')
    rep['ok'] = not rep['problems']
    if rep['ok']:
        json.dump({**rep, 'sha256': hashes, 'verified_at': time.strftime('%Y-%m-%d %H:%M:%S')}, open(d / 'done.json', 'w'), indent=0)
    return rep


def render(k, force=False):
    a, b = chunk_range(k)
    d = FR / f'chunk{k}'
    if not force and (d / 'done.json').exists():
        rep = verify(k)
        if rep['ok']:
            print(f'chunk {k} ({a}-{b}) already verified, skipping')
            return rep
    tmp = FR / f'chunk{k}_tmp'
    shutil.rmtree(tmp, ignore_errors=True)
    t0 = time.time()
    cmd = ['npx', 'remotion', 'render', 'src/index.ts', 'Cancel', str(tmp), '--sequence', '--image-format=png', f'--frames={a}-{b}',
           f'--concurrency={CONC}', '--scale=1', '--image-sequence-pattern=f[frame].[ext]', '--log=error']
    subprocess.run(cmd, check=True)
    dt = time.time() - t0
    # Remotion pads [frame] to the width of the range's largest number: normalise to 4 digits
    for p in tmp.glob('f*.png'):
        n = int(p.stem[1:])
        p.rename(tmp / f'f{n:04d}.png')
    shutil.rmtree(d, ignore_errors=True)
    tmp.rename(d)
    rep = verify(k)
    rep['render_wall_s'] = round(dt, 1)
    rep['s_per_frame'] = round(dt / (b - a + 1), 3)
    if rep['ok']:
        j = json.load(open(d / 'done.json'))
        j.update({'render_wall_s': rep['render_wall_s'], 's_per_frame': rep['s_per_frame']})
        json.dump(j, open(d / 'done.json', 'w'), indent=0)
    print(json.dumps({x: rep[x] for x in rep if x != 'sha256'}))
    if not rep['ok']:
        raise SystemExit(f'chunk {k} FAILED verification: {rep["problems"]}')
    return rep


if __name__ == '__main__':
    args = sys.argv[1:]
    FR.mkdir(parents=True, exist_ok=True)
    if args and args[0] == 'verify':
        for k in range((TOTAL + CH - 1) // CH):
            r = verify(k)
            print(f"chunk {k} {r['frames']:>10} ok={r['ok']} luma {r.get('mean_luma_min')}..{r.get('mean_luma_max')} {r['problems']}")
        sys.exit(0)
    force = '--force' in args
    for k in [int(x) for x in args if x != '--force']:
        render(k, force)
