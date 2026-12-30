"""Meera Sharma and Kabir Sharma: the locked recurring cast (bible/characters.md), built from the CC0
Blender Studio stylized base meshes.

Every look decision lives in PROFILES; geometry is generated from the profile, so every shot (and every future
episode) gets the identical character. Coordinates: front = -Y, up = +Z, the character's left = +X.
"""
import math
import random
import collections

import bmesh
import bpy
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

from . import common as K
from . import rig as RG

PROFILES = {
    'meera': dict(
        base='GEO-body_female_stylized', scale=0.985, eye=(0.0473, -0.0804, 1.4633), eye_r=0.0387,
        skin='#84533A', lips='#6B3330', blush=0.14, iris='#4E3019', iris_r=0.42,
        torso=0.17, hips=0.15, belly=0.022, cheeks=0.0055, jaw_w=1.065, face_len=0.003, folds=0.0013, rest_lid=0.17,
        hair='#141010', silver='#B9B6B0', brow='#1B1412', lash_len=0.0085, brow_band=0.0062,
    ),
    'kabir': dict(
        base='GEO-body_male_stylized', scale=0.93, eye=(0.0407, -0.0843, 1.63), eye_r=0.0387,
        skin='#7A4B33', lips='#5F332D', blush=0.07, iris='#432916', iris_r=0.45,
        torso=-0.09, hips=-0.05, belly=0.0, cheeks=-0.0015, jaw_w=0.94, face_len=0.004, folds=0.0, rest_lid=0.04, arm_thin=0.84, shoulder_w=0.93,
        hair='#0F0C0B', silver=None, brow='#120E0C', lash_len=0.0058, brow_band=0.0088,
    ),
}


# ----------------------------------------------------------------------------------------------- geometry
def load_body(kind, coll):
    P = PROFILES[kind]
    with bpy.data.libraries.load(K.HBM, link=False) as (src, dst):
        dst.objects = [P['base']]
    ob = dst.objects[0]
    ob.name = f'{kind}_body'
    ob.data.name = f'{kind}_body'
    coll.objects.link(ob)
    ob.location = (0, 0, 0)
    ob.animation_data_clear()
    for m in list(ob.modifiers):
        ob.modifiers.remove(m)
    return ob


def gauss(d, s):
    return np.exp(-0.5 * (d / s) ** 2)


def reshape_fn(kind, co_ref):
    """Returns f(points)->points implementing the profile's proportion changes (rest pose)."""
    P = PROFILES[kind]
    eye = np.array(P['eye'])

    def f(p):
        p = np.array(p, dtype=float, copy=True)
        x, y, z = p[:, 0], p[:, 1], p[:, 2]
        # torso fullness / leanness: radial in x/y around the body axis, masked away from the arms and head
        axis_y = -0.01
        ax = np.abs(x)
        half = 0.105 + 0.06 * K.smoothstep(1.25, 0.86, z)          # rough torso half width by height
        tm = (1 - K.smoothstep(half, half + 0.045, ax)) * K.smoothstep(0.62, 0.80, z) * (1 - K.smoothstep(1.22, 1.30, z))
        hm = K.smoothstep(0.70, 0.86, z) * (1 - K.smoothstep(0.92, 1.0, z)) * (1 - K.smoothstep(0.16, 0.22, ax))
        k = 1 + P['torso'] * tm + P['hips'] * hm
        x *= k
        y[:] = axis_y + (y - axis_y) * (1 + 0.7 * (k - 1))
        # belly (front, soft)
        bel = gauss(np.hypot(x / 1.4, z - 0.97), 0.07) * (y < 0.02)
        y -= P['belly'] * bel
        # face: cheeks, jaw width, face length (head only: above the neck, in front of the ears)
        head = K.smoothstep(1.27 * eye[2] / 1.4633, 1.31 * eye[2] / 1.4633, z)
        below_eye = (1 - K.smoothstep(eye[2] - 0.03, eye[2] + 0.005, z)) * head * (y < -0.01)
        x *= 1 + (P['jaw_w'] - 1) * below_eye
        for sgn in (1, -1):
            c = np.array([sgn * 0.058, eye[1] - 0.025, eye[2] - 0.062])
            d = np.linalg.norm(p - c, axis=1)
            w = gauss(d, 0.02) * head
            nrm = np.stack([np.full_like(x, sgn * 0.75), np.full_like(x, -0.62), np.full_like(x, 0.15)], 1)
            p += (P['cheeks'] * w)[:, None] * nrm
        chin = gauss(np.hypot(x, (z - (eye[2] - 0.115))), 0.03) * head * (y < -0.04)
        z -= P['face_len'] * chin
        # nasolabial folds (age): a soft groove from the nose wing to just outside the mouth corner
        if P.get('folds'):
            for sgn in (1, -1):
                a = np.array([sgn * 0.028, eye[1] - 0.062, eye[2] - 0.050])
                b = np.array([sgn * 0.050, eye[1] - 0.040, eye[2] - 0.088])
                ab = b - a
                t = np.clip(((p - a) @ ab) / (ab @ ab), 0, 1)
                dseg = np.linalg.norm(p - (a + t[:, None] * ab), axis=1)
                w = gauss(dseg, 0.0032) * head * (y < -0.05) * np.sin(np.pi * np.clip(t * 0.9 + 0.08, 0, 1))
                nrm = np.array([sgn * 0.62, -0.78, 0.05])
                p -= (P['folds'] * w)[:, None] * nrm
                # the cheek just outside the fold sits a little fuller
                w2 = gauss(dseg - 0.006, 0.004) * head * (y < -0.05) * ((p - a) @ np.array([sgn, 0.3, 0]) > 0)
                p += (0.45 * P['folds'] * w2)[:, None] * nrm
        # overall scale about the floor
        p *= P['scale']
        return p
    return f


def thin_limbs(ob, kind):
    """Teen build: slimmer arms (radial about the bone lines) and narrower shoulders."""
    P = PROFILES[kind]
    if not P.get('arm_thin'):
        return
    me = ob.data
    co = K.mesh_np(me)
    J = RG.joints(me, co)
    vs = RG.vert_sets(me)
    n = len(co)
    owner = np.array([max(vs[i]) for i in range(n)])
    out = co.copy()
    for s_, sg in (('L', 1), ('R', -1)):
        side = (co[:, 0] * sg) > 0.02
        chain = [np.array(J[f'upper_arm.{s_}']), np.array(J[f'forearm.{s_}']), np.array(J[f'hand.{s_}'])]
        m = side & np.isin(owner, [263, 262, 260])
        p = co[m]
        best = np.full(len(p), 1e9)
        proj = np.zeros_like(p)
        for a, b in zip(chain, chain[1:]):
            ab = b - a
            t = np.clip(((p - a) @ ab) / (ab @ ab), 0, 1)
            q = a + t[:, None] * ab
            d = np.linalg.norm(p - q, axis=1)
            better = d < best
            best[better] = d[better]
            proj[better] = q[better]
        # fade near the shoulder cap and the wrist so the joins stay smooth
        da = np.linalg.norm(p - chain[0], axis=1)
        dw = np.linalg.norm(p - chain[2], axis=1)
        w = K.smoothstep(0.02, 0.09, da) * K.smoothstep(0.0, 0.05, dw)
        w = np.where(owner[m] == 260, w * 0.5, w)
        k = 1 - (1 - P['arm_thin']) * w
        out[m] = proj + (p - proj) * k[:, None]
    # shoulders narrower: pull |x| in above the chest, arms move with it
    zsh = J['upper_arm.L'].z
    ms = K.smoothstep(zsh - 0.16, zsh - 0.02, co[:, 2]) * (1 - K.smoothstep(J['head'].z - 0.02, J['head'].z + 0.04, co[:, 2]))
    neckx = 0.06
    ax = np.abs(out[:, 0])
    shrink = (1 - P['shoulder_w']) * ms * K.smoothstep(neckx, neckx + 0.08, ax)
    out[:, 0] = np.sign(out[:, 0]) * (ax - (ax - neckx).clip(0) * shrink)
    K.mesh_set_np(me, out)


