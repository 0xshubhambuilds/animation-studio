"""Hands: CC0 Human Base Meshes realistic hand, subdivided, posed with handrig, nails added, placed by contacts.

Instances
  hand_L      left hand holding the padlock's left block (child of lock_root)
  hand_R_red  right hand pinching the red key head (child of key_red)
  hand_R_br   right hand pinching the brass bow (child of key_brass)
  hand_R_pr   right hand pressing the shackle with the thumb (child of lock_root, animated)
"""
import math
import os
import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector

import lockgeo as G
from b3d import MM, link, mesh_from, new_mat, hex_lin
from handrig import HandRig, FINGERS, rot

HBM = os.environ.get('HBM_BLEND', '/projects/sandbox/.work/assets/hbm/human-base-meshes-bundle-v1.4.1/'
                     'human_base_meshes_bundle.blend')

_BASE = {}


def base_mesh():
    if _BASE:
        return _BASE['V'], _BASE['F']
    with bpy.data.libraries.load(HBM, link=False) as (src, dst):
        dst.objects = ['Hand  - Realistic']
    ob = dst.objects[0]
    bpy.context.scene.collection.objects.link(ob)
    ob.location = (0, 0, 0)
    ob.modifiers.clear()
    sub = ob.modifiers.new('sub', 'SUBSURF')
    sub.levels = 2
    sub.render_levels = 2
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    V = np.array([v.co[:] for v in me.vertices]) * 1000.0
    Nn = np.array([v.normal[:] for v in me.vertices])
    F = [tuple(p.vertices) for p in me.polygons]
    _BASE['N'] = Nn
    bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.meshes.remove(me)
    _BASE['V'], _BASE['F'] = V, F
    _BASE['rig'] = HandRig(V)
    return V, F


def rig():
    base_mesh()
    return _BASE['rig']


# ------------------------------------------------------------------ poses
_OLD_GRIP = {
    'index': dict(mcp=58, pip=62, dip=28, spread=-3),
    'middle': dict(mcp=64, pip=66, dip=30, spread=0),
    'ring': dict(mcp=70, pip=70, dip=32, spread=3),
    'little': dict(mcp=74, pip=72, dip=34, spread=6),
    'thumb': dict(flex=18, abd=-38, roll=-28, mcp=14, ip=16),
}
_OLD_PINCH = {
    'index': dict(mcp=44, pip=52, dip=22, spread=-2),
    'middle': dict(mcp=60, pip=74, dip=38, spread=0),
    'ring': dict(mcp=72, pip=84, dip=44, spread=2),
    'little': dict(mcp=80, pip=86, dip=46, spread=4),
    'thumb': dict(flex=22, abd=-30, roll=-32, mcp=12, ip=10),
}
_OLD_PRESS = {
    'index': dict(mcp=62, pip=82, dip=42, spread=-2),
    'middle': dict(mcp=70, pip=88, dip=44, spread=0),
    'ring': dict(mcp=76, pip=90, dip=46, spread=2),
    'little': dict(mcp=82, pip=90, dip=46, spread=4),
    'thumb': dict(flex=-4, abd=-18, roll=-10, mcp=6, ip=8),
}


def pad_point(Vp, M, finger, R, toward):
    """Surface point on a finger pad: the posed vertex of that finger's distal segment furthest along 'toward'."""
    w = R.w[finger + '3'] if finger != 'thumb' else R.w['thumb2']
    sel = w > 0.85
    P = Vp[sel]
    k = np.argmax(P @ toward)
    return P[k]


def distal_vertices(Vp, R, finger):
    w = R.w[finger + '3'] if finger != 'thumb' else R.w['thumb2']
    return Vp[w > 0.6]


