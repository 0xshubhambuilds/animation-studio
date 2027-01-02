"""Render frames (resumable) and export 2D label anchors.

usage: python render.py A B [--res 1080x1920 --spp 12 --budget SECONDS]
  frames A..B (0-based, inclusive) -> WORK/frames/f%04d.png ; anchors -> WORK/anchors/f%04d.json
Fast-motion frames are rendered as 3 sub-frames (t - 1/90, t, t + 1/90) and averaged (motion blur).
"""
import os
import sys
import json
import time
import math

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402

import lockgeo as G  # noqa: E402
import motion as MO  # noqa: E402
import scene as S  # noqa: E402
import build_hands as BH  # noqa: E402
from b3d import MM  # noqa: E402

WORK = S.WORK
FR = os.path.join(WORK, 'frames')
AN = os.path.join(WORK, 'anchors')


def speed_mm(t, dt=1 / 30):
    a, b = MO.state(t - dt / 2), MO.state(t + dt / 2)
    v = [abs(a['shackle'] - b['shackle']), abs(a['bolt_nose'] - b['bolt_nose'])]
    v += [abs(x - y) for x, y in zip(a['key_pin'], b['key_pin'])]
    v += [abs(x - y) for x, y in zip(a['driver'], b['driver'])]
    v.append(abs(a['red_tip'] - b['red_tip']) * 0.6)
    v.append(abs(a['brass_tip'] - b['brass_tip']) * 0.6)
    v.append(abs(a['plug_rot'] - b['plug_rot']) * 0.12)
    return max(v)


def anchors(H, cam, s):
    sc = bpy.context.scene
    root = H['root'].matrix_world

    def proj(p_mm):
        w = root @ (Vector(p_mm) * MM)
        c = world_to_camera_view(sc, cam, w)
        return [float(c.x) * sc.render.resolution_x, float(1 - c.y) * sc.render.resolution_y]
    kb, db = s['key_pin'], s['driver']
    i = 0
    A = {
        'KEY': proj((2.6, -1.0, s['red_tip'] - G.TIP_S + 8.0)),
        'PLUG': proj((3.6, -5.2, 2.2)),
        'KEY PIN': proj((kb[i] + G.KEY_PIN_L[i] * 0.5, -G.PIN_R, G.PIN_Z[i])),
        'DRIVER PIN': proj((db[i] + G.DRIVER_L * 0.5, -G.PIN_R, G.PIN_Z[i])),
        'SPRING': proj((G.CAP_X - s['spring'][i] * 0.5, -1.1, G.PIN_Z[i])),
        'SHACKLE': proj((-G.LEG_X * 0.71, -G.SHACKLE_R * 0.8, G.ARC_CENTER_LOCKED + G.LEG_X * 0.71 + s['shackle'])),
        'shear_a': proj((G.R_PLUG, 0.0, 2.2)),
        'shear_b': proj((G.R_PLUG, 0.0, 25.6)),
        'block': proj((G.R_PLUG, 0.0, G.PIN_Z[G.BLOCK_PIN])),
    }
    A['SHEAR LINE'] = proj((G.R_PLUG, 0.0, 24.6))
    A['splits'] = [proj((kb[k] + G.KEY_PIN_L[k], 0.0, G.PIN_Z[k])) for k in range(5)]
    return A


def main():
    a, b = int(sys.argv[1]), int(sys.argv[2])
    res, spp = (1080, 1920), 12
    if '--res' in sys.argv:
        w, h = sys.argv[sys.argv.index('--res') + 1].split('x')
        res = (int(w), int(h))
    if '--spp' in sys.argv:
        spp = int(sys.argv[sys.argv.index('--spp') + 1])
    budget = float(sys.argv[sys.argv.index('--budget') + 1]) if '--budget' in sys.argv else 1e9
    outdir = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else FR
    os.makedirs(outdir, exist_ok=True)
    os.makedirs(AN, exist_ok=True)
    todo = [f for f in range(a, b + 1) if not os.path.exists(os.path.join(outdir, f'f{f:04d}.png'))]
    if not todo:
        print('nothing to do')
        return
    t_start = time.time()
    H, M, cam = S.build_scene(with_hands=True)
    S.render_settings(res, spp)
    sc = bpy.context.scene
    tmp = os.path.join(outdir, '_sub')
    os.makedirs(tmp, exist_ok=True)
    print(f'scene built in {time.time() - t_start:.1f}s; {len(todo)} frames to render', flush=True)
    done = 0
    for f in todo:
        if time.time() - t_start > budget:
            print('budget reached before frame', f, flush=True)
            break
        t0 = time.time()
        t = f / MO.FPS
        sp = speed_mm(t)
        subs = [t] if (sp < 1.2 or '--noblur' in sys.argv) else [t - 1 / 90, t, t + 1 / 90]
        imgs = []
        for k, ts in enumerate(subs):
            s = MO.state(min(max(ts, 0.0), MO.DUR - 1e-4))
            S.apply_state(H, M, cam, s)
            BH.apply_hands(H, s)
            bpy.context.view_layer.update()
            if ts == t:
                json.dump(anchors(H, cam, s), open(os.path.join(AN, f'f{f:04d}.json'), 'w'))
            p = os.path.join(tmp, f's{k}.png')
            sc.render.filepath = p
            bpy.ops.render.render(write_still=True)
            imgs.append(p)
        final = os.path.join(outdir, f'f{f:04d}.png')
        if len(imgs) == 1:
            os.replace(imgs[0], final + '.tmp.png')
        else:
            from PIL import Image
            arrs = [np.asarray(Image.open(p)).astype(np.float64) for p in imgs]
            avg = (arrs[0] * 0.25 + arrs[1] * 0.5 + arrs[2] * 0.25)
            mx = 65535 if arrs[0].max() > 255 else 255
            out = np.clip(np.round(avg), 0, mx).astype(np.uint16 if mx > 255 else np.uint8)
            Image.fromarray(out).save(final + '.tmp.png')
        os.replace(final + '.tmp.png', final)
        done += 1
        print(f'frame {f:4d} t={t:6.3f} subs={len(subs)} {time.time() - t0:5.1f}s', flush=True)
    print(f'rendered {done} frames in {time.time() - t_start:.0f}s', flush=True)


if __name__ == '__main__':
    main()