def apply_reshape(ob, kind):
    thin_limbs(ob, kind)
    me = ob.data
    co = K.mesh_np(me)
    f = reshape_fn(kind, co)
    K.mesh_set_np(me, f(co))
    return f


# ----------------------------------------------------------------------------------------------- face keys
def _add_key(ob, name, co):
    if not ob.data.shape_keys:
        ob.shape_key_add(name='Basis', from_mix=False)
    kb = ob.shape_key_add(name=name, from_mix=False)
    kb.data.foreach_set('co', co.astype(np.float64).ravel())
    kb.slider_min, kb.slider_max = 0.0, 1.0
    return kb


def rot_x(p, c, ang):
    """Rotate points p about the X axis through c by per-point angle ang (rad, + = top moves toward -Y/down)."""
    d = p - c
    ca, sa = np.cos(ang), np.sin(ang)
    y = d[:, 1] * ca + d[:, 2] * sa
    z = -d[:, 1] * sa + d[:, 2] * ca
    out = d.copy()
    out[:, 1], out[:, 2] = y, z
    return out + c


def face_keys(ob, kind, eye_c, jaw_hinge, lip_z, s):
    """Shape keys: blink (4 in-betweens per eye), jaw_open, smile, round, brow_up.L/R, brow_knit, dimple.R."""
    me = ob.data
    co = K.mesh_np(me)
    vs = RG.vert_sets(me)
    n = len(co)
    owner = np.array([max(vs[i]) for i in range(n)])
    inset = np.array([bool(vs[i] & {27, 28, 37, 44, 46, 47, 48, 49, 45}) for i in range(n)])
    keys = {}
    for side, sgn in (('L', 1), ('R', -1)):
        c = np.array(eye_c[side])
        d = co - c
        dist = np.linalg.norm(d, axis=1)
        el = np.degrees(np.arctan2(d[:, 2], -d[:, 1]))
        az = np.degrees(np.arctan2(sgn * d[:, 0], -d[:, 1]))      # + = outward (temple side)
        near = (dist < 0.085 * s) & inset & (np.abs(az) < 95)
        # lid margin elevation by azimuth (ring 27-28) -> upper/lower margin curves
        rim = np.array([i for i in range(n) if 27 in vs[i] and 28 in vs[i] and (co[i, 0] * sgn > 0)])
        r_el = el[rim]
        r_az = az[rim]
        up, lo = rim[r_el > -8], rim[r_el <= -8]
        order_u, order_l = np.argsort(az[up]), np.argsort(az[lo])
        uaz, uel = az[up][order_u], el[up][order_u]
        laz, lel = az[lo][order_l], el[lo][order_l]

        def up_margin(a):
            return np.interp(a, uaz, uel)

        def lo_margin(a):
            return np.interp(a, laz, lel)
        meet = lambda a: lo_margin(a) + 0.72 * (up_margin(a) - lo_margin(a)) * 0.35   # closed line, low
        # upper lid region: above the eye centre line between margins; weights fall off away from the margin
        mid_el = (up_margin(az) + lo_margin(az)) / 2
        is_up = near & (el > mid_el)
        is_lo = near & (el <= mid_el)
        # distance from the margin measured along the face: elevation above the margin + radial distance
        du = np.clip(el - up_margin(az), 0, None)
        dl = np.clip(lo_margin(az) - el, 0, None)
        radial = np.clip(dist - 0.0435 * s, 0, None)
        wu = np.where(owner == 37, 1.0, np.clip(1 - du / 34.0, 0, 1) ** 1.6 * np.clip(1 - radial / (0.022 * s), 0, 1))
        wl = np.where(owner == 37, 1.0, np.clip(1 - dl / 30.0, 0, 1) ** 1.8 * np.clip(1 - radial / (0.016 * s), 0, 1))
        wu = wu * is_up
        wl = wl * is_lo
        # corners: keep the canthi fixed
        corner = np.clip((np.abs(az) - 42) / 30, 0, 1)
        wu *= 1 - corner
        wl *= 1 - corner
        tgt = meet(az)
        ang_u = np.radians(np.clip(up_margin(az) - tgt, 0, None))     # how far the upper lid travels down
        ang_l = np.radians(np.clip(tgt - lo_margin(az), 0, None))     # lower lid travels up
        for k in (0.25, 0.5, 0.75, 1.0):
            p = co.copy()
            mu = wu > 1e-4
            p[mu] = rot_x(co[mu], c, -ang_u[mu] * wu[mu] * k)   # down
            ml = wl > 1e-4
            p[ml] = rot_x(co[ml], c, ang_l[ml] * wl[ml] * k)    # up
            keys[f'blink{int(k * 100)}.{side}'] = _add_key(ob, f'blink{int(k * 100)}.{side}', p)
        # brow raise: the band above the eye goes up, more at the outer half; forehead follows a little
        bw = gauss(np.hypot(sgn * d[:, 0] - 0.012 * s, d[:, 2] - 0.052 * s), 0.030 * s) * (d[:, 2] > 0.012 * s) \
            * (co[:, 1] < c[1] + 0.03) * inset * (1 - K.smoothstep(0.0, 0.006, -d[:, 2] + 0.012 * s))
        p = co.copy()
        p[:, 2] += 0.0052 * s * bw
        p[:, 1] -= 0.0008 * s * bw
        keys[f'brow_up.{side}'] = _add_key(ob, f'brow_up.{side}', p)
        # knit (worry/confusion): inner brow down + toward the nose
        kw = gauss(np.hypot(sgn * d[:, 0] + 0.018 * s, d[:, 2] - 0.045 * s), 0.018 * s) * (d[:, 2] > 0.01 * s) * inset
        p = co.copy()
        p[:, 2] -= 0.0030 * s * kw
        p[:, 0] -= sgn * 0.0022 * s * kw
        p[:, 1] -= 0.0012 * s * kw
        keys[f'brow_knit.{side}'] = _add_key(ob, f'brow_knit.{side}', p)
    # jaw open: rotate the lower face about the jaw hinge; weights from the lower lip down, fading at the neck
    jh = np.array(jaw_hinge)
    lower = np.isin(owner, [46, 48]) | ((owner == 49) & (co[:, 2] < lip_z - 0.002 * s))
    below = (co[:, 2] < lip_z + 0.001 * s) & np.isin(owner, [44, 46, 48, 49, 6])
    wj = np.where(lower, 1.0, 0.0)
    # fade toward the neck and the ears
    wj *= 1 - K.smoothstep(jh[2] - 0.045 * s, jh[2] - 0.085 * s, co[:, 2]) * (co[:, 1] > -0.06 * s)
    wj = np.maximum(wj, below * np.clip(1 - (co[:, 2] - (lip_z - 0.07 * s)) * 0, 0, 1) * gauss(np.hypot(co[:, 0], co[:, 2] - (lip_z - 0.035 * s)), 0.038 * s) * (co[:, 1] < -0.05 * s))
    wj *= np.isin(owner, [6, 44, 46, 48, 49]) | lower
    wj = np.clip(wj, 0, 1)
    # mouth corners blend so they stretch instead of tearing
    corner = gauss(np.abs(np.abs(co[:, 0]) - 0.045 * s), 0.008 * s) * gauss(co[:, 2] - lip_z, 0.008 * s)
    wj = wj * (1 - 0.45 * corner)
    p = rot_x(co, jh, -np.radians(15) * wj)
    # upper lip lifts a hair
    ul = (np.isin(owner, [47]) | ((owner == 44) & (co[:, 2] < lip_z + 0.012 * s) & (co[:, 2] > lip_z) & (np.abs(co[:, 0]) < 0.05 * s)))
    p[ul, 2] += 0.0012 * s
    keys['jaw_open'] = _add_key(ob, 'jaw_open', p)
    # smile: corners up/out/back, cheeks up
    p = co.copy()
    for sgn in (1, -1):
        cc = np.array([sgn * 0.046 * s, -0.112 * s, lip_z])
        d = np.linalg.norm(co - cc, axis=1)
        w = gauss(d, 0.016 * s) * np.isin(owner, [44, 46, 47, 48])
        p[:, 2] += 0.0042 * s * w
        p[:, 0] += sgn * 0.0018 * s * w
        p[:, 1] += 0.0016 * s * w
        ck = np.array([sgn * 0.052 * s, -0.11 * s, lip_z + 0.022 * s])
        w2 = gauss(np.linalg.norm(co - ck, axis=1), 0.02 * s) * np.isin(owner, [44, 46])
        p[:, 2] += 0.0022 * s * w2
        p[:, 1] -= 0.0014 * s * w2
    keys['smile'] = _add_key(ob, 'smile', p)
    # round (oo/o): corners in, lips forward
    p = co.copy()
    lw = gauss(np.hypot(co[:, 0] / 1.3, co[:, 2] - lip_z), 0.022 * s) * np.isin(owner, [44, 46, 47, 48]) * (co[:, 1] < -0.08 * s)
    p[:, 0] *= 1 - 0.16 * lw
    p[:, 1] -= 0.0035 * s * lw
    keys['round'] = _add_key(ob, 'round', p)
    # dimple (Kabir, right cheek = -X)
    p = co.copy()
    dc = np.array([-0.054 * s, -0.104 * s, lip_z + 0.004 * s])
    dw = gauss(np.linalg.norm(co - dc, axis=1), 0.0045 * s)
    nrm = K.vertex_normals(me)
    p -= (0.0022 * s * dw)[:, None] * nrm
    keys['dimple.R'] = _add_key(ob, 'dimple.R', p)
    for kb in ob.data.shape_keys.key_blocks:
        kb.value = 0.0
    return keys