def solve_rigid(src_pts, dst_pts, weights=None):
    """Least squares rigid transform (Kabsch): R, t with dst ~ R src + t."""
    A = np.asarray(src_pts, float)
    B = np.asarray(dst_pts, float)
    w = np.ones(len(A)) if weights is None else np.asarray(weights, float)
    ca = (A * w[:, None]).sum(0) / w.sum()
    cb = (B * w[:, None]).sum(0) / w.sum()
    H = ((A - ca) * w[:, None]).T @ (B - cb)
    U, S, Vt = np.linalg.svd(H)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    D = np.diag([1, 1, d])
    Rm = Vt.T @ D @ U.T
    t = cb - Rm @ ca
    return Rm, t


# ------------------------------------------------------------------ nails
def nail_mesh(R, M, finger, mirror):
    """Nail plate on the dorsal side of the distal segment (rest frame), moved by the posed bone."""
    if finger == 'thumb':
        T = R.chains['thumb']
        a, b = T[2], T[3]
        bone = M['thumb2']
        w = R.w['thumb2']
        length_f, width_f = 0.50, 0.86
    else:
        J = R.chains[finger]
        a, b = J[2], J[3]
        bone = M[finger + '3']
        w = R.w[finger + '3']
        length_f, width_f = 0.50, 0.80
    V = R.V
    u = (b - a) / np.linalg.norm(b - a)
    dors = np.array([0.0, -1.0, 0.0])
    dors = dors - (dors @ u) * u
    dors /= np.linalg.norm(dors)
    side = np.cross(u, dors)
    seg = np.linalg.norm(b - a)
    sel = w > 0.5
    P = V[sel] - a
    pu, pv, pw = P @ u, P @ side, P @ dors
    # finger half-width and dorsal height as functions of u
    c_u = seg * 0.70
    band = np.abs(pu - c_u) < 2.5
    half_w = np.percentile(np.abs(pv[band]), 95) if band.sum() > 5 else 6.0
    top = pw[band].max() if band.sum() > 5 else 6.0
    L = seg * length_f
    Wn = 2 * half_w * width_f
    u_end = seg - (2.6 if finger != 'thumb' else 3.0)
    u0 = u_end - L
    # plate surface: cylinder-ish across, slight curve along
    nu, nv = 14, 12
    rad = half_w * 1.05
    verts, faces = [], []
    tips_u = pu.max()
    for j in range(nu + 1):
        s = j / nu
        uu = u0 + s * L
        # dorsal height of the skin at this u (max over the band)
        bj = np.abs(pu - uu) < 1.6
        h = pw[bj].max() if bj.sum() > 3 else top
        h = min(h, top + 0.6)
        if uu > tips_u - 3.0:
            h = min(h, top * 0.92)
        for i in range(nv + 1):
            tv = (i / nv - 0.5) * 2
            vv = tv * Wn / 2
            # round the outline: narrower at the root, rounded free edge
            sag = rad - math.sqrt(max(rad ** 2 - vv ** 2, 0.0))
            root_sink = 0.55 * (1 - s) ** 3
            lift = 0.10 + 0.22 * max(0, s - 0.85) / 0.15
            ww = h + lift - sag * 1.15 - root_sink
            verts.append(a + uu * u + vv * side + ww * dors)
    for j in range(nu):
        for i in range(nv):
            k = j * (nv + 1) + i
            faces.append((k, k + 1, k + nv + 2, k + nv + 1))
    Vn = np.array(verts)
    # thickness: second layer below
    inner = Vn - dors * 0.42
    allv = np.vstack([Vn, inner])
    off = len(Vn)
    f2 = [tuple(reversed([x + off for x in f])) for f in faces]
    # rim
    rim = []
    ring = [j * (nv + 1) for j in range(nu + 1)] + [nu * (nv + 1) + i for i in range(1, nv + 1)] + \
           [j * (nv + 1) + nv for j in range(nu - 1, -1, -1)] + [i for i in range(nv - 1, 0, -1)]
    for k in range(len(ring)):
        p, q = ring[k], ring[(k + 1) % len(ring)]
        rim.append((q, p, p + off, q + off))
    allf = faces + f2 + rim
    # move with the bone
    Vh = np.c_[allv, np.ones(len(allv))]
    posed = (Vh @ bone.T)[:, :3]
    # per-vertex 'free edge' factor for shading (whiter tip)
    free = np.array([((k % (nu + 1) * 0) or 0) for k in range(len(allv))], float)
    return posed, allf


