"""Clothes and accessories for the locked cast (bible/characters.md).

Garments are made from the body's own surface (same vertex weights, so they deform with the rig), pushed out
along the normals, trimmed, thickened and subdivided. The skin they cover is masked out of the render.
"""
import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector, Matrix
from mathutils.kdtree import KDTree

from . import common as K
from . import rig as RG

C = {  # bible colours
    'kurta': '#D79B32', 'dupatta': '#18716C', 'salwar': '#EFE3C8', 'tshirt': '#364A83', 'neck_rib': '#F2EBDD',
    'pants': '#373943', 'gold': '#D4A84A', 'bindi': '#6E1023', 'thread': '#B3121B', 'border': '#7A1F2B',
}


def fabric(name, hexcol, rough=0.78, sheen=0.45, weave=600.0, bump=0.12, var=0.08, thin=0.0):
    # sheen tinted with the cloth colour so it reads as soft cotton, not a white haze
    tint = tuple(min(1.0, 0.35 + 0.65 * c) for c in K.hex2lin(hexcol)[:3]) + (1,)
    m = K.principled(name, K.hex2lin(hexcol), rough=rough, spec=0.22, sheen=sheen, sheen_tint=tint)
    nb = K.NB(m.node_tree)
    b = K.bsdf(m)
    b.inputs['Sheen Roughness'].default_value = 0.35
    tc = nb.n('ShaderNodeTexCoord')
    w1 = nb.n('ShaderNodeTexWave', _wave_type='BANDS', _bands_direction='X', Scale=weave, Distortion=0.4)
    w2 = nb.n('ShaderNodeTexWave', _wave_type='BANDS', _bands_direction='Y', Scale=weave, Distortion=0.4)
    nb.l(tc, 'Object', w1, 'Vector')
    nb.l(tc, 'Object', w2, 'Vector')
    h = nb.math('MULTIPLY', w1.outputs['Fac'], w2.outputs['Fac'])
    nz = nb.n('ShaderNodeTexNoise', Scale=18.0, Detail=4.0)
    nb.l(tc, 'Object', nz, 'Vector')
    h = nb.math('ADD', h, nb.math('MULTIPLY', nz.outputs['Fac'], 0.8))
    K.add_bump(m, h, strength=bump, distance=0.0008)
    K.color_variation(m, scale=5.0, amount=var)
    if thin:
        b.inputs['Transmission Weight'].default_value = 0.0
        b.inputs['Subsurface Weight'].default_value = thin
        b.inputs['Subsurface Radius'].default_value = (1, 1, 1)
        b.inputs['Subsurface Scale'].default_value = 0.002
    return m


def metal(name, hexcol, rough=0.22):
    m = K.principled(name, K.hex2lin(hexcol), rough=rough, metal=1.0)
    K.noise_bump(m, scale=300, strength=0.05)
    return m


def garment_from_body(ch, name, keep_fn, offset_fn, coll):
    """Copy the body (with weights + armature), keep faces where keep_fn(face centres, owner sets) is True,
    push vertices out by offset_fn(co, normals) along the normals."""
    body = ch['body']
    me = body.data.copy()
    me.name = name
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    ob.parent = body.parent
    ob.matrix_world = body.matrix_world.copy()
    if me.shape_keys:
        ob.shape_key_clear()
    for g in body.vertex_groups:
        ob.vertex_groups.new(name=g.name)
    # copy weights
    names = {g.index: g.name for g in body.vertex_groups}
    for v in body.data.vertices:
        for g in v.groups:
            ob.vertex_groups[names[g.group]].add([v.index], g.weight, 'REPLACE')
    co = K.mesh_np(me)
    nrm = K.vertex_normals(me)
    fs = RG.face_sets(body.data)
    cen = np.array([p.center for p in me.polygons])
    keep = keep_fn(cen, fs)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not keep[f.index]], context='FACES')
    bm.to_mesh(me)
    bm.free()
    # offset after deletion (indices of kept verts are compacted; recompute)
    co = K.mesh_np(me)
    me.update()
    nrm = K.vertex_normals(me)
    off = offset_fn(co, nrm)
    K.mesh_set_np(me, co + nrm * off[:, None])
    for m in list(ob.modifiers):
        ob.modifiers.remove(m)
    arm = ob.modifiers.new('armature', 'ARMATURE')
    arm.object = ch['arm']
    arm.use_deform_preserve_volume = True
    me.materials.clear()
    for p in me.polygons:
        p.use_smooth = True
    return ob