# ----------------------------------------------------------------------------------------------- materials
def skin_material(kind, ob):
    P = PROFILES[kind]
    m = K.principled(f'{kind}_skin', K.hex2lin(P['skin']), rough=0.52, spec=0.32, sss=0.36,
                     sss_radius=(1.0, 0.42, 0.24), sss_scale=0.0070, coat=0.0)
    nb = K.NB(m.node_tree)
    b = K.bsdf(m)
    b.inputs['Coat Roughness'].default_value = 0.35
    tc = nb.n('ShaderNodeTexCoord')
    # pores / micro detail
    nz = nb.n('ShaderNodeTexNoise', Scale=900.0, Detail=2.0, Roughness=0.6)
    nb.l(tc, 'Object', nz, 'Vector')
    vor = nb.n('ShaderNodeTexVoronoi', Scale=520.0)
    nb.l(tc, 'Object', vor, 'Vector')
    h = nb.math('MULTIPLY', nz.outputs['Fac'], 0.6)
    h = nb.math('ADD', h, nb.math('MULTIPLY', vor.outputs['Distance'], 0.4))
    K.add_bump(m, h, strength=0.10, distance=0.0003)
    # crevices a touch darker (Cycles pointiness) so forms read without looking plastic
    geo = nb.n('ShaderNodeNewGeometry')
    crev = nb.n('ShaderNodeMapRange', **{'From Min': 0.42, 'From Max': 0.52, 'To Min': 0.86, 'To Max': 1.0})
    nb.l(geo, 'Pointiness', crev, 'Value')
    # colour: base, warmer/redder on cheeks, nose, ears (attribute 'flush'), darker under hair ('scalp')
    base = K.hex2lin(P['skin'])
    flush_col = tuple(min(1, c * f) for c, f in zip(base[:3], (1.18, 0.82, 0.80))) + (1,)
    lip_col = K.hex2lin(P['lips'])
    hair_col = K.hex2lin(P['hair'])
    a_fl = nb.n('ShaderNodeAttribute', _attribute_name='flush', _attribute_type='GEOMETRY')
    a_lip = nb.n('ShaderNodeAttribute', _attribute_name='lipmask', _attribute_type='GEOMETRY')
    a_sc = nb.n('ShaderNodeAttribute', _attribute_name='scalp', _attribute_type='GEOMETRY')
    big = nb.n('ShaderNodeTexNoise', Scale=7.0, Detail=3.0)
    nb.l(tc, 'Object', big, 'Vector')
    var = nb.n('ShaderNodeMapRange', **{'From Min': 0.35, 'From Max': 0.65, 'To Min': 0.94, 'To Max': 1.05})
    nb.l(big, 'Fac', var, 'Value')
    c1 = nb.mix(nb.math('MULTIPLY', a_fl.outputs['Fac'], P['blush'] * 3.0, clamp=True), base, flush_col)
    c2 = nb.mix(a_lip.outputs['Fac'], c1, lip_col)
    c3 = nb.mix(a_sc.outputs['Fac'], c2, hair_col)
    mul = nb.n('ShaderNodeMix', _data_type='RGBA', _blend_type='MULTIPLY')
    mul.inputs['Factor'].default_value = 1.0
    nb.L.new(c3, mul.inputs[6])
    comb = nb.n('ShaderNodeCombineColor')
    vv = nb.math('MULTIPLY', var.outputs['Result'], crev.outputs['Result'])
    for ch in ('Red', 'Green', 'Blue'):
        nb.L.new(vv, comb.inputs[ch])
    nb.l(comb, 'Color', mul, 7)
    nb.l(mul, 2, b, 'Base Color')
    # lips glossier, scalp rough
    r1 = nb.math('SUBTRACT', 0.52, nb.math('MULTIPLY', a_lip.outputs['Fac'], 0.16))
    r2 = nb.math('ADD', r1, nb.math('MULTIPLY', a_sc.outputs['Fac'], 0.4))
    nb.L.new(r2, b.inputs['Roughness'])
    ssw = nb.math('MULTIPLY', nb.math('SUBTRACT', 1.0, a_sc.outputs['Fac']), 0.36)
    nb.L.new(ssw, b.inputs['Subsurface Weight'])
    return m


def mouth_material(kind):
    m = K.principled(f'{kind}_mouth', (0.16, 0.035, 0.03, 1), rough=0.35, sss=0.4, sss_radius=(1, 0.3, 0.2), sss_scale=0.004)
    return m