def mirror_mesh(V, F):
    V = V.copy()
    V[:, 0] *= -1
    F = [tuple(reversed(f)) for f in F]
    return V, F


# ------------------------------------------------------------------ materials
def skin_material():
    if 'skin' in bpy.data.materials:
        return bpy.data.materials['skin']
    m, nb = new_mat('skin')
    out = nb.n('ShaderNodeOutputMaterial', (900, 0))
    b = nb.n('ShaderNodeBsdfPrincipled', (600, 0))
    b.subsurface_method = 'BURLEY'
    b.inputs['Roughness'].default_value = 0.5
    b.inputs['Subsurface Weight'].default_value = 0.75
    b.inputs['Subsurface Radius'].default_value = (1.0, 0.32, 0.16)
    b.inputs['Subsurface Scale'].default_value = 0.0022
    b.inputs['Specular IOR Level'].default_value = 0.32
    b.inputs['Coat Weight'].default_value = 0.0
    b.inputs['Sheen Weight'].default_value = 0.12
    b.inputs['Sheen Roughness'].default_value = 0.4
    tc = nb.n('ShaderNodeTexCoord', (-900, 0))
    # tone variation
    n1 = nb.n('ShaderNodeTexNoise', (-700, 200))
    n1.inputs['Scale'].default_value = 60.0
    n1.inputs['Detail'].default_value = 3.0
    nb.l(tc.outputs['Object'], n1.inputs['Vector'])
    base = nb.n('ShaderNodeMix', (-400, 200), _data_type='RGBA')
    base.inputs[6].default_value = hex_lin('#9A5F45')
    base.inputs[7].default_value = hex_lin('#B27558')
    nb.l(n1.outputs['Fac'], base.inputs['Factor'])
    # redness attribute (knuckles, finger tips)
    at = nb.n('ShaderNodeAttribute', (-700, -100), _attribute_name='red', _attribute_type='GEOMETRY')
    redm = nb.n('ShaderNodeMix', (-150, 150), _data_type='RGBA', _blend_type='MIX')
    redm.inputs[7].default_value = hex_lin('#A4503C')
    nb.l(at.outputs['Fac'], redm.inputs['Factor'])
    nb.l(base.outputs[2], redm.inputs[6])
    nb.l(redm.outputs[2], b.inputs['Base Color'])
    # pores + fine wrinkles
    n2 = nb.n('ShaderNodeTexVoronoi', (-700, -350))
    n2.inputs['Scale'].default_value = 2600.0
    nb.l(tc.outputs['Object'], n2.inputs['Vector'])
    n3 = nb.n('ShaderNodeTexNoise', (-700, -600))
    n3.inputs['Scale'].default_value = 900.0
    n3.inputs['Detail'].default_value = 6.0
    nb.l(tc.outputs['Object'], n3.inputs['Vector'])
    hmix = nb.n('ShaderNodeMath', (-400, -450), _operation='MULTIPLY_ADD')
    hmix.inputs[1].default_value = 0.6
    nb.l(n2.outputs['Distance'], hmix.inputs[0])
    nb.l(n3.outputs['Fac'], hmix.inputs[2])
    bp = nb.n('ShaderNodeBump', (200, -400))
    bp.inputs['Strength'].default_value = 0.35
    bp.inputs['Distance'].default_value = 0.00005
    nb.l(hmix.outputs[0], bp.inputs['Height'])
    nb.l(bp.outputs['Normal'], b.inputs['Normal'])
    # roughness variation
    rr = nb.n('ShaderNodeMapRange', (200, -150))
    rr.inputs['To Min'].default_value = 0.42
    rr.inputs['To Max'].default_value = 0.62
    nb.l(n3.outputs['Fac'], rr.inputs['Value'])
    nb.l(rr.outputs['Result'], b.inputs['Roughness'])
    nb.l(b.outputs['BSDF'], out.inputs['Surface'])
    return m