def wrinkles(ob, amp, scale):
    """Soft cloth folds: displace along normals with a stretched noise (vertical folds, horizontal at joints)."""
    tex = bpy.data.textures.new(f'{ob.name}_folds', 'CLOUDS')
    tex.noise_scale = 1.0 / scale
    tex.noise_depth = 2
    d = ob.modifiers.new('folds', 'DISPLACE')
    d.texture = tex
    d.texture_coords = 'OBJECT'
    d.strength = amp
    d.mid_level = 0.5
    return d


def finish(ob, mat, thick=0.0018, sub=2, smooth=2):
    if smooth:
        cs = ob.modifiers.new('cs', 'CORRECTIVE_SMOOTH')
        cs.iterations = smooth
        cs.factor = 0.4
        cs.use_only_smooth = True
    sol = ob.modifiers.new('sol', 'SOLIDIFY')
    sol.thickness = thick
    sol.offset = -1.0
    sol.use_rim = True
    # No even offset: at a near-folded vertex it divides by ~0 and shot one tee vertex 3 m out for a few
    # subframes (a streak across shot 8 under motion blur). The clamp caps the offset at the edge scale.
    sol.use_even_offset = False
    sol.thickness_clamp = 1.0
    K.add_subsurf(ob, 1, sub)
    K.set_material(ob, mat)
    return ob


def ring_points(ch, a, b, side):
    me = ch['body'].data
    co = K.mesh_np(me)
    R = RG.rings(me, co)
    key = (min(a, b), max(a, b))
    vs = RG.vert_sets(me)
    idx = [i for i in range(len(co)) if a in vs[i] and b in vs[i] and ((co[i, 0] > 0) == (side == 'L'))]
    return co[idx]


def wrist_ring(ch, side, name, r_tube, scale_r, mat, coll, along=0.0):
    """A torus around the wrist (bangle / thread), parented to the forearm bone."""
    J = ch['J']
    pts = ring_points(ch, 262, 273, side)
    c = pts.mean(0)
    axis = np.array(J[f'forearm.{side}']) - np.array(J[f'hand.{side}'])
    axis /= np.linalg.norm(axis)
    c = c + axis * along
    r = np.linalg.norm(pts - pts.mean(0), axis=1).mean() * scale_r
    ob = K.torus(name, r, r_tube, major=64, minor=12, coll=coll)
    rot = Vector(axis).to_track_quat('Z', 'Y').to_matrix().to_4x4()
    ob.matrix_world = Matrix.Translation(Vector(c)) @ rot
    K.set_material(ob, mat)
    bpy.context.view_layer.update()
    mw = ob.matrix_world.copy()
    ob.parent = ch['arm']
    ob.parent_type = 'BONE'
    ob.parent_bone = f'forearm.{side}'
    ob.matrix_world = mw
    return ob


def head_point(ch, origin, direction):
    from .characters import Surface
    surf = Surface(ch['body'])
    hit, nrm, idx, d = surf.bvh.ray_cast(Vector(origin), Vector(direction).normalized())
    return np.array(hit), np.array(nrm)


def stick_to_head(ch, ob):
    bpy.context.view_layer.update()
    mw = ob.matrix_world.copy()
    ob.parent = ch['arm']
    ob.parent_type = 'BONE'
    ob.parent_bone = 'head'
    ob.matrix_world = mw


def mask_covered_skin(ch, garments, reach=0.035):
    """Hide skin that a garment covers: a body vertex is hidden when a ray along its normal hits one of the
    garments within `reach` (rest pose). Openings (neckline, sleeves, hems) keep their skin."""
    from mathutils.bvhtree import BVHTree
    body = ch['body']
    me = body.data
    co = K.mesh_np(me)
    nrm = K.vertex_normals(me)
    trees = []
    for g in garments:
        gco = K.mesh_np(g.data)
        trees.append(BVHTree.FromPolygons([tuple(v) for v in gco], [tuple(p.vertices) for p in g.data.polygons]))
    vis = np.ones(len(co))
    for i in range(len(co)):
        o = Vector(co[i] - nrm[i] * 0.002)
        d = Vector(nrm[i])
        for t in trees:
            hit = t.ray_cast(o, d, reach)
            if hit[0] is not None:
                vis[i] = 0.0
                break
    # grow the visible region by one ring so hems never show a gap
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    grow = vis.copy()
    for v in bm.verts:
        if vis[v.index] > 0.5:
            for e in v.link_edges:
                grow[e.other_vert(v).index] = 1.0
    bm.free()
    g = body.vertex_groups.get('skin_visible') or body.vertex_groups.new(name='skin_visible')
    idx = np.nonzero(grow > 0.5)[0]
    g.add([int(i) for i in idx], 1.0, 'REPLACE')
    mm = body.modifiers.new('mask', 'MASK')
    mm.vertex_group = 'skin_visible'
    body.modifiers.move(body.modifiers.find('mask'), body.modifiers.find('armature') + 1)
    print(f"  {ch['kind']}: skin hidden under clothes: {int((grow < 0.5).sum())} of {len(co)} verts")
    return mm