def write_masks(ob, kind, eye_c, lip_z, s, hairline):
    """Per-vertex float attributes the skin shader reads: flush (cheeks/nose/ears), lipmask, scalp."""
    me = ob.data
    co = K.mesh_np(me)
    vs = RG.vert_sets(me)
    n = len(co)
    owner = np.array([max(vs[i]) for i in range(n)])
    flush = np.zeros(n)
    for sgn in (1, -1):
        cc = np.array([sgn * 0.056 * s, -0.110 * s, (eye_c['L'][2] - 0.045 * s)])
        flush += gauss(np.linalg.norm(co - cc, axis=1), 0.02 * s)
    flush += 0.8 * (owner == 45) + 0.6 * (owner == 29)
    lip = np.zeros(n)
    # lip vermilion: around the lip line, in front, tapered at the corners
    lz = lip_z
    up = (co[:, 2] > lz - 0.0005) & (co[:, 2] < lz + 0.0085 * s) & (np.abs(co[:, 0]) < 0.047 * s)
    lo = (co[:, 2] < lz + 0.0005) & (co[:, 2] > lz - 0.012 * s) & (np.abs(co[:, 0]) < 0.042 * s)
    front = co[:, 1] < -0.115 * s
    taper_u = 1 - K.smoothstep(0.030 * s, 0.047 * s, np.abs(co[:, 0]))
    taper_l = 1 - K.smoothstep(0.024 * s, 0.042 * s, np.abs(co[:, 0]))
    # upper lip: cupid's bow height grows toward the centre
    h_u = 0.0045 * s + 0.0035 * s * (1 - K.smoothstep(0.0, 0.03 * s, np.abs(co[:, 0])))
    lip = np.maximum(lip, up * front * taper_u * (1 - K.smoothstep(h_u * 0.75, h_u, co[:, 2] - lz)))
    h_l = 0.0065 * s + 0.004 * s * (1 - K.smoothstep(0.0, 0.03 * s, np.abs(co[:, 0])))
    lip = np.maximum(lip, lo * front * taper_l * (1 - K.smoothstep(h_l * 0.75, h_l, lz - co[:, 2])))
    lip = np.maximum(lip, np.isin(owner, [47, 48]).astype(float))
    scalp = np.clip(hairline(co), 0, 1) * np.isin(owner, [44, 29, 6])
    for name, val in (('flush', np.clip(flush, 0, 1)), ('lipmask', np.clip(lip, 0, 1)), ('scalp', scalp)):
        if name in me.attributes:
            me.attributes.remove(me.attributes[name])
        a = me.attributes.new(name, 'FLOAT', 'POINT')
        a.data.foreach_set('value', val.astype(np.float32))


# ----------------------------------------------------------------------------------------------- eyes
def eye_material(kind):
    P = PROFILES[kind]
    m = bpy.data.materials.new(f'{kind}_eye')
    m.use_nodes = True
    nb = K.NB(m.node_tree)
    b = K.bsdf(m)
    tc = nb.n('ShaderNodeTexCoord')
    sep = nb.n('ShaderNodeSeparateXYZ')
    nb.l(tc, 'Object', sep, 'Vector')
    # angle from the gaze axis (-Y): t = acos(-y/r)
    ln = nb.n('ShaderNodeVectorMath', _operation='LENGTH')
    nb.l(tc, 'Object', ln, 0)
    negy = nb.math('MULTIPLY', sep.outputs['Y'], -1.0)
    cosang = nb.math('DIVIDE', negy, ln.outputs['Value'])
    ang = nb.math('ARCCOSINE', cosang)                       # 0 at the pupil centre
    iris_r = P.get('iris_r', 0.45)                           # radians
    pupil_r = iris_r * 0.40
    iris_m = nb.math('LESS_THAN', ang, iris_r)
    pupil_m = nb.math('LESS_THAN', ang, pupil_r)
    # iris pattern: radial fibres + darker limbal ring + lighter inner collarette
    polar = nb.math('ARCTAN2', sep.outputs['Z'], sep.outputs['X'])
    fib = nb.n('ShaderNodeTexNoise', Scale=1.0, Detail=6.0)
    cvec = nb.n('ShaderNodeCombineXYZ')
    nb.L.new(nb.math('MULTIPLY', polar, 14.0), cvec.inputs['X'])
    nb.L.new(nb.math('MULTIPLY', ang, 6.0), cvec.inputs['Y'])
    nb.l(cvec, 'Vector', fib, 'Vector')
    iris_base = K.hex2lin(P['iris'])
    iris_lt = tuple(min(1, c * 2.1) for c in iris_base[:3]) + (1,)
    radial = nb.math('DIVIDE', ang, iris_r)
    coll = nb.n('ShaderNodeMapRange', **{'From Min': 0.25, 'From Max': 0.75, 'To Min': 1.0, 'To Max': 0.0})
    nb.L.new(radial, coll.inputs['Value'])
    ic = nb.mix(nb.math('MULTIPLY', fib.outputs['Fac'], coll.outputs['Result']), iris_base, iris_lt)
    limb = nb.n('ShaderNodeMapRange', **{'From Min': 0.80, 'From Max': 1.0, 'To Min': 0.0, 'To Max': 0.85})
    nb.L.new(radial, limb.inputs['Value'])
    ic = nb.mix(limb.outputs['Result'], ic, (0.03, 0.018, 0.012, 1))
    sclera = (0.80, 0.76, 0.72, 1)
    sclera_edge = (0.72, 0.58, 0.52, 1)
    sc_v = nb.n('ShaderNodeMapRange', **{'From Min': 0.9, 'From Max': 1.7, 'To Min': 0.0, 'To Max': 1.0})
    nb.L.new(ang, sc_v.inputs['Value'])
    scol = nb.mix(sc_v.outputs['Result'], sclera, sclera_edge)
    col = nb.mix(iris_m, scol, ic)
    col = nb.mix(pupil_m, col, (0.004, 0.003, 0.003, 1))
    nb.L.new(col, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.05
    b.inputs['Coat Weight'].default_value = 1.0
    b.inputs['Coat Roughness'].default_value = 0.02
    b.inputs['Coat IOR'].default_value = 1.38
    b.inputs['Subsurface Weight'].default_value = 0.15
    b.inputs['Subsurface Radius'].default_value = (1, 0.5, 0.4)
    b.inputs['Subsurface Scale'].default_value = 0.002
    # iris sits slightly deeper: darker in the shadow of the cornea dome
    return m


def make_eyes(kind, coll, eye_c, r, arm):
    mats = eye_material(kind)
    out = {}
    for side in 'LR':
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=32, radius=r)
        # poles along Y so the gaze axis is -Y
        bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(90), 3, 'X'))
        # slight cornea bulge at the front
        for v in bm.verts:
            c = (-v.co.y) / r
            if c > 0.86:
                v.co *= 1 + 0.055 * ((c - 0.86) / 0.14) ** 1.5
        me = bpy.data.meshes.new(f'{kind}_eye.{side}')
        bm.to_mesh(me)
        bm.free()
        me.shade_smooth()
        ob = bpy.data.objects.new(f'{kind}_eye.{side}', me)
        coll.objects.link(ob)
        K.set_material(ob, mats)
        ob.location = Vector(eye_c[side])
        out[side] = ob
    parent_to_bone(list(out.values()), arm, 'head')
    return out