def nail_material():
    if 'nail' in bpy.data.materials:
        return bpy.data.materials['nail']
    m, nb = new_mat('nail')
    out = nb.n('ShaderNodeOutputMaterial', (600, 0))
    b = nb.n('ShaderNodeBsdfPrincipled', (300, 0))
    b.inputs['Base Color'].default_value = hex_lin('#B97F6E')
    b.inputs['Roughness'].default_value = 0.3
    b.inputs['Coat Weight'].default_value = 0.35
    b.inputs['Coat Roughness'].default_value = 0.12
    b.inputs['Subsurface Weight'].default_value = 0.4
    b.inputs['Subsurface Radius'].default_value = (1.0, 0.5, 0.35)
    b.inputs['Subsurface Scale'].default_value = 0.0008
    b.subsurface_method = 'BURLEY'
    nb.l(b.outputs['BSDF'], out.inputs['Surface'])
    return m


def redness(R, Vp_rest):
    """Per-vertex redness near dorsal knuckles, finger tips and around the thumb (rest-frame computation)."""
    V = R.V
    red = np.zeros(len(V))
    for f in FINGERS:
        J = R.chains[f]
        for k, amt in ((0, 0.35), (1, 0.45), (2, 0.35)):
            d = np.linalg.norm(V - J[k] - np.array([0, -4.0, 0]), axis=1)
            red = np.maximum(red, amt * np.exp(-(d / 5.5) ** 2))
        d = np.linalg.norm(V - J[3], axis=1)
        red = np.maximum(red, 0.55 * np.exp(-(d / 9.0) ** 2))
    T = R.chains['thumb']
    d = np.linalg.norm(V - T[3], axis=1)
    red = np.maximum(red, 0.5 * np.exp(-(d / 10.0) ** 2))
    return np.clip(red, 0, 1)


# ------------------------------------------------------------------ instances
def make_hand(name, pose, mirror, Rw, tw, parent, coll=None):
    """Create a posed hand object. Rw/tw map hand-rest-frame mm -> parent-frame mm."""
    R = rig()
    V, F = base_mesh()
    Vp, M = R.pose(pose)
    red = redness(R, V)
    nails = [nail_mesh(R, M, f, mirror) for f in FINGERS + ['thumb']]
    Fh = F
    if mirror:
        Vp, Fh = mirror_mesh(Vp, F)
    Vw = (Rw @ Vp.T).T + tw
    ob = mesh_from(name, Vw * MM, Fh, smooth=True, coll=coll)
    ob.data.materials.append(skin_material())
    attr = ob.data.attributes.new('red', 'FLOAT', 'POINT')
    attr.data.foreach_set('value', red.astype(np.float32))
    ob.parent = parent
    # nails as one object
    nv, nf = [], []
    for (pv, pf) in nails:
        if mirror:
            pv, pf = mirror_mesh(pv, pf)
        off = sum(len(x) for x in nv)
        nv.append((Rw @ pv.T).T + tw)
        nf += [tuple(i + off for i in f) for f in pf]
    nob = mesh_from(name + '_nails', np.vstack(nv) * MM, nf, smooth=True, coll=coll)
    nob.data.materials.append(nail_material())
    nob.parent = parent
    sub = ob.modifiers.new('sub', 'SUBSURF')
    sub.levels = 0
    sub.render_levels = 1
    return ob, nob, Vw


def frame_from(x_axis, y_hint):
    x = np.asarray(x_axis, float)
    x /= np.linalg.norm(x)
    y = np.asarray(y_hint, float)
    y = y - (y @ x) * x
    y /= np.linalg.norm(y)
    z = np.cross(x, y)
    return np.stack([x, y, z], 1)