# ----------------------------------------------------------------------------------------------- Meera
def dress_meera(ch, coll):
    s = ch['s']
    J = ch['J']
    out = {}
    kurta_m = fabric('meera_kurta', C['kurta'], rough=0.86, sheen=0.22, weave=700, bump=0.10)
    # tone-on-tone block print: small motifs (voronoi dots) slightly lighter
    nb = K.NB(kurta_m.node_tree)
    b = K.bsdf(kurta_m)
    tc = nb.n('ShaderNodeTexCoord')
    vor = nb.n('ShaderNodeTexVoronoi', Scale=55.0, _feature='F1')
    nb.l(tc, 'Object', vor, 'Vector')
    dots = nb.math('LESS_THAN', vor.outputs['Distance'], 0.17)
    base = b.inputs['Base Color'].links[0].from_socket
    lighter = nb.mix(dots, (0, 0, 0, 1), K.hex2lin('#F0C873'))
    mixc = nb.n('ShaderNodeMix', _data_type='RGBA', _blend_type='MIX')
    nb.L.new(nb.math('MULTIPLY', dots, 0.35), mixc.inputs['Factor'])
    nb.L.new(base, mixc.inputs[6])
    mixc.inputs[7].default_value = K.hex2lin('#E3AD47')
    nb.l(mixc, 2, b, 'Base Color')
    elbow = np.array(J['forearm.L'])
    wrist = np.array(J['hand.L'])
    neck_z = J['neck'].z

    def keep(cen, fs):
        k = np.isin(fs, [258, 259, 260, 263, 262, 256])
        # 3/4 sleeves: forearm up to 55% from the elbow
        for side, sg in (('L', 1), ('R', -1)):
            e = np.array(J[f'forearm.{side}'])
            w = np.array(J[f'hand.{side}'])
            ax = (w - e) / np.linalg.norm(w - e)
            t = ((cen - e) @ ax) / np.linalg.norm(w - e)
            k &= ~((fs == 262) & (np.sign(cen[:, 0]) == sg) & (t > 0.52))
        # thighs only down to the hip line (the skirt takes over)
        k &= ~((fs == 256) & (cen[:, 2] < J['pelvis'].z - 0.035 * s))
        # neckline: round, lower in front
        front = cen[:, 1] < 0
        r = np.hypot(cen[:, 0], (cen[:, 1] - J['neck'].y) * 1.1)
        lim = np.where(front, neck_z - 0.075 * s + 0.6 * r * 0, neck_z - 0.03 * s)
        k &= ~((cen[:, 2] > lim) & (np.abs(cen[:, 0]) < 0.075 * s) & np.isin(fs, [259, 260]) & (cen[:, 2] > neck_z - 0.10 * s))
        k &= ~((cen[:, 2] > neck_z - 0.012 * s) & np.isin(fs, [259, 260]))
        return k

    def offset(co, n):
        o = np.full(len(co), 0.0055 * s)
        # hangs loose below the bust: more offset at the waist/belly front
        waist = K.smoothstep(1.16 * s, 1.02 * s, co[:, 2]) * (co[:, 1] < 0.0)
        o += 0.012 * s * waist
        o += 0.004 * s * K.smoothstep(1.05 * s, 0.86 * s, co[:, 2])
        # sleeves a little loose, flared at the end
        arm = np.abs(co[:, 0]) > 0.15 * s
        o[arm] = 0.0055 * s
        return o
    kurta = garment_from_body(ch, 'meera_kurta', keep, offset, coll)
    wrinkles(kurta, 0.0028 * s, 11.0)
    finish(kurta, kurta_m, thick=0.0016)
    out['kurta'] = kurta
    # skirt of the kurta: a flared tube from the hip line to just below the knee
    zt = J['pelvis'].z + 0.075 * s
    zb = J['shin.L'].z - 0.06 * s
    body_co = K.mesh_np(ch['body'].data)
    ring = body_co[(np.abs(body_co[:, 2] - zt) < 0.012) & (np.abs(body_co[:, 0]) < 0.25 * s)]
    hx, hy0, hy1 = np.abs(ring[:, 0]).max(), ring[:, 1].min(), ring[:, 1].max()
    yc = (hy0 + hy1) / 2
    seg, rows = 64, 14
    verts, faces = [], []
    for j in range(rows):
        t = j / (rows - 1)
        z = zt + (zb - zt) * t
        fl = 1.0 + 0.22 * t ** 1.3
        ax_ = (hx + 0.026 * s) * fl
        ay_ = ((hy1 - hy0) / 2 + 0.030 * s) * fl
        for i in range(seg):
            a = 2 * math.pi * i / seg
            ripple = 1 + 0.025 * t * math.sin(a * 9 + 0.7)
            verts.append((ax_ * math.sin(a) * ripple, yc - ay_ * math.cos(a) * ripple, z))
    for j in range(rows - 1):
        for i in range(seg):
            i2 = (i + 1) % seg
            faces.append((j * seg + i, j * seg + i2, (j + 1) * seg + i2, (j + 1) * seg + i))
    skirt = K.new_mesh_obj('meera_kurta_skirt', verts, faces, coll)
    # side slits: remove faces at the sides below the hip
    bm = bmesh.new()
    bm.from_mesh(skirt.data)
    bm.faces.ensure_lookup_table()
    kill = []
    for f in bm.faces:
        c = f.calc_center_median()
        a = math.degrees(math.atan2(c.x, -(c.y - yc)))
        if abs(abs(a) - 90) < 3.0 and c.z < zt - 0.16 * s:
            kill.append(f)
    bmesh.ops.delete(bm, geom=kill, context='FACES')
    bm.to_mesh(skirt.data)
    bm.free()
    _weights_from_body(ch, skirt, bias_bones={'pelvis': 0.6})
    finish(skirt, kurta_m, thick=0.0016)
    out['skirt'] = skirt
    # salwar: legs from the body, loose, gathered at the ankle
    salwar_m = fabric('meera_salwar', C['salwar'], rough=0.85, sheen=0.4, weave=650, bump=0.08)

    def keep_l(cen, fs):
        return np.isin(fs, [256, 257]) & (cen[:, 2] < J['pelvis'].z + 0.01 * s)

    def off_l(co, n):
        return 0.010 * s * (0.4 + 0.6 * K.smoothstep(0.12 * s, 0.35 * s, co[:, 2]))
    salwar = garment_from_body(ch, 'meera_salwar', keep_l, off_l, coll)
    finish(salwar, salwar_m, thick=0.0015)
    out['salwar'] = salwar
    # dupatta: teal, pinned on the left shoulder, front panel to the hip, back panel behind
    out['dupatta'] = dupatta(ch, coll)
    # accessories
    gold = metal('gold', C['gold'], rough=0.18)
    for k, along in enumerate((0.012 * s, 0.024 * s)):
        out[f'bangle{k}'] = wrist_ring(ch, 'R', f'meera_bangle{k}', 0.0013 * s, 1.30, gold, coll, along=along)
    ec = ch['eye_c']
    mid = (ec['L'] + ec['R']) / 2
    hit, nrm = head_point(ch, mid + np.array([0, -0.3, 0.052 * s]), (0, 1, 0))
    bindi = K.cylinder('meera_bindi', 0.0032 * s, 0.0006 * s, segments=32, coll=coll)
    bindi.matrix_world = Matrix.Translation(Vector(hit - nrm * 0.0001)) @ Vector(nrm).to_track_quat('Z', 'Y').to_matrix().to_4x4()
    bm_ = K.principled('bindi', K.hex2lin(C['bindi']), rough=0.35, coat=0.3)
    K.set_material(bindi, bm_)
    stick_to_head(ch, bindi)
    out['bindi'] = bindi
    # nose stud on the left nostril wing (+X)
    nose = ring_points(ch, 44, 45, 'L').mean(0)
    hit, nrm = head_point(ch, nose + np.array([0.06, -0.05, 0.004]) * 1.0, (-0.6, 0.55, -0.05))
    stud = bpy.data.objects.new('meera_nosestud', _sphere_mesh('stud', 0.0013 * s))
    coll.objects.link(stud)
    stud.location = Vector(hit + nrm * 0.0006)
    K.set_material(stud, gold)
    stick_to_head(ch, stud)
    out['nosestud'] = stud
    mask_covered_skin(ch, [kurta, skirt, salwar])
    return out


