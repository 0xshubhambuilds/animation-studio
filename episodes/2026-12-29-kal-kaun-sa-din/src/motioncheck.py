"""Flag motion pops: per-frame mean absolute difference inside each shot, spikes vs the local median.

usage: python motioncheck.py FRAMES_DIR [--sheet OUT.jpg]
"""
import glob
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cues as C  # noqa: E402


def shot_of(f):
    t = (f - 1) / C.FPS
    for s in C.SHOTS:
        if s['t0'] <= t < s['t1']:
            return s['id']
    return 8


def main():
    d = sys.argv[1]
    files = sorted(glob.glob(os.path.join(d, 'f*.png')))
    prev = None
    rows = []
    for fn in files:
        f = int(os.path.basename(fn)[1:5])
        a = np.asarray(Image.open(fn).convert('L').resize((108, 192)), np.float32)
        if prev is not None and shot_of(f) == shot_of(f - 1):
            rows.append((f, float(np.abs(a - prev).mean())))
        prev = a
    vals = np.array([r[1] for r in rows])
    out = []
    for i, (f, v) in enumerate(rows):
        lo, hi = max(0, i - 6), min(len(rows), i + 7)
        med = float(np.median(vals[lo:hi]))
        if v > max(2.2, 2.6 * med):
            out.append({'frame': f, 't': round((f - 1) / C.FPS, 3), 'shot': shot_of(f), 'mad': round(v, 2), 'local_median': round(med, 2)})
    print(json.dumps({'frames': len(files), 'pairs': len(rows), 'median_mad': round(float(np.median(vals)), 2),
                      'max_mad': round(float(vals.max()), 2), 'spikes': out}, indent=1))


if __name__ == '__main__':
    main()