def place_by_pads(pose, mirror, thumb_dst, index_dst, fore_dst_dir, thumb_push, index_push):
    """Rigid placement: thumb pad -> thumb_dst, index pad -> index_dst, wrist->knuckles roughly along fore_dst_dir.

    thumb_push / index_push: unit vectors (parent frame) pointing from each pad into the object it touches.
    """
    R = rig()
    Vp, M = R.pose(pose)
    if mirror:
        Vp = Vp * np.array([-1, 1, 1])
    # pad surface points in hand frame: choose the vertex of each distal segment facing the other pad
    wT = R.w['thumb2'] > 0.8
    wI = R.w['index3'] > 0.8
    PT, PI = Vp[wT], Vp[wI]
    cT, cI = PT.mean(0), PI.mean(0)
    dTI = (cI - cT) / np.linalg.norm(cI - cT)
    pT = PT[np.argmax(PT @ dTI)]
    pI = PI[np.argmax(PI @ -dTI)]
    # wrist -> middle knuckle direction in hand frame
    J = R.chains['middle']
    wrist = np.array([10.0, 0.0, -20.0])
    fore = J[0] - wrist
    if mirror:
        fore = fore * np.array([-1, 1, 1])
        wrist = wrist * np.array([-1, 1, 1])
    # build frames: primary axis = pad-to-pad, secondary = forearm direction
    src = frame_from(pI - pT, fore)
    dst = frame_from(np.asarray(index_dst) - np.asarray(thumb_dst), fore_dst_dir)
    Rw = dst @ src.T
    mid_src = (pT + pI) / 2
    mid_dst = (np.asarray(thumb_dst) + np.asarray(index_dst)) / 2
    tw = mid_dst - Rw @ mid_src
    gap_src = np.linalg.norm(pI - pT)
    gap_dst = np.linalg.norm(np.asarray(index_dst) - np.asarray(thumb_dst))
    return Rw, tw, gap_src, gap_dst


def body_sdf(P):
    """Signed distance (mm) to the padlock body (rounded box), lock frame."""
    x0, x1 = G.BODY_X
    y0, y1 = G.BODY_Y
    z0, z1 = G.BODY_Z
    r = G.BODY_CORNER_R
    c = np.array([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2])
    h = np.array([(x1 - x0) / 2, (y1 - y0) / 2, (z1 - z0) / 2])
    q = np.abs(P - c) - h
    return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(np.max(q, axis=1), 0)


def box_sdf(lo, hi):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    c, h = (lo + hi) / 2, (hi - lo) / 2

    def f(P):
        q = np.abs(P - c) - h
        return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(np.max(q, axis=1), 0)
    return f


POSE_GRIP_L = {
    'index': dict(mcp=40, pip=55, dip=25, spread=-2),
    'middle': dict(mcp=45, pip=60, dip=28, spread=0),
    'ring': dict(mcp=55, pip=70, dip=32, spread=3),
    'little': dict(mcp=62, pip=75, dip=34, spread=6),
    'thumb': dict(flex=15, abd=-30, roll=-25, mcp=12, ip=14),
}
POSE_PINCH = {
    'index': dict(mcp=62, pip=80, dip=38, spread=-2),
    'middle': dict(mcp=72, pip=88, dip=44, spread=0),
    'ring': dict(mcp=78, pip=90, dip=46, spread=2),
    'little': dict(mcp=82, pip=90, dip=46, spread=4),
    'thumb': dict(flex=8, abd=-10, roll=-20, mcp=10, ip=18),
}
POSE_PRESS = {
    'index': dict(mcp=65, pip=85, dip=42, spread=-2),
    'middle': dict(mcp=72, pip=90, dip=44, spread=0),
    'ring': dict(mcp=78, pip=92, dip=46, spread=2),
    'little': dict(mcp=84, pip=92, dip=46, spread=4),
    'thumb': dict(flex=0, abd=-15, roll=-10, mcp=8, ip=10),
}
SOLVED = {}