def _sphere_mesh(name, r):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=r)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    return me


def _weights_from_body(ch, ob, bias_bones=None, k=8):
    """Skin weights for a separate garment: inverse-distance blend of the k nearest body vertices."""
    body = ch['body']
    bco = K.mesh_np(body.data)
    kd = KDTree(len(bco))
    for i, c in enumerate(bco):
        kd.insert(Vector(c), i)
    kd.balance()
    names = {g.index: g.name for g in body.vertex_groups if g.name != 'skin_visible'}
    bw = [dict() for _ in range(len(bco))]
    for v in body.data.vertices:
        for g in v.groups:
            if g.group in names:
                bw[v.index][names[g.group]] = g.weight
    co = K.mesh_np(ob.data)
    acc = {}
    for vi, c in enumerate(co):
        res = kd.find_n(Vector(c), k)
        wsum = 0
        tmp = {}
        for (loc, idx, d) in res:
            w = 1.0 / (d + 1e-4) ** 2
            wsum += w
            for bn, bwv in bw[idx].items():
                tmp[bn] = tmp.get(bn, 0) + w * bwv
        if bias_bones:
            for bn, amt in bias_bones.items():
                tot = sum(tmp.values()) or 1
                for kk in tmp:
                    tmp[kk] *= (1 - amt)
                tmp[bn] = tmp.get(bn, 0) + amt * tot
        tot = sum(tmp.values()) or 1
        for bn, w in tmp.items():
            acc.setdefault(bn, []).append((vi, w / tot))
    for bn, lst in acc.items():
        g = ob.vertex_groups.get(bn) or ob.vertex_groups.new(name=bn)
        for vi, w in lst:
            if w > 1e-3:
                g.add([vi], w, 'REPLACE')
    m = ob.modifiers.new('armature', 'ARMATURE')
    m.object = ch['arm']
    ob.parent = ch['arm']