# ----------------------------------------------------------------------------------------------- hair
def sample_surface(me_co, tris, n, mask_fn, rng):
    a, b, c = me_co[tris[:, 0]], me_co[tris[:, 1]], me_co[tris[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    cen = (a + b + c) / 3
    w = area * mask_fn(cen)
    w = w / w.sum()
    idx = rng.choice(len(tris), size=n, p=w)
    u, v = rng.random(n), rng.random(n)
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    return a[idx] + (b[idx] - a[idx]) * u[:, None] + (c[idx] - a[idx]) * v[:, None]


def tri_arrays(ob):
    me = ob.data
    me.calc_loop_triangles()
    tris = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get('vertices', tris)
    return tris.reshape(-1, 3)


class Surface:
    """The skin as rendered: subdivision at render level, rest pose, no shape keys. The first N evaluated
    vertices are the cage vertices moved to the limit surface (Blender keeps the original indices first)."""
    _cache = {}

    def __init__(self, ob):
        key = ob.name
        if key in Surface._cache:
            self.__dict__.update(Surface._cache[key])
            return
        sub = ob.modifiers.get('subsurf')
        lv = None
        if sub:
            lv = sub.levels
            sub.levels = sub.render_levels
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        self.co = K.mesh_np(me)
        me.calc_loop_triangles()
        tris = np.empty(len(me.loop_triangles) * 3, np.int32)
        me.loop_triangles.foreach_get('vertices', tris)
        self.tris = tris.reshape(-1, 3)
        ev.to_mesh_clear()
        if sub:
            sub.levels = lv
        self.n_cage = len(ob.data.vertices)
        self.bvh = BVHTree.FromPolygons([tuple(v) for v in self.co], [tuple(t) for t in self.tris])
        Surface._cache[key] = dict(self.__dict__)

    def project(self, p, offset):
        """Closest surface point + normal*offset (vectorised over rows)."""
        out = np.empty_like(p)
        nrm = np.empty_like(p)
        for i, q in enumerate(p):
            loc, n_, idx, d = self.bvh.find_nearest(Vector(q))
            n_ = Vector(n_)
            if (Vector(q) - loc).dot(n_) < 0 and d < 0.003:
                pass
            out[i] = np.array(loc) + np.array(n_) * offset[i]
            nrm[i] = n_
        return out, nrm


def curves_object(name, strands, radius_root, radius_tip, coll, mats, attrs=None):
    """strands: list of (P,3) arrays (any lengths) -> hair Curves object."""
    cv = bpy.data.hair_curves.new(name)
    sizes = [len(s) for s in strands]
    cv.add_curves(sizes)
    pos = np.concatenate(strands).astype(np.float32)
    cv.position_data.foreach_set('vector', pos.ravel())
    if 'radius' not in cv.attributes:
        cv.attributes.new('radius', 'FLOAT', 'POINT')
    rad = np.concatenate([np.interp(np.linspace(0, 1, n_), [0, 0.7, 1], [radius_root, radius_root * 0.8, radius_tip])
                          for n_ in sizes]).astype(np.float32)
    cv.attributes['radius'].data.foreach_set('value', rad)
    for k, vals in (attrs or {}).items():
        a = cv.attributes.new(k, 'FLOAT', 'CURVE')
        a.data.foreach_set('value', np.asarray(vals, np.float32))
    for m in mats:
        cv.materials.append(m)
    ob = bpy.data.objects.new(name, cv)
    coll.objects.link(ob)
    return ob


def hair_material(kind, name='hair'):
    P = PROFILES[kind]
    m = bpy.data.materials.new(f'{kind}_{name}')
    m.use_nodes = True
    nt = m.node_tree
    for n_ in list(nt.nodes):
        if n_.type == 'BSDF_PRINCIPLED':
            nt.nodes.remove(n_)
    nb = K.NB(nt)
    out = nt.nodes['Material Output']
    h = nb.n('ShaderNodeBsdfHairPrincipled', _parametrization='MELANIN', _model='CHIANG')
    h.inputs['Melanin'].default_value = 0.97 if kind == 'kabir' else 0.96
    h.inputs['Melanin Redness'].default_value = 0.22
    h.inputs['Roughness'].default_value = 0.30
    h.inputs['Radial Roughness'].default_value = 0.42
    h.inputs['Coat'].default_value = 0.18
    h.inputs['Random Roughness'].default_value = 0.12
    h.inputs['Random Color'].default_value = 0.10
    if P.get('silver'):
        # per-strand 'silver' attribute (0..1) mixes in a grey-white strand
        hs = nb.n('ShaderNodeBsdfHairPrincipled', _parametrization='MELANIN', _model='CHIANG')
        hs.inputs['Melanin'].default_value = 0.10
        hs.inputs['Melanin Redness'].default_value = 0.05
        hs.inputs['Tint'].default_value = (0.92, 0.93, 0.95, 1)
        hs.inputs['Roughness'].default_value = 0.28
        hs.inputs['Radial Roughness'].default_value = 0.45
        hs.inputs['Coat'].default_value = 0.2
        at = nb.n('ShaderNodeAttribute', _attribute_name='silver', _attribute_type='GEOMETRY')
        mix = nb.n('ShaderNodeMixShader')
        nb.l(at, 'Fac', mix, 'Fac')
        nb.l(h, 0, mix, 1)
        nb.l(hs, 0, mix, 2)
        nb.l(mix, 0, out, 'Surface')
    else:
        nb.l(h, 0, out, 'Surface')
    return m


def head_frame(eye_c, s):
    """Head-local helpers: cranium centre and a function giving (azimuth, elevation) of points."""
    ey = (eye_c['L'] + eye_c['R']) / 2
    C = ey + np.array([0, 0.075 * s, 0.035 * s])
    return C


def hairline_fn(kind, eye_c, s):
    C = head_frame(eye_c, s)
    ey = (eye_c['L'] + eye_c['R']) / 2

    def f(p):
        d = p - C
        az = np.degrees(np.arctan2(d[:, 0], -d[:, 1]))         # 0 front, +-180 back
        el = np.degrees(np.arctan2(d[:, 2], np.hypot(d[:, 0], d[:, 1])))
        a = np.abs(az)
        if kind == 'meera':
            # forehead high, temples, over the ears, nape
            lim = np.interp(a, [0, 20, 38, 55, 75, 100, 125, 150, 180], [24, 22, 14, 6, 2, -8, -22, -34, -38])
        else:
            lim = np.interp(a, [0, 20, 38, 55, 75, 100, 125, 150, 180], [18, 17, 10, 4, 1, -6, -18, -28, -33])
        # ear exclusion
        ear = (a > 72) & (a < 118) & (el < 4) & (el > -30)
        v = np.clip((el - lim) / 3.0, 0, 1)
        v[ear] = 0
        return v
    return f


def groom_meera(body, eye_c, s, arm, coll, rng):
    """Centre-parted, sleek hair drawn back into a low bun; a silver streak at the right temple (-X)."""
    surf = Surface(body)
    C = head_frame(eye_c, s)
    hl = hairline_fn('meera', eye_c, s)
    head_idx = np.where(surf.co[:, 2] > eye_c['L'][2] - 0.11 * s)[0]
    tris = surf.tris[np.all(np.isin(surf.tris, head_idx), axis=1)]
    N = 9000
    roots = sample_surface(surf.co, tris, N, lambda c: hl(c) > 0.5, rng)
    ey = (eye_c['L'] + eye_c['R']) / 2
    # bun: low at the nape, slightly to the back
    back = surf.co[head_idx][np.argmax(surf.co[head_idx][:, 1])]
    B = np.array([0.0, back[1] + 0.018 * s, ey[2] - 0.088 * s])
    strands, silver = [], []
    step = 0.0042 * s
    for i, r in enumerate(roots):
        side = 1.0 if r[0] >= 0 else -1.0
        if abs(r[0]) < 0.0015:
            side = 1.0 if rng.random() < 0.5 else -1.0
        p = r.copy()
        pts = [p.copy()]
        jitter = rng.normal(0, 0.15, 3)
        h_end = (0.0045 + 0.0055 * rng.random()) * s
        L = 0
        for k in range(140):
            to_b = B - p
            dist_b = np.linalg.norm(to_b)
            if dist_b < 0.03 * s:
                break
            d = p - C
            # away from the part (lateral) near the top/front, then toward the bun
            lat = np.array([side, 0.0, -0.15])
            top = np.clip((d[2] / (0.10 * s)), 0, 1)
            front = np.clip(-d[1] / (0.10 * s), 0, 1)
            w_lat = 0.85 * top * (0.4 + 0.6 * front)
            dirv = w_lat * lat + (1 - 0.5 * w_lat) * to_b / dist_b + 0.08 * jitter
            dirv /= np.linalg.norm(dirv)
            q = p + dirv * step
            L += step
            off = (0.0006 * s + h_end * min(1.0, L / (0.12 * s)))
            loc, nrm, idx, dd = surf.bvh.find_nearest(Vector(q))
            q = np.array(loc) + np.array(nrm) * off
            p = q
            pts.append(p.copy())
        if len(pts) < 4:
            continue
        pts = np.array(pts)
        # resample to 18 points
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        t = np.linspace(0, cum[-1], 18)
        pts = np.stack([np.interp(t, cum, pts[:, j]) for j in range(3)], 1)
        # lift the root a hair so it doesn't start inside the skin
        strands.append(pts)
        # silver streak: roots at the right temple, near the front hairline
        rd = r - C
        az = math.degrees(math.atan2(rd[0], -rd[1]))
        silver.append(1.0 if (-46 < az < -24 and rd[2] > 0.035 * s) else 0.0)
    # the bun: coiled strands around an axis pointing back
    ax = np.array([0, 1.0, 0.25])
    ax /= np.linalg.norm(ax)
    u = np.cross(ax, [0, 0, 1.0])
    u /= np.linalg.norm(u)
    v = np.cross(ax, u)
    R0 = 0.036 * s
    for i in range(2600):
        rr = R0 * (0.35 + 0.65 * math.sqrt(rng.random()))
        ph = rng.random() * 2 * math.pi
        dep = (rng.random() - 0.5) * 0.034 * s
        n_ = 22
        a = ph + np.linspace(0, 2.2 * math.pi * (0.6 + 0.4 * rng.random()), n_)
        rad = rr * (1 - 0.18 * np.linspace(0, 1, n_))
        dz = dep * (1 - (rad / R0) ** 2) ** 0.5 if True else 0
        pts = B[None, :] + 0.012 * s * ax[None, :] + (np.cos(a) * rad)[:, None] * u[None, :] * 1.08 + \
            (np.sin(a) * rad)[:, None] * v[None, :] * 0.92 + (dep * np.cos(rad / R0 * 1.4))[:, None] * ax[None, :]
        strands.append(pts)
        silver.append(0.0)
    hm = hair_material('meera')
    ob = curves_object('meera_hair', strands, 0.00021 * s, 0.00008 * s, coll, [hm], {'silver': silver})
    # a solid core in the bun + an underlayer so the scalp never shows through
    core = K.lathe('meera_bun_core', [(0.0, -0.016), (0.024, -0.014), (0.031, 0.0), (0.024, 0.016), (0.0, 0.019)],
                   segments=32, coll=coll, cap_bottom=False)
    core.data.transform(Matrix.Scale(s, 4))
    core.matrix_world = Matrix.Translation(Vector(B + 0.010 * s * ax)) @ ax_to_z(ax).to_4x4().inverted()
    K.set_material(core, K.principled('meera_hair_core', K.hex2lin('#0E0B0A'), rough=0.6))
    parent_to_bone([ob, core], arm, 'head')
    return ob, B


def ax_to_z(ax):
    return Vector(ax).to_track_quat('Z', 'Y').to_matrix()


def groom_kabir(body, eye_c, s, arm, coll, rng):
    """Thick wavy black hair. Strands flow over the scalp away from a crown whorl, gain volume with length,
    wave in clumps; the front falls into a fringe with one curl over the left brow (+X)."""
    surf = Surface(body)
    C = head_frame(eye_c, s)
    hl = hairline_fn('kabir', eye_c, s)
    head_idx = np.where(surf.co[:, 2] > eye_c['L'][2] - 0.11 * s)[0]
    tris = surf.tris[np.all(np.isin(surf.tris, head_idx), axis=1)]
    N = 9500
    roots = sample_surface(surf.co, tris, N, lambda c: hl(c) > 0.5, rng)
    crown = C + np.array([0.012, 0.055, 0.075]) * s
    brow_L = eye_c['L'] + np.array([0.006 * s, -0.040 * s, 0.050 * s])
    nc = 220
    cen = roots[rng.choice(len(roots), nc, replace=False)]
    lab = np.argmin(((roots[:, None, :] - cen[None, :, :]) ** 2).sum(-1), axis=1)
    phase = rng.random(nc) * 2 * np.pi
    amp = (0.0025 + 0.0025 * rng.random(nc)) * s

    def length_of(r):
        d = r - C
        az = abs(math.degrees(math.atan2(d[0], -d[1])))
        el = math.degrees(math.atan2(d[2], math.hypot(d[0], d[1])))
        top = np.clip((el - 12) / 35, 0, 1)
        front = np.clip((70 - az) / 70, 0, 1)
        return (0.020 + 0.040 * top + 0.016 * top * front) * s

    def march(r, L, wave_ph, wave_a, steps=16):
        pts = [r.copy()]
        p = r.copy()
        step = L / (steps - 1)
        travelled = 0.0
        for k in range(1, steps):
            loc, nrm, idx, dd = surf.bvh.find_nearest(Vector(p))
            loc, nrm = np.array(loc), np.array(nrm)
            away = p - crown
            away -= nrm * (away @ nrm)
            nrm_a = np.linalg.norm(away)
            flow = away / nrm_a if nrm_a > 1e-6 else np.array([0, -1.0, 0])
            # bias: front hair forward/down over the forehead, a slight sweep toward the right (-X)
            d = p - C
            if d[2] > 0.02 * s and d[1] < 0.03 * s:
                flow = flow + np.array([-0.18, -0.25, 0.0])
            flow -= nrm * (flow @ nrm)
            flow /= np.linalg.norm(flow) + 1e-9
            side = np.cross(nrm, flow)
            t = k / (steps - 1)
            travelled += step
            q = p + flow * step + side * (wave_a * (math.sin(wave_ph + travelled / (0.022 * s) * 2 * math.pi)
                                                  - math.sin(wave_ph + (travelled - step) / (0.022 * s) * 2 * math.pi)))
            # height above the scalp grows with length (volume); past the hairline the fringe drops by gravity
            loc2, nrm2, _, _ = surf.bvh.find_nearest(Vector(q))
            loc2, nrm2 = np.array(loc2), np.array(nrm2)
            h_tgt = min(0.0175 * s, 0.0012 * s + 0.30 * travelled)
            fall = np.clip(((q - C)[2] < 0.045 * s) * (-(q - C)[1] > 0.06 * s) * 1.0, 0, 1)
            h_tgt = h_tgt * (1 - 0.65 * fall)
            h = (q - loc2) @ nrm2
            q = q + nrm2 * (h_tgt - h) * 0.6
            if fall:
                q = q + np.array([0, -0.0006 * s, -0.0016 * s])
            p = q
            pts.append(p.copy())
        return np.array(pts)

    guides = {}
    for c in range(nc):
        guides[c] = march(cen[c], length_of(cen[c]), phase[c], amp[c])
    strands = []
    curl_n = 0
    for i, r in enumerate(roots):
        c = lab[i]
        L = length_of(r) * (0.85 + 0.3 * rng.random())
        pts = march(r, L, phase[c] + rng.normal(0, 0.3), amp[c])
        g = guides[c]
        n_ = min(len(pts), len(g))
        t = np.linspace(0, 1, n_)[:, None]
        # clumping toward the guide's shape (relative to each root) near the tips
        gr = g[:n_] - g[0] + r
        pts = pts[:n_] * (1 - 0.55 * t ** 1.6) + gr * (0.55 * t ** 1.6)
        d = r - C
        az = math.degrees(math.atan2(d[0], -d[1]))
        el = math.degrees(math.atan2(d[2], math.hypot(d[0], d[1])))
        if 6 < az < 30 and 14 < el < 30 and curl_n < 520:
            curl_n += 1
            # one lock curls forward and down into a C over the left brow
            tt = np.linspace(0, 1, 18)
            tip = brow_L + rng.normal(0, 0.0016 * s, 3)
            mid = (r + tip) / 2 + np.array([0.003 * s, -0.024 * s, 0.016 * s])
            path = ((1 - tt) ** 2)[:, None] * r + (2 * (1 - tt) * tt)[:, None] * mid + (tt ** 2)[:, None] * tip
            ang = tt ** 1.3 * 1.75 * math.pi
            rad = 0.0062 * s * tt
            path = path + (np.sin(ang) * rad)[:, None] * np.array([0, -1.0, 0]) + ((1 - np.cos(ang)) * rad)[:, None] * np.array([0, 0, 1.0])
            pts = path
        strands.append(pts)
    hm = hair_material('kabir')
    ob = curves_object('kabir_hair', strands, 0.00030 * s, 0.00012 * s, coll, [hm])
    parent_to_bone([ob], arm, 'head')
    return ob


def parent_to_bone(objs, arm, bone):
    bpy.context.view_layer.update()
    for ob in objs:
        mw = ob.matrix_world.copy()
        ob.parent = arm
        ob.parent_type = 'BONE'
        ob.parent_bone = bone
        ob.matrix_world = mw


BROW_ARCH = {'meera': 0.66, 'kabir': 0.60}   # brow elevation from the eye centre (rad)


def brows_and_lashes(kind, body, eye_c, s, arm, coll, rng):
    """Brow hairs (curves, one object per side on a pivot) and upper lashes on lid pivots that follow blinks."""
    P = PROFILES[kind]
    surf = Surface(body)
    bm_ = hair_material(kind, 'brow')
    lm = hair_material(kind, 'lash')
    out = {}
    for side, sgn in (('L', 1), ('R', -1)):
        c = np.array(eye_c[side])
        # brow line: ray-cast from far in front toward the brow ridge along an arc
        roots, dirs = [], []
        nb_ = 520 if kind == 'kabir' else 380
        for j in range(nb_):
            u = rng.random()                                    # 0 inner -> 1 outer
            az = math.radians(-24 + 78 * u)
            arch = BROW_ARCH[kind] + 0.10 * math.sin(math.pi * min(1, u * 1.25)) - 0.16 * u ** 2
            band = (rng.random() - 0.5) * P['brow_band'] * (1.15 - 0.6 * u)
            elv = arch + band / (0.05 * s)
            dvec = np.array([sgn * math.sin(az) * math.cos(elv), -math.cos(az) * math.cos(elv), math.sin(elv)])
            origin = c + dvec * 0.2 * s
            hit, nrm, idx, dist = surf.bvh.ray_cast(Vector(origin), Vector(-dvec))
            if hit is None:
                continue
            hit, nrm = np.array(hit), np.array(nrm)
            tang = np.array([sgn * math.cos(az), math.sin(az) * 0.4, 0.18 + 0.25 * (u < 0.25)])
            tang -= nrm * (tang @ nrm)
            tang /= np.linalg.norm(tang) + 1e-9
            roots.append(hit)
            dirs.append((tang, nrm, u))
        strands = []
        for r, (tang, nrm, u) in zip(roots, dirs):
            Lb = (0.0075 if kind == 'kabir' else 0.0062) * s * (0.8 + 0.4 * rng.random())
            n_ = 6
            t = np.linspace(0, 1, n_)[:, None]
            up = np.array([0, 0, 1.0]) * (0.25 if u < 0.2 else 0.0)
            pts = r[None, :] + nrm[None, :] * (0.0003 * s + 0.0009 * s * t * (1 - t) * 4) + (tang + up)[None, :] * Lb * t
            strands.append(pts)
        bo = curves_object(f'{kind}_brow.{side}', strands, 0.00017 * s, 0.00006 * s, coll, [bm_])
        piv = bpy.data.objects.new(f'{kind}_browpivot.{side}', None)
        coll.objects.link(piv)
        piv.location = Vector(c + np.array([sgn * 0.01 * s, -0.04 * s, 0.03 * s]))
        bpy.context.view_layer.update()
        mw = bo.matrix_world.copy()
        bo.parent = piv
        bo.matrix_parent_inverse = piv.matrix_world.inverted()
        parent_to_bone([piv], arm, 'head')
        piv['loc0'] = list(piv.location)
        piv['rot0'] = list(piv.rotation_euler)
        out[f'browpivot.{side}'] = piv
        # upper lashes along the upper lid margin (ring 27-28, upper part)
        me = body.data
        vs = RG.vert_sets(me)
        co = K.mesh_np(me)
        rim = [i for i in range(len(co)) if 27 in vs[i] and 28 in vs[i] and co[i, 0] * sgn > 0]
        rim = np.array(rim)
        co = surf.co[:surf.n_cage]          # limit-surface positions of the cage vertices
        d = co[rim] - c
        el = np.degrees(np.arctan2(d[:, 2], -d[:, 1]))
        az = np.degrees(np.arctan2(sgn * d[:, 0], -d[:, 1]))
        up = rim[el > -5]
        o = np.argsort(az[el > -5])
        up = up[o]
        uaz = az[el > -5][o]
        lash = []
        for j in range(150 if kind == 'meera' else 110):
            a = rng.uniform(uaz.min() + 4, uaz.max() - 2)
            k = np.searchsorted(uaz, a)
            k = min(max(k, 1), len(up) - 1)
            f = (a - uaz[k - 1]) / max(1e-6, uaz[k] - uaz[k - 1])
            p0 = co[up[k - 1]] * (1 - f) + co[up[k]] * f
            outv = p0 - c
            outv /= np.linalg.norm(outv)
            L = P['lash_len'] * s * (0.55 + 0.45 * math.sin(math.pi * (a - uaz.min()) / (uaz.max() - uaz.min()))) * (0.8 + 0.3 * rng.random())
            t = np.linspace(0, 1, 5)[:, None]
            curl = np.array([0, 0, 1.0])
            pts = p0[None, :] + outv[None, :] * L * t * 0.75 + curl[None, :] * L * (t ** 2) * 0.65 + np.array([sgn * 0.0006 * s * (a / 60), 0, 0])[None, :] * t
            lash.append(pts)
        lo = curves_object(f'{kind}_lash.{side}', lash, 0.00013 * s, 0.00004 * s, coll, [lm])
        lp = bpy.data.objects.new(f'{kind}_lidpivot.{side}', None)
        coll.objects.link(lp)
        lp.location = Vector(c)
        bpy.context.view_layer.update()
        lo.parent = lp
        lo.matrix_parent_inverse = lp.matrix_world.inverted()
        parent_to_bone([lp], arm, 'head')
        lp['rx0'] = lp.rotation_euler.x
        out[f'lidpivot.{side}'] = lp
    return out


# ----------------------------------------------------------------------------------------------- mouth parts
def mouth_parts(kind, eye_c, lip_z, s, arm, coll):
    """Teeth rows and a tongue inside the mouth bag (seen only when the jaw opens)."""
    teeth_m = K.principled(f'{kind}_teeth', (0.80, 0.77, 0.70, 1), rough=0.25, sss=0.2, sss_radius=(1, 0.8, 0.6), sss_scale=0.002)
    gum_m = K.principled(f'{kind}_tongue', (0.35, 0.08, 0.07, 1), rough=0.4, sss=0.4, sss_radius=(1, 0.3, 0.2), sss_scale=0.003)
    parts = []
    for name, z0, h, y_front, jaw in (('upper', lip_z - 0.0028 * s, 0.0105 * s, -0.1335 * s, False),
                                      ('lower', lip_z - 0.0118 * s, 0.0085 * s, -0.1285 * s, True)):
        verts, faces = [], []
        seg = 24
        for i in range(seg + 1):
            a = math.radians(-70 + 140 * i / seg)
            rx, ry = 0.030 * s, 0.032 * s
            x = rx * math.sin(a)
            y = y_front + ry * (1 - math.cos(a))
            for zz in (z0, z0 + h):
                verts.append((x, y, zz))
        for i in range(seg):
            a, b = 2 * i, 2 * (i + 1)
            faces.append((a, b, b + 1, a + 1))
        ob = K.new_mesh_obj(f'{kind}_teeth_{name}', verts, faces, coll)
        sol = ob.modifiers.new('sol', 'SOLIDIFY')
        sol.thickness = 0.006 * s
        sol.offset = 1.0
        K.add_subsurf(ob, 1, 2)
        K.set_material(ob, teeth_m)
        parts.append((ob, jaw))
    tongue = K.lathe(f'{kind}_tongue', [(0.0, 0.0), (0.02 * s, 0.002 * s), (0.026 * s, 0.006 * s), (0.02 * s, 0.009 * s), (0.0, 0.010 * s)],
                     segments=24, coll=coll, cap_bottom=False)
    tongue.scale = (1.0, 1.4, 1.0)
    tongue.location = (0, -0.085 * s, lip_z - 0.016 * s)
    K.set_material(tongue, gum_m)
    parts.append((tongue, True))
    return parts


# ----------------------------------------------------------------------------------------------- build
def build(kind, coll, seed=7):
    """Build one character. Returns a dict with the armature, body, eyes, pivots, keys, joints."""
    P = PROFILES[kind]
    rng = np.random.default_rng(seed + (0 if kind == 'meera' else 100))
    body = load_body(kind, coll)
    f = apply_reshape(body, kind)
    s = P['scale']
    me = body.data
    co = K.mesh_np(me)
    eyes0 = np.array(P['eye'])
    ec = {'L': f(eyes0[None, :])[0], 'R': f((eyes0 * np.array([-1, 1, 1]))[None, :])[0]}
    J = RG.joints(me, co)
    # lip line height and jaw hinge from the geometry
    vs = RG.vert_sets(me)
    lipv = [i for i in range(len(co)) if 44 in vs[i] and 47 in vs[i]]
    lip_z = float(np.median(co[lipv, 2])) - 0.0004
    ear = co[[i for i in range(len(co)) if 29 in vs[i] and 44 in vs[i] and co[i, 0] > 0]]
    jaw_hinge = (0.0, float(ear[:, 1].mean()) - 0.012 * s, float(ear[:, 2].mean()) - 0.018 * s)
    keys = face_keys(body, kind, ec, jaw_hinge, lip_z, s)
    hl = hairline_fn(kind, ec, s)
    write_masks(body, kind, ec, lip_z, s, hl)
    # rig
    arm = RG.build_armature(f'{kind}_rig', J, coll, {'L': Vector((1, 0, 0)), 'R': Vector((-1, 0, 0))})
    W = RG.hybrid_weights(body, co, J, arm)
    RG.apply_weights(body, W, arm)
    body.data.shade_smooth()
    sub = K.add_subsurf(body, 1, 2)
    # materials: skin everywhere, mouth interior on the bag
    skin = skin_material(kind, body)
    mouth = mouth_material(kind)
    me.materials.clear()
    me.materials.append(skin)
    me.materials.append(mouth)
    fs = RG.face_sets(me)
    mi = np.where(fs == 49, 1, 0).astype(np.int32)
    me.polygons.foreach_set('material_index', mi)
    eyes = make_eyes(kind, coll, ec, P['eye_r'] * s, arm)
    target = bpy.data.objects.new(f'{kind}_gaze', None)
    coll.objects.link(target)
    target.location = Vector(((ec['L'] + ec['R']) / 2) + np.array([0, -1.0, 0]))
    for e in eyes.values():
        con = e.constraints.new('DAMPED_TRACK')
        con.target = target
        con.track_axis = 'TRACK_NEGATIVE_Y'
    if kind == 'meera':
        hair, bun = groom_meera(body, ec, s, arm, coll, rng)
    else:
        hair = groom_kabir(body, ec, s, arm, coll, rng)
    piv = brows_and_lashes(kind, body, ec, s, arm, coll, rng)
    mparts = mouth_parts(kind, ec, lip_z, s, arm, coll)
    jaw_piv = bpy.data.objects.new(f'{kind}_jawpivot', None)
    coll.objects.link(jaw_piv)
    jaw_piv.location = Vector(jaw_hinge)
    bpy.context.view_layer.update()
    for ob, on_jaw in mparts:
        if on_jaw:
            ob.parent = jaw_piv
            ob.matrix_parent_inverse = jaw_piv.matrix_world.inverted()
    parent_to_bone([jaw_piv] + [ob for ob, on_jaw in mparts if not on_jaw], arm, 'head')
    jaw_piv['rx0'] = jaw_piv.rotation_euler.x
    return dict(kind=kind, arm=arm, body=body, eyes=eyes, gaze=target, keys=keys, J=J, eye_c=ec, s=s,
                lip_z=lip_z, jaw=jaw_piv, hair=hair, pivots=piv, profile=P)