def solved(name):
    if name in SOLVED:
        return SOLVED[name]
    if name == 'grip':
        contacts = [('thumb', np.array([-15.0, G.BODY_Y[0] - 0.15, 24.0]), np.array([0, 1.0, 0])),
                    ('index', np.array([-16.5, G.BODY_Y[1] + 0.15, 28.0]), np.array([0, -1.0, 0])),
                    ('middle', np.array([-17.5, G.BODY_Y[1] + 0.15, 14.0]), np.array([0, -1.0, 0]))]
        r = solve_contacts(POSE_GRIP_L, True, contacts, (0.55, 0.45, 0.70), sdf=body_sdf)
    elif name in ('pinch_red', 'pinch_br'):
        half = 2.3 if name == 'pinch_red' else 1.0
        head = box_sdf((-13.4, -half, -31.0), (11.8, half, -5.5)) if name == 'pinch_red' else \
            box_sdf((-13.2, -half, -29.6), (11.6, half, -5.0))
        contacts = [('thumb', np.array([3.0, -half - 0.15, -16.5]), np.array([0, 1.0, 0])),
                    ('index_side', np.array([4.0, half + 0.15, -15.0]), np.array([0, -1.0, 0]))]
        r = solve_contacts(POSE_PINCH, False, contacts, (0.12, 0.05, 1.0), sdf=head)
    elif name == 'press':
        top = G.ARC_CENTER_LOCKED + G.LEG_X + G.SHACKLE_R + G.POP_H
        contacts = [('thumb', np.array([-1.0, -0.6, top + 0.15]), np.array([0, 0, -1.0]))]
        r = solve_contacts(POSE_PRESS, False, contacts, (-0.55, 0.25, -0.80))
    SOLVED[name] = r
    return r


def build_hands(H, M, report=True):
    coll = bpy.context.scene.collection
    out = {}
    pose, Rw, tw, rep = solved('grip')
    obL, nL, VwL = make_hand('hand_L', pose, True, Rw, tw, H['root'], coll)
    out['hand_L'] = (obL, nL)
    if report:
        d = body_sdf(VwL)
        print('hand_L', rep['terms'], rep['angles'], f'min sdf {d.min():.2f}')
    for key, name, sk in (('key_red', 'hand_R_red', 'pinch_red'), ('key_brass', 'hand_R_br', 'pinch_br')):
        pose, Rw, tw, rep = solved(sk)
        ob, nob, Vw = make_hand(name, pose, False, Rw, tw, H[key], coll)
        out[name] = (ob, nob)
        if report:
            print(name, rep['terms'], rep['angles'])
    pose, Rw, tw, rep = solved('press')
    ob, nob, Vw = make_hand('hand_R_pr', pose, False, Rw, tw, H['root'], coll)
    pr = bpy.data.objects.new('press_rig', None)
    coll.objects.link(pr)
    pr.parent = H['root']
    ob.parent = pr
    nob.parent = pr
    out['hand_R_pr'] = (ob, nob)
    H['press_rig'] = pr
    if report:
        print('press', rep['terms'], rep['angles'])
    H['hands'] = out
    return out


def apply_hands(H, s):
    """Per-frame visibility/press offset (the pinching hands ride on their keys)."""
    if 'hands' not in H:
        return
    for name, key in (('hand_R_red', 'key_red'), ('hand_R_br', 'key_brass')):
        if name in H['hands']:
            hide = H[key].hide_render
            for ob in H['hands'][name]:
                ob.hide_render = hide
    off = s['press']
    pr = H['press_rig']
    pr.location = (off[0] * MM, off[1] * MM, off[2] * MM)
    hide = s['t'] < 25.9
    for ob in H['hands']['hand_R_pr']:
        ob.hide_render = hide
    # right pinching hand on the brass key leaves with the key; hidden once the press hand arrives
    if s['t'] >= 25.9:
        for ob in H['hands']['hand_R_br']:
            ob.hide_render = True


# ------------------------------------------------------------------ contact solver
from scipy.optimize import minimize
from scipy.spatial.transform import Rotation as SR