def dupatta(ch, coll):
    s = ch['s']
    J = ch['J']
    from .characters import Surface
    surf = Surface(ch['body'])
    sh = np.array(J['shoulder.L']) * 0.35 + np.array(J['upper_arm.L']) * 0.65
    top = sh + np.array([-0.004, 0.0, 0.040 * s])
    # centre line of the cloth: back panel (behind), over the shoulder, front panel down to the hip
    path = [
        np.array([0.105 * s, 0.13 * s, J['spine'].z - 0.06 * s]),
        np.array([0.110 * s, 0.11 * s, J['chest'].z + 0.07 * s]),
        top + np.array([0, 0.045 * s, -0.01 * s]),
        top,
        top + np.array([-0.004 * s, -0.050 * s, -0.012 * s]),
        np.array([0.098 * s, -0.135 * s, J['chest'].z + 0.07 * s]),
        np.array([0.112 * s, -0.165 * s, J['spine'].z]),
        np.array([0.125 * s, -0.175 * s, J['pelvis'].z - 0.06 * s]),
    ]
    path = np.array(path)
    cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    nrow = 60
    tt = np.linspace(0, cum[-1], nrow)
    P = np.stack([np.interp(tt, cum, path[:, j]) for j in range(3)], 1)
    ncol = 22
    verts = []
    pin_t = cum[3] / cum[-1]
    for j in range(nrow):
        t = j / (nrow - 1)
        fwd = P[min(j + 1, nrow - 1)] - P[max(j - 1, 0)]
        fwd /= np.linalg.norm(fwd)
        across = np.cross(fwd, [0, 0, 1.0]) if abs(fwd[2]) < 0.9 else np.cross(fwd, [0, 1.0, 0])
        across /= np.linalg.norm(across)
        # width: gathered at the pin, open lower down
        dpin = abs(t - pin_t)
        w = (0.045 + 0.125 * min(1.0, dpin / 0.42) ** 0.8) * s
        for i in range(ncol):
            u = i / (ncol - 1) - 0.5
            folds = (math.sin(u * math.pi * 5 + 0.6) * 0.007 + math.sin(u * math.pi * 11 + 1.9) * 0.0025) * s * min(1.0, dpin / 0.2 + 0.25)
            q = P[j] + across * u * w
            # push out of the body: keep >= 1.4 cm from the skin (over the kurta)
            loc, nrm, idx, d = surf.bvh.find_nearest(Vector(q))
            loc, nrm = np.array(loc), np.array(nrm)
            h = (q - loc) @ nrm
            q = q + nrm * (max(0.0, 0.016 * s - h) + folds)
            verts.append(q)
    faces = []
    for j in range(nrow - 1):
        for i in range(ncol - 1):
            faces.append((j * ncol + i, j * ncol + i + 1, (j + 1) * ncol + i + 1, (j + 1) * ncol + i))
    ob = K.new_mesh_obj('meera_dupatta', verts, faces, coll)
    # border: a gold-ish woven stripe along both long edges + fringe colour at the ends (UV u across)
    uv = ob.data.uv_layers.new(name='UVMap')
    for poly in ob.data.polygons:
        for li in poly.loop_indices:
            vi = ob.data.loops[li].vertex_index
            uv.data[li].uv = ((vi % ncol) / (ncol - 1), (vi // ncol) / (nrow - 1))
    m = fabric('meera_dupatta', C['dupatta'], rough=0.62, sheen=0.7, weave=900, bump=0.08, thin=0.15)
    nb = K.NB(m.node_tree)
    b = K.bsdf(m)
    uvn = nb.n('ShaderNodeUVMap', _uv_map='UVMap')
    sep = nb.n('ShaderNodeSeparateXYZ')
    nb.l(uvn, 'UV', sep, 'Vector')
    edge = nb.math('MINIMUM', sep.outputs['X'], nb.math('SUBTRACT', 1.0, sep.outputs['X']))
    stripe = nb.math('LESS_THAN', edge, 0.045)
    base = b.inputs['Base Color'].links[0].from_socket
    col = nb.n('ShaderNodeMix', _data_type='RGBA', _blend_type='MIX')
    nb.L.new(stripe, col.inputs['Factor'])
    nb.L.new(base, col.inputs[6])
    col.inputs[7].default_value = K.hex2lin('#C9A24E')
    nb.l(col, 2, b, 'Base Color')
    nb.L.new(nb.math('MULTIPLY', stripe, 0.6), b.inputs['Metallic'])
    _weights_from_body(ch, ob)
    finish(ob, m, thick=0.0010, smooth=0)
    # a small gold pin where it is gathered
    pin = bpy.data.objects.new('meera_dupatta_pin', _sphere_mesh('pin', 0.0042 * s))
    coll.objects.link(pin)
    pin.location = Vector(top + np.array([0, -0.006 * s, 0.012 * s]))
    pin.scale = (1.0, 0.6, 1.0)
    K.set_material(pin, metal('pin_gold', C['gold'], rough=0.25))
    bpy.context.view_layer.update()
    mw = pin.matrix_world.copy()
    pin.parent = ch['arm']
    pin.parent_type = 'BONE'
    pin.parent_bone = 'chest'
    pin.matrix_world = mw
    return ob


# ----------------------------------------------------------------------------------------------- Kabir
def dress_kabir(ch, coll):
    s = ch['s']
    J = ch['J']
    out = {}
    tee_m = fabric('kabir_tshirt', C['tshirt'], rough=0.82, sheen=0.55, weave=900, bump=0.07, var=0.06)
    neck_z = J['neck'].z

    def keep(cen, fs):
        k = np.isin(fs, [258, 259, 260, 263])
        # short sleeves: upper arm to ~45%
        for side, sg in (('L', 1), ('R', -1)):
            a = np.array(J[f'upper_arm.{side}'])
            e = np.array(J[f'forearm.{side}'])
            ax = (e - a) / np.linalg.norm(e - a)
            t = ((cen - a) @ ax) / np.linalg.norm(e - a)
            k &= ~((fs == 263) & (np.sign(cen[:, 0]) == sg) & (t > 0.46))
        k &= cen[:, 2] > J['pelvis'].z - 0.045 * s
        # crew neck
        r = np.hypot(cen[:, 0], (cen[:, 1] - J['neck'].y))
        k &= ~((cen[:, 2] > neck_z - 0.045 * s) & (r < 0.075 * s) & (cen[:, 1] < 0.02 * s))
        k &= ~((cen[:, 2] > neck_z - 0.005 * s))
        return k

    def offset(co, n):
        o = np.full(len(co), 0.012 * s)
        o += 0.016 * s * K.smoothstep(1.2 * s, 0.94 * s, co[:, 2])
        o[np.abs(co[:, 0]) > 0.16 * s] = 0.009 * s
        return o
    tee = garment_from_body(ch, 'kabir_tshirt', keep, offset, coll)
    wrinkles(tee, 0.0035 * s, 9.0)
    finish(tee, tee_m, thick=0.0018)
    out['tshirt'] = tee
    # ivory rib along the neckline: tube along the open boundary near the neck
    out['neckrib'] = neck_rib(ch, tee, coll)
    pants_m = fabric('kabir_pants', C['pants'], rough=0.7, sheen=0.35, weave=1100, bump=0.06)

    def keep_p(cen, fs):
        return (np.isin(fs, [256, 257]) | ((fs == 258) & (cen[:, 2] < J['pelvis'].z + 0.02 * s))) & (cen[:, 2] > 0.06 * s)

    def off_p(co, n):
        return 0.012 * s + 0.010 * s * K.smoothstep(0.15 * s, 0.55 * s, co[:, 2])
    pants = garment_from_body(ch, 'kabir_pants', keep_p, off_p, coll)
    finish(pants, pants_m, thick=0.0018)
    out['pants'] = pants
    thread_m = K.principled('kabir_thread', K.hex2lin(C['thread']), rough=0.75, sheen=0.5)
    K.noise_bump(thread_m, scale=900, strength=0.3)
    out['thread'] = wrist_ring(ch, 'R', 'kabir_thread', 0.0011 * s, 1.08, thread_m, coll, along=0.008 * s)
    out['thread2'] = wrist_ring(ch, 'R', 'kabir_thread2', 0.0010 * s, 1.10, thread_m, coll, along=0.0105 * s)
    mask_covered_skin(ch, [tee, pants])
    return out


def neck_rib(ch, tee, coll):
    s = ch['s']
    me = tee.data
    bm = bmesh.new()
    bm.from_mesh(me)
    edges = [e for e in bm.edges if e.is_boundary]
    J = ch['J']
    pts = []
    for e in edges:
        c = (e.verts[0].co + e.verts[1].co) / 2
        if c.z > J['neck'].z - 0.07 * s and abs(c.x) < 0.11 * s:
            pts.append(np.array(c))
    bm.free()
    pts = np.array(pts)
    cen = pts.mean(0)
    ang = np.arctan2(pts[:, 0] - cen[0], -(pts[:, 1] - cen[1]))
    order = np.argsort(ang)
    pts = pts[order]
    # smooth closed loop
    n = 96
    a = np.linspace(-math.pi, math.pi, n, endpoint=False)
    loop = np.stack([np.interp(a, ang[order], pts[:, j], period=2 * math.pi) for j in range(3)], 1)
    verts, faces = [], []
    minor = 8
    rt = 0.0042 * s
    for i in range(n):
        p = loop[i]
        t = loop[(i + 1) % n] - loop[i - 1]
        t /= np.linalg.norm(t)
        outv = p - cen
        outv[2] = 0
        outv /= np.linalg.norm(outv) + 1e-9
        up = np.cross(t, outv)
        for j in range(minor):
            b = 2 * math.pi * j / minor
            verts.append(p + outv * (math.cos(b) * rt * 0.6 + 0.0015 * s) + up * math.sin(b) * rt * 1.2)
    for i in range(n):
        for j in range(minor):
            i2, j2 = (i + 1) % n, (j + 1) % minor
            faces.append((i * minor + j, i2 * minor + j, i2 * minor + j2, i * minor + j2))
    ob = K.new_mesh_obj('kabir_neckrib', verts, faces, coll)
    m = fabric('kabir_neckrib', C['neck_rib'], rough=0.85, sheen=0.4, weave=1400, bump=0.15)
    K.set_material(ob, m)
    K.add_subsurf(ob, 1, 1)
    _weights_from_body(ch, ob)
    return ob


def dress(ch, coll):
    return dress_meera(ch, coll) if ch['kind'] == 'meera' else dress_kabir(ch, coll)
