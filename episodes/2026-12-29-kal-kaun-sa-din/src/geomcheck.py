"""Geometry QA on the baked scene (no rendering): finds what a render review would only catch by luck.
 1. jumps: any mesh whose bounding box moves > 6 cm between quarter-frame samples (motion blur samples subframes,
    so a half-frame glitch smears across the image even when every whole frame looks fine);
 2. penetration: hand/finger vertices and visible forearm skin inside the own body (other regions), the other
    character, the table top or the calendar stand, counted only when they project inside the frame.
usage: python geomcheck.py OUT.jsonl FIRST LAST        (SCAN_BLEND overrides the scene path)
       python geomcheck.py --summary OUT.jsonl
Calendar flips and the off-screen phone hand-off (frame 211) are expected jumps.
"""

import bpy, sys, json, time
import numpy as np
from mathutils.bvhtree import BVHTree
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

def summary(path):
    import collections
    R = [json.loads(l) for l in open(path)]
    def groups(items):
        out = []
        for f, v, d in items:
            if out and f == out[-1]['b'] + 1:
                g = out[-1]; g['b'] = f; g['v'] = max(g['v'], v); g['d'] = max(g['d'], d)
            else:
                out.append({'a': f, 'b': f, 'v': v, 'd': d})
        return out
    pen = collections.defaultdict(list)
    for r in R:
        for k, (n, vis, d) in r['pen'].items():
            if vis > 0 and d > 0.004:
                pen[k].append((r['f'], vis, d))
    print(f'frames scanned: {len(R)}')
    print('PENETRATIONS (in-frame vertices > 4 mm deep): ' + ('none' if not pen else ''))
    for k, l in sorted(pen.items()):
        print('  ', k, ' '.join(f"[{g['a']}-{g['b']} verts {g['v']} depth {g['d']:.3f} m]" for g in groups(l)))
    sp = collections.defaultdict(list)
    for r in R:
        for k, v in r['spike'].items():
            sp[k].append((r['f'], 0, v))
    print('BBOX JUMPS > 6 cm per quarter frame: ' + ('none' if not sp else ''))
    for k, l in sorted(sp.items()):
        print('  ', k, ' '.join(f"[{g['a']}-{g['b']} {g['d']:.2f} m]" for g in groups(l)))


if '--summary' in sys.argv:
    summary(sys.argv[-1])
    sys.exit(0)
out, A, B = sys.argv[-3], int(sys.argv[-2]), int(sys.argv[-1])

import os
bpy.ops.wm.open_mainfile(filepath=os.environ.get(
    'SCAN_BLEND', os.path.join(os.environ.get('KAL_WORK', '/projects/sandbox/.work/ep'), 'scene.blend')))
sc = bpy.context.scene
cam = sc.camera
GARM = ['kabir_tshirt', 'kabir_pants', 'meera_kurta', 'meera_kurta_skirt', 'meera_salwar', 'meera_dupatta']
for n in GARM:
    sol = [m for m in bpy.data.objects[n].modifiers if m.type == 'SOLIDIFY'][0]
    print(n, 'even_offset', sol.use_even_offset, 'clamp', sol.thickness_clamp)
MESHES = [o for o in sc.objects if o.type in ('MESH', 'CURVES') ]
PREV = None
STATIC = {'table': bpy.data.objects['table_top'], 'cal_front': bpy.data.objects['cal_stand_front'],
          'cal_back': bpy.data.objects['cal_stand_back']}
HANDG = {'hand', 'thumb_1', 'thumb_2', 'thumb_3', 'index_1', 'index_2', 'index_3', 'middle_1', 'middle_2', 'middle_3',
         'ring_1', 'ring_2', 'ring_3', 'pinky_1', 'pinky_2', 'pinky_3'}