PARAMS = [('thumb', 'flex'), ('thumb', 'abd'), ('thumb', 'roll'), ('thumb', 'mcp'), ('thumb', 'ip'),
          ('index', 'mcp'), ('index', 'pip'), ('index', 'dip'), ('middle', 'mcp'), ('middle', 'pip'),
          ('middle', 'dip')]


def pad_rest(finger):
    """Rest-frame pad surface point and outward normal for a finger's distal segment.
    'index_side': radial (thumb-facing) side of the index middle phalanx (lateral key pinch)."""
    R = rig()
    V, N = R.V, _BASE['N']
    if finger == 'index_side':
        J = R.chains['index']
        a, b = J[1], J[2]
        w = R.w['index2']
        u = (b - a) / np.linalg.norm(b - a)
        toward = np.array([1.0, 0.0, 0.0])
        toward = toward - (toward @ u) * u
        toward /= np.linalg.norm(toward)
        seg = np.linalg.norm(b - a)
        t = (V - a) @ u
        sel = (w > 0.6) & (np.abs(t - 0.5 * seg) < 3.0)
        idx = np.where(sel)[0]
        k = idx[np.argmax(V[idx] @ toward)]
        return V[k].copy(), N[k] / np.linalg.norm(N[k])
    if finger == 'thumb':
        T = R.chains['thumb']
        a, b = T[2], T[3]
        w = R.w['thumb2']
        J = R.chains['index']
        toward = J[3] - (a + b) / 2
    else:
        J = R.chains[finger]
        a, b = J[2], J[3]
        w = R.w[finger + '3']
        toward = np.array([0.0, 1.0, 0.0])
    u = (b - a) / np.linalg.norm(b - a)
    toward = toward - (toward @ u) * u
    toward /= np.linalg.norm(toward)
    seg = np.linalg.norm(b - a)
    t = ((V - a) @ u)
    idx = np.array([], int)
    for thr, band in ((0.8, 2.5), (0.5, 3.5), (0.3, 5.0)):
        sel = (w > thr) & (np.abs(t - 0.62 * seg) < band)
        idx = np.where(sel)[0]
        if len(idx) > 3:
            break
    if len(idx) == 0:
        d = np.linalg.norm(V - (a + 0.62 * (b - a)), axis=1)
        idx = np.argsort(d)[:60]
    k = idx[np.argmax(V[idx] @ toward)]
    n = N[k] / np.linalg.norm(N[k])
    return V[k].copy(), n


def mirrorv(v):
    return v * np.array([-1.0, 1.0, 1.0])


