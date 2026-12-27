"""Paints every plate, prop and puppet piece once and caches it as PNG (build/assets/<name>.png) with its pivot in
build/assets/index.json. Re-running only paints what is missing (or what --force names).

python src/assets.py [--force name ...] [--only name ...]"""
import hashlib
import json
import sys
import time
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
import art  # noqa: E402
from core import ASSETS, PAL, from_numpy, to_numpy  # noqa: E402
from paint import paint  # noqa: E402

BEA_DRESS, BEA_RIBBON = PAL['wine'], PAL['brass_hi']
SIS_DRESS, SIS_RIBBON = (0.69, 0.52, 0.27, 1), PAL['wine']

# brush settings: plates get big strokes, puppets and props finer ones (stroke size ~ the same on screen)
PLATE = dict(radii=(26, 13, 6.5, 3.0), thresh=(0, 0.11, 0.085, 0.07), lengths=(9, 9, 7, 5))
PROP = dict(radii=(12, 6, 3.0, 1.6), thresh=(0, 0.10, 0.08, 0.06), lengths=(8, 8, 6, 4), lic_amp=0.06)
FACE = dict(radii=(10, 5, 2.6, 1.4), thresh=(0, 0.09, 0.07, 0.05), lengths=(7, 7, 5, 4), lic_amp=0.05,
            weave_amp=0.02, impasto=0.04)
FINE = dict(radii=(6, 3, 1.6, 1.0), thresh=(0, 0.08, 0.06, 0.05), lengths=(6, 6, 4, 3), lic_amp=0.04,
            weave_amp=0.015, impasto=0.03)
NONE = None                                   # drawn crisp (hands of the watch, text-bearing pieces)


def heads():
    out = {}
    for name, kw in {
        'bea17': dict(age=17, grey=0.0, expr='neutral'),
        'bea17w': dict(age=17, grey=0.0, expr='wonder'),
        'sis17': dict(age=17, grey=0.0, expr='neutral', ribbon=SIS_RIBBON, dress=SIS_DRESS),
        'sis17s': dict(age=17, grey=0.0, expr='shock', ribbon=SIS_RIBBON, dress=SIS_DRESS),
        'bea_g10': dict(age=22, grey=0.10),
        'bea_g25': dict(age=27, grey=0.25),
        'bea_g40': dict(age=32, grey=0.40),
        'bea45s': dict(age=45, grey=0.60, expr='sad'),
        'bea48': dict(age=48, grey=0.68, expr='neutral'),
        'bea61f': dict(age=61, grey=0.86, expr='fierce'),
        'bea61s': dict(age=61, grey=0.86, expr='sad'),
        'bea84z': dict(age=84, grey=1.0, expr='sleep'),
        'bea84o': dict(age=84, grey=1.0, expr='wonder'),
    }.items():
        kw.setdefault('ribbon', BEA_RIBBON)
        kw.setdefault('dress', BEA_DRESS)
        out['head_' + name] = (art.head_profile, dict(S=5.0, **kw), FACE, 1.0)
    # small heads for full-body puppets (no bust)
    for name, kw in {
        'bea17': dict(age=17, grey=0.0), 'bea20': dict(age=20, grey=0.06),
        'sis17': dict(age=17, ribbon=SIS_RIBBON, dress=SIS_DRESS),
        'sis17s': dict(age=17, expr='shock', ribbon=SIS_RIBBON, dress=SIS_DRESS),
        'bea61': dict(age=61, grey=0.86, expr='fierce'),
    }.items():
        kw.setdefault('ribbon', BEA_RIBBON)
        kw.setdefault('dress', BEA_DRESS)
        out['shead_' + name] = (art.head_profile, dict(S=1.7, bust=False, **kw), FINE, 1.0)
    return out