ARM = HANDG | {'forearm', 'upper_arm'}
bodies = {}
for k in ('meera', 'kabir'):
    b = bpy.data.objects[f'{k}_body']
    for m in b.modifiers:
        if m.type in ('MASK', 'SUBSURF'):
            m.show_viewport = False
    names = {g.index: g.name for g in b.vertex_groups}
    vis = b.vertex_groups['skin_visible'].index
    dom = []
    sel = {'L': [], 'R': []}
    for v in b.data.vertices:
        best, bw, isvis = None, 0.0, False
        for g in v.groups:
            if g.group == vis:
                isvis = g.weight > 0.5
                continue
            if g.weight > bw:
                best, bw = names[g.group], g.weight
        dom.append(best or 'root')
        if best and '.' in best:
            base, side = best.rsplit('.', 1)
            if base in HANDG or (base == 'forearm' and isvis):
                sel[side].append(v.index)
    # faces allowed as obstacles for each hand: everything except that arm (and the shoulder joint next to it)
    polys = [tuple(p.vertices) for p in b.data.polygons]
    def region(p):
        names_ = [dom[i] for i in p]
        return max(set(names_), key=names_.count)
    preg = [region(p) for p in polys]
    allow = {}
    for s in 'LR':
        own = {f'{x}.{s}' for x in ARM} | {f'shoulder.{s}'}
        allow[s] = [i for i, r in enumerate(preg) if r not in own]
    bodies[k] = dict(obj=b, sel={s: np.array(ix) for s, ix in sel.items()}, polys=polys, allow=allow)
    print(k, 'test verts', {s: len(ix) for s, ix in sel.items()}, 'obstacle faces', {s: len(v) for s, v in allow.items()}, flush=True)

def ev_co(o, dg):
    e = o.evaluated_get(dg)
    me = e.to_mesh()
    co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    polys = [tuple(p.vertices) for p in me.polygons]
    e.to_mesh_clear()
    M = np.array(e.matrix_world, dtype=np.float64)
    return (co @ M[:3, :3].T + M[:3, 3]).astype(np.float64), polys

def tree(co, polys):
    return BVHTree.FromPolygons([tuple(v) for v in co], polys, all_triangles=False)

def in_frame(p):
    v = world_to_camera_view(sc, cam, Vector(p))
    return 0.0 <= v.x <= 1.0 and 0.0 <= v.y <= 1.0 and v.z > 0

def inside(t, pts, thr=0.004, maxd=0.12):
    hits = []
    for p in pts:
        loc, nrm, _, d = t.find_nearest(Vector(p), maxd)
        if loc is None:
            continue
        s = (Vector(p) - loc).dot(nrm)
        if s < -thr:
            hits.append((p, -s))
    return hits

dg0 = bpy.context.evaluated_depsgraph_get()
static_trees = {}
for k, o in STATIC.items():
    co, polys = ev_co(o, dg0)
    static_trees[k] = tree(co, polys)
t_start = time.time()
with open(out, 'a') as fo:
    for f in range(A, B + 1):
        rec = {'f': f, 'spike': {}, 'pen': {}}
        for sub in (0.0, 0.25, 0.5, 0.75):
            sc.frame_set(f, subframe=sub)
            dg = bpy.context.evaluated_depsgraph_get()
            cur = {}
            for o in MESHES:
                e = o.evaluated_get(dg)
                bb = [e.matrix_world @ Vector(c) for c in e.bound_box]
                cur[o.name] = (Vector([min(c[i] for c in bb) for i in range(3)]), Vector([max(c[i] for c in bb) for i in range(3)]))
            if PREV:
                for k, (lo, hi) in cur.items():
                    plo, phi = PREV[k]
                    d = max((lo - plo).length, (hi - phi).length)
                    if d > 0.06:
                        rec['spike'][k] = round(max(rec['spike'].get(k, 0.0), d), 3)
            PREV = cur
            if sub == 0.0:
                cos = {k: ev_co(bd['obj'], dg)[0] for k, bd in bodies.items()}
                for k, bd in bodies.items():
                    co = cos[k]
                    other = 'kabir' if k == 'meera' else 'meera'
                    tests = dict(static_trees)
                    tests['other'] = tree(cos[other], bodies[other]['polys'])
                    for s, ix in bd['sel'].items():
                        pts = co[ix]
                        own = tree(co, [bd['polys'][i] for i in bd['allow'][s]])
                        for nm, t in [('self', own)] + list(tests.items()):
                            hits = inside(t, pts)
                            if hits:
                                visn = sum(1 for p, _ in hits if in_frame(p))
                                rec['pen'][f'{k}.{s}:{nm}'] = [len(hits), visn, round(max(h for _, h in hits), 4)]
        fo.write(json.dumps(rec) + '\n'); fo.flush()
        if f % 40 == 0:
            print('frame', f, f'{time.time() - t_start:.0f}s', flush=True)
print('done', A, B, f'{time.time() - t_start:.0f}s')