def solve_contacts(base_pose, mirror, contacts, fore_dir, wrist_hint=None, sdf=None, iters=400, fixed=()):
    """Optimise selected pose angles + rigid transform so pads meet their targets.

    contacts: list of (finger, target_point_mm, inward_normal) in the parent frame.
    Returns pose, Rw, tw, report.
    """
    R = rig()
    pads = {f: pad_rest(f) for f, _, _ in contacts}
    J = R.chains['middle']
    wrist = np.array([12.0, 2.0, -22.0])
    knuck = J[0]
    sub = R.V[::7]
    names = [p for p in PARAMS if p not in fixed]
    x0 = np.array([base_pose.get(f, {}).get(k, 0.0) for f, k in names])
    tgt = np.array([c[1] for c in contacts])
    cen = tgt.mean(0)

    def build(x):
        pose = {f: dict(v) for f, v in base_pose.items()}
        for (f, k), v in zip(names, x[:len(names)]):
            pose.setdefault(f, {})[k] = float(v)
        return pose

    def posed_pts(pose):
        M = R.bone_mats(pose)
        out = []
        for f, _, _ in contacts:
            pr, nr = pads[f]
            bone = M['thumb2'] if f == 'thumb' else (M['index2'] if f == 'index_side' else M[f + '3'])
            p = (bone @ np.r_[pr, 1])[:3]
            n = bone[:3, :3] @ nr
            if mirror:
                p, n = mirrorv(p), mirrorv(n)
            out.append((p, n))
        w_, k_ = wrist, knuck
        if mirror:
            w_, k_ = mirrorv(w_), mirrorv(k_)
        return out, M, w_, k_

    def rigid_init(pts):
        A = np.array([p for p, _ in pts])
        if len(A) >= 2:
            Rm, t = solve_rigid(A, tgt)
        else:
            Rm, t = np.eye(3), tgt[0] - A[0]
        return SR.from_matrix(Rm).as_rotvec(), t

    pts0, _, _, _ = posed_pts(build(x0))
    rv0, t0 = rigid_init(pts0)
    X0 = np.r_[x0, rv0, t0]
    fore_dir = np.asarray(fore_dir, float) / np.linalg.norm(fore_dir)

    def cost(X, verbose=False):
        pose = build(X)
        Rm = SR.from_rotvec(X[len(names):len(names) + 3]).as_matrix()
        t = X[len(names) + 3:]
        pts, M, w_, k_ = posed_pts(pose)
        c = 0.0
        terms = {}
        for (f, target, inward), (p, n) in zip(contacts, pts):
            pw = Rm @ p + t
            nw = Rm @ n
            e = np.sum((pw - target) ** 2)
            a = (1 + nw @ np.asarray(inward)) ** 2      # outward pad normal should oppose the inward normal
            c += 4.0 * e + 60.0 * a
            terms[f] = (np.sqrt(e), nw @ np.asarray(inward))
        fw = Rm @ (k_ - w_)
        fw /= np.linalg.norm(fw)
        c += 160.0 * (1 - fw @ fore_dir) ** 2
        # priors
        for (f, k), v, v0 in zip(names, X[:len(names)], x0):
            wgt = 0.5 if f != 'thumb' else 0.35
            c += wgt * ((v - v0) / 10.0) ** 2
        if sdf is not None:
            Vp = np.zeros((len(sub), 3))
            Vh = np.c_[sub, np.ones(len(sub))]
            # only rigid-ish approx: pose the subset
            for kname, w in R.w.items():
                Vp += w[::7, None] * (Vh @ M[kname].T)[:, :3]
            if mirror:
                Vp = Vp * np.array([-1.0, 1.0, 1.0])
            Vw = (Rm @ Vp.T).T + t
            d = sdf(Vw)
            c += 30.0 * np.sum(np.minimum(d + 0.2, 0) ** 2)
            terms['pen'] = float(d.min())
        if verbose:
            return c, terms
        return c

    LIM = {('thumb', 'flex'): (-15, 45), ('thumb', 'abd'): (-55, 5), ('thumb', 'roll'): (-55, 10),
           ('thumb', 'mcp'): (-5, 45), ('thumb', 'ip'): (-10, 60)}
    bnds = []
    for f, k in names:
        if (f, k) in LIM:
            bnds.append(LIM[(f, k)])
        elif k == 'mcp':
            bnds.append((-5, 90))
        elif k == 'pip':
            bnds.append((0, 105))
        elif k == 'dip':
            bnds.append((0, 70))
        else:
            bnds.append((-15, 15))
    bnds += [(None, None)] * 6
    X0 = np.array([np.clip(v, lo if lo is not None else -1e9, hi if hi is not None else 1e9)
                   for v, (lo, hi) in zip(X0, bnds)])
    res = minimize(cost, X0, method='Powell', bounds=bnds, options=dict(maxiter=iters * 20, xtol=1e-3, ftol=1e-6))
    X = res.x
    res = minimize(cost, X, method='L-BFGS-B', bounds=bnds, options=dict(maxiter=iters))
    X = res.x
    c, terms = cost(X, verbose=True)
    pose = build(X)
    Rm = SR.from_rotvec(X[len(names):len(names) + 3]).as_matrix()
    t = X[len(names) + 3:]
    return pose, Rm, t, dict(cost=float(c), terms=terms, angles={f'{f}.{k}': round(float(v), 1) for (f, k), v in
                                                               zip(names, X[:len(names)])})