def registry():
    R = {
        'proscenium': (art.proscenium, {}, PLATE, 1.0),
        'curtain': (art.curtain, {}, PROP, 1.0),
        'parlour': (art.parlour, {}, PLATE, 1.25),
        'tabletop': (art.tabletop, {}, PLATE, 1.25),
        'tabletop_wood': (art.tabletop, dict(cloth=False), PLATE, 1.25),
        'station': (art.station, {}, PLATE, 1.25),
        'staircase': (art.staircase, {}, PLATE, 1.25),
        'roof': (art.roof_night, {}, PLATE, 1.25),
        'candle_room': (art.side_table_candle, {}, PLATE, 1.25),
        'stage_floor': (art.stage_floor, {}, PLATE, 1.0),
        'flat_spring': (art.season_flat, dict(kind='spring'), PLATE, 1.0),
        'flat_summer': (art.season_flat, dict(kind='summer'), PLATE, 1.0),
        'flat_autumn': (art.season_flat, dict(kind='autumn'), PLATE, 1.0),
        'flat_winter': (art.season_flat, dict(kind='winter'), PLATE, 1.0),
        'dressing': (art.dressing_room, {}, PLATE, 1.25),
        'watch_case': (art.watch_case, dict(R=380), PROP, 1.0),
        'watch_dial': (art.watch_dial, dict(R=380), FINE, 1.0),
        'hand_hour': (art.watch_hand, dict(kind='hour', R=380), NONE, 1.0),
        'hand_minute': (art.watch_hand, dict(kind='minute', R=380), NONE, 1.0),
        'hand_second': (art.watch_hand, dict(kind='second', R=380), NONE, 1.0),
        'gear_a': (art.gear, dict(r=190, teeth=30), PROP, 1.0),
        'gear_b': (art.gear, dict(r=120, teeth=20, spokes=4), PROP, 1.0),
        'gear_c': (art.gear, dict(r=80, teeth=14, spokes=3), PROP, 1.0),
        'small_watch': (art.small_watch, dict(r=60), FINE, 1.0),
        'train': (art.train, {}, PROP, 1.0),
        'wheel': (art.wheel, dict(r=70), FINE, 1.0),
        'candlestick': (art.candlestick, {}, PROP, 1.0),
        'telephone': (art.telephone, dict(S=1.6), PROP, 1.0),
        'receiver': (art.receiver, dict(S=1.6), PROP, 1.0),
        'teacup': (art.teacup, dict(S=1.6), PROP, 1.0),
        'cake': (art.cake, dict(S=1.3), PROP, 1.0),
        'body_bea': (art.body_profile, dict(S=1.7, dress=BEA_DRESS), FINE, 1.0),
        'body_sis': (art.body_profile, dict(S=1.7, dress=SIS_DRESS), FINE, 1.0),
        'arm_bea_n': (art.arm_profile, dict(S=1.7, dress=BEA_DRESS, near=True), FINE, 1.0),
        'arm_bea_f': (art.arm_profile, dict(S=1.7, dress=BEA_DRESS, near=False), FINE, 1.0),
        'arm_sis_n': (art.arm_profile, dict(S=1.7, dress=SIS_DRESS, near=True, hand_open=True), FINE, 1.0),
        'arm_sis_f': (art.arm_profile, dict(S=1.7, dress=SIS_DRESS, near=False, hand_open=True), FINE, 1.0),
        'leg_n': (art.leg_profile, dict(S=1.7, near=True), FINE, 1.0),
        'leg_f': (art.leg_profile, dict(S=1.7, near=False), FINE, 1.0),
        'hand_bea_open': (art.hand_reach, dict(S=1.4, dress=BEA_DRESS, grip=0.0), PROP, 1.0),
        'hand_bea_grip': (art.hand_reach, dict(S=1.4, dress=BEA_DRESS, grip=1.0), PROP, 1.0),
        'hand_sis_open': (art.hand_reach, dict(S=1.4, dress=SIS_DRESS, grip=0.0), PROP, 1.0),
        'hand_sis_grip': (art.hand_reach, dict(S=1.4, dress=SIS_DRESS, grip=1.0), PROP, 1.0),
    }
    for k in range(6):
        R[f'steam_{k}'] = (art.steam_puff, dict(r=140, seed=k), PROP, 1.0)
    for k in range(8):
        R[f'flame_{k}'] = (art.flame, dict(h=130, seed=5, k=k), FINE, 1.0)
    for n in (0, 3, 7, 12, 18, 24, 31):
        R[f'tally_{n}'] = (art.tally_marks, dict(n=n), FINE, 1.0)
    R.update(heads())
    return R


def build_one(item):
    name, (fn, kw, pk, scale) = item
    t0 = time.time()
    art.K = scale
    res = fn(**kw)
    art.K = 1.0
    pivot, extra = None, None
    if isinstance(res, tuple):
        surf = res[0]
        pivot = res[1] if len(res) > 1 else None
        extra = res[2] if len(res) > 2 else None
    else:
        surf = res
    a = to_numpy(surf)
    if pk is not None:
        opaque = a[..., 3].min() > 0.999
        seed = int(hashlib.md5(name.encode()).hexdigest()[:8], 16)
        p = paint(a[..., :3], seed=seed, mask=None if opaque else a[..., 3], **pk)
        if not opaque:
            p[..., 3] = a[..., 3]
        a = p
    out = from_numpy(a)
    path = ASSETS / f'{name}.png'
    out.write_to_png(str(path))
    meta = {'w': a.shape[1], 'h': a.shape[0], 'scale': scale}
    if pivot is not None:
        meta['pivot'] = [float(pivot[0]), float(pivot[1])]
    if extra is not None:
        meta['extra'] = [float(x) for x in extra]
    return name, meta, round(time.time() - t0, 1)


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    R = registry()
    idx_path = ASSETS / 'index.json'
    index = json.load(open(idx_path)) if idx_path.exists() else {}
    force = set(sys.argv[sys.argv.index('--force') + 1:]) if '--force' in sys.argv else set()
    only = set(sys.argv[sys.argv.index('--only') + 1:]) if '--only' in sys.argv else None
    todo = [(n, v) for n, v in R.items() if (only is None or n in only) and
            (n in force or n not in index or not (ASSETS / f'{n}.png').exists())]
    todo.sort(key=lambda x: -(x[1][3] * 10 + (x[1][2] is PLATE)))
    t0 = time.time()
    with Pool(8) as pool:
        for name, meta, dt in pool.imap_unordered(build_one, todo):
            index[name] = meta
            print(f'  {name:16s} {meta["w"]}x{meta["h"]}  {dt}s', flush=True)
            json.dump(index, open(idx_path, 'w'), indent=1)
    print(f'{len(todo)} assets in {time.time() - t0:.0f}s; {len(index)} in the index')


if __name__ == '__main__':
    main()
