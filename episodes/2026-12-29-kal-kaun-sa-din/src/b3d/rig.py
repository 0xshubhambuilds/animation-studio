"""Armature + skin weights for the Blender Studio stylized base meshes (shared topology, CC0).

Joints come from the mesh's own sculpt face sets: the boundary ring between two face sets (e.g. upper arm 263 /
forearm 262) is a joint, so the same code rigs the female and male bodies. Weights are rigid per face set and
blended along the bone axis across each joint ring (smoothstep over a band), so deformation is predictable.
"""
import math
import collections

import bmesh
import bpy
import numpy as np
from mathutils import Vector, Matrix

HEAD_SETS = {27, 28, 29, 37, 44, 45, 46, 47, 48, 49}
FINGERS = {  # name: (segment face sets proximal->distal, joint rings) per side, from the shared topology
    'thumb': [359, 285, 284],
    'index': [278, 283, 282],
    'middle': [277, 279, 272],
    'ring': [280, 274, 275],
    'pinky': [281, 286, 276],
}


def face_sets(me):
    return np.array([a.value for a in me.attributes['.sculpt_face_set'].data])


def vert_sets(me):
    fs = face_sets(me)
    vs = collections.defaultdict(set)
    for p in me.polygons:
        for vi in p.vertices:
            vs[vi].add(int(fs[p.index]))
    return vs


def rings(me, co):
    """{(a,b): {'L': centre, 'R': centre, 'C': centre}} of the boundary between face sets a and b."""
    fs = face_sets(me)
    bm = bmesh.new()
    bm.from_mesh(me)
    pairs = collections.defaultdict(set)
    for e in bm.edges:
        if len(e.link_faces) == 2:
            a, b = int(fs[e.link_faces[0].index]), int(fs[e.link_faces[1].index])
            if a != b:
                pairs[(min(a, b), max(a, b))].update(v.index for v in e.verts)
    bm.free()
    out = {}
    for k, vs in pairs.items():
        vs = np.array(sorted(vs))
        d = {}
        for side, sel in (('L', co[vs, 0] > 0.004), ('R', co[vs, 0] < -0.004), ('A', np.ones(len(vs), bool))):
            if sel.sum() >= 3:
                d[side] = co[vs[sel]].mean(0)
                d[side + 'n'] = int(sel.sum())
        out[k] = d
    return out


def ring(R, a, b, side):
    return Vector(R[(min(a, b), max(a, b))][side])


def joints(me, co):
    """Joint positions (rest) for one body. Sides: L = +x (character's left)."""
    R = rings(me, co)
    vs = vert_sets(me)
    J = {}
    zt = co[:, 2].max()
    # spine/neck/head on the mid line
    hip_l, hip_r = ring(R, 256, 258, 'L'), ring(R, 256, 258, 'R')
    J['pelvis'] = Vector((0, (hip_l.y + hip_r.y) / 2 + 0.01, hip_l.z + 0.04))
    chest_lo = ring(R, 258, 259, 'A')
    J['spine'] = Vector((0, chest_lo.y + 0.02, (J['pelvis'].z + chest_lo.z) / 2 + 0.02))
    J['chest'] = Vector((0, chest_lo.y + 0.03, chest_lo.z + 0.03))
    neck_lo = ring(R, 6, 259, 'A')
    J['neck'] = Vector((0, neck_lo.y + 0.02, neck_lo.z))
    head_lo = ring(R, 6, 44, 'A')
    J['head'] = Vector((0, head_lo.y - 0.01, head_lo.z - 0.015))
    J['head_top'] = Vector((0, J['head'].y, zt))
    for s, sg in (('L', 1), ('R', -1)):
        sh = ring(R, 260, 263, s)            # armpit-level ring between shoulder cap and upper arm
        J[f'shoulder.{s}'] = Vector((sg * 0.035, J['neck'].y + 0.005, neck_lo.z - 0.02))
        J[f'upper_arm.{s}'] = Vector((sh.x - sg * 0.012, sh.y, sh.z + 0.012))
        J[f'forearm.{s}'] = ring(R, 262, 263, s)
        J[f'hand.{s}'] = ring(R, 262, 273, s)
        J[f'thigh.{s}'] = Vector((hip_l.x * 0.92 * sg if s == 'L' else hip_r.x * 0.92, J['pelvis'].y, J['pelvis'].z - 0.07))
        J[f'shin.{s}'] = ring(R, 256, 257, s)
        J[f'foot.{s}'] = ring(R, 257, 288, s)
        J[f'toe.{s}'] = ring(R, 316, 317, s)
        # fingers: base ring with the palm, then segment rings, tip = farthest vertex of the last segment
        for f, segs in FINGERS.items():
            base = ring(R, 273, segs[0], s)
            j1 = ring(R, segs[0], segs[1], s)
            j2 = ring(R, segs[1], segs[2], s)
            tipset = [vi for vi, ss_ in vs.items() if segs[2] in ss_ and len(ss_) == 1 and (co[vi, 0] > 0) == (s == 'L')]
            tc = co[tipset]
            dirv = (j2 - j1).normalized()
            tip = Vector(tc[np.argmax(tc @ np.array(dirv))])
            J[f'{f}_1.{s}'], J[f'{f}_2.{s}'], J[f'{f}_3.{s}'], J[f'{f}_tip.{s}'] = base, j1, j2, tip
        # palm normal (back of the hand direction): from the palm centroid, the side away from the thumb pad
        palm = co[[vi for vi, ss_ in vs.items() if 273 in ss_ and (co[vi, 0] > 0) == (s == 'L')]]
        J[f'palm_c.{s}'] = Vector(palm.mean(0))
    return J


BONES = [  # name, head joint, tail joint, parent
    ('root', None, None, None),
    ('pelvis', 'pelvis', 'spine', 'root'),
    ('spine', 'spine', 'chest', 'pelvis'),
    ('chest', 'chest', 'neck', 'spine'),
    ('neck', 'neck', 'head', 'chest'),
    ('head', 'head', 'head_top', 'neck'),
]
for _s in 'LR':
    BONES += [
        (f'shoulder.{_s}', f'shoulder.{_s}', f'upper_arm.{_s}', 'chest'),
        (f'upper_arm.{_s}', f'upper_arm.{_s}', f'forearm.{_s}', f'shoulder.{_s}'),
        (f'forearm.{_s}', f'forearm.{_s}', f'hand.{_s}', f'upper_arm.{_s}'),
        (f'hand.{_s}', f'hand.{_s}', f'middle_1.{_s}', f'forearm.{_s}'),
        (f'thigh.{_s}', f'thigh.{_s}', f'shin.{_s}', 'pelvis'),
        (f'shin.{_s}', f'shin.{_s}', f'foot.{_s}', f'thigh.{_s}'),
        (f'foot.{_s}', f'foot.{_s}', f'toe.{_s}', f'shin.{_s}'),
    ]
    for _f in FINGERS:
        BONES += [
            (f'{_f}_1.{_s}', f'{_f}_1.{_s}', f'{_f}_2.{_s}', f'hand.{_s}'),
            (f'{_f}_2.{_s}', f'{_f}_2.{_s}', f'{_f}_3.{_s}', f'{_f}_1.{_s}'),
            (f'{_f}_3.{_s}', f'{_f}_3.{_s}', f'{_f}_tip.{_s}', f'{_f}_2.{_s}'),
        ]


def build_armature(name, J, coll, palm_up_hint):
    arm = bpy.data.armatures.new(name)
    ob = bpy.data.objects.new(name, arm)
    coll.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.edit_bones
    for bn, h, t, par in BONES:
        b = eb.new(bn)
        if bn == 'root':
            b.head, b.tail = Vector((0, 0, 0)), Vector((0, 0.25, 0))
        else:
            b.head, b.tail = J[h], J[t]
            if (b.tail - b.head).length < 1e-3:
                b.tail = b.head + Vector((0, 0, 0.02))
        if par:
            b.parent = eb[par]
            b.use_connect = False
    # rolls: spine/head Z forward(-Y); arms: Z toward the back of the hand; fingers: Z = back of hand
    for b in eb:
        if b.name in ('pelvis', 'spine', 'chest', 'neck', 'head'):
            b.align_roll(Vector((0, -1, 0)))
        elif b.name.split('.')[0] in ('thigh', 'shin', 'foot'):
            b.align_roll(Vector((0, -1, 0)))
        elif '.' in b.name and b.name != 'root':
            s = b.name.split('.')[1]
            b.align_roll(palm_up_hint[s])
    bpy.ops.object.mode_set(mode='OBJECT')
    ob.data.display_type = 'STICK'
    return ob


def skin_weights(me, co, J, ob_arm):
    """Return {bone: weights[n]}; rigid per face set, blended across joint rings along the bone axis."""
    vs = vert_sets(me)
    n = len(co)
    W = collections.defaultdict(lambda: np.zeros(n))
    side = np.where(co[:, 0] >= 0, 'L', 'R')

    def seg_of(vi):
        ss_ = vs[vi]
        return max(ss_)  # deterministic pick on seams; joint blending below fixes seams

    owner = np.array([seg_of(i) for i in range(n)])
    limb = {263: 'upper_arm', 262: 'forearm', 273: 'hand', 256: 'thigh', 257: 'shin', 288: 'foot', 316: 'foot',
            260: 'upper_arm'}
    for t in (317, 318, 319, 320, 321, 322):
        limb[t] = 'toe_fix'
    for f, segs in FINGERS.items():
        for k, sg in enumerate(segs):
            limb[sg] = f'{f}_{k + 1}'
    zc = co[:, 2]

    def blend_axis(p, a, b, band):
        """0 at/before joint a - band, 1 after a + band along direction a->b."""
        d = (b - a)
        d = d / (np.linalg.norm(d) + 1e-9)
        x = (p - a) @ d
        t = np.clip((x + band) / (2 * band), 0, 1)
        return t * t * (3 - 2 * t)

    for i in range(n):
        o = owner[i]
        s = side[i]
        if o in HEAD_SETS:
            W['head'][i] = 1
        elif o == 6:  # neck: blend chest -> neck -> head by height
            t = (zc[i] - J['neck'].z) / max(1e-3, (J['head'].z - J['neck'].z))
            wh = np.clip((t - 0.55) / 0.45, 0, 1)
            wc = np.clip((0.15 - t) / 0.3, 0, 1)
            W['head'][i] += wh
            W['chest'][i] += wc
            W['neck'][i] += max(0.0, 1 - wh - wc)
        elif o in (258, 259):
            z = zc[i]
            # pelvis -> spine -> chest by height (smoothstep bands)
            a = np.clip((z - (J['spine'].z - 0.06)) / 0.12, 0, 1)
            b_ = np.clip((z - (J['chest'].z - 0.05)) / 0.12, 0, 1)
            a, b_ = a * a * (3 - 2 * a), b_ * b_ * (3 - 2 * b_)
            W['pelvis'][i] += 1 - a
            W['spine'][i] += a * (1 - b_)
            W['chest'][i] += a * b_
        elif o in limb:
            name = limb[o]
            if name == 'toe_fix':
                W[f'foot.{s}'][i] = 1
            else:
                W[f'{name}.{s}'][i] = 1
        else:
            W['chest'][i] = 1
    # pelvis region of the thighs (hips / bottom)
    for s, sg in (('L', 1), ('R', -1)):
        m = (np.isin(owner, [256])) & (side == s)
        t = blend_axis(co[m], np.array(J[f'thigh.{s}']) + np.array([0, 0, 0.0]), np.array(J[f'shin.{s}']), 0.07)
        W[f'thigh.{s}'][m] = t
        W['pelvis'][m] += 1 - t

    def joint_blend(parent, child, jpos, jnext, band, sets_parent, sets_child, s):
        m = (np.isin(owner, sets_parent + sets_child)) & (side == s)
        if not m.any():
            return
        t = blend_axis(co[m], np.array(jpos), np.array(jnext), band)
        tot = W[parent][m] + W[child][m]
        W[parent][m] = tot * (1 - t)
        W[child][m] = tot * t

    for s in 'LR':
        joint_blend(f'upper_arm.{s}', f'forearm.{s}', J[f'forearm.{s}'], J[f'hand.{s}'], 0.035, [263], [262], s)
        joint_blend(f'forearm.{s}', f'hand.{s}', J[f'hand.{s}'], J[f'middle_1.{s}'], 0.02, [262], [273], s)
        joint_blend(f'thigh.{s}', f'shin.{s}', J[f'shin.{s}'], J[f'foot.{s}'], 0.05, [256], [257], s)
        joint_blend(f'shin.{s}', f'foot.{s}', J[f'foot.{s}'], J[f'toe.{s}'], 0.03, [257], [288], s)
        for f, segs in FINGERS.items():
            joint_blend(f'hand.{s}', f'{f}_1.{s}', J[f'{f}_1.{s}'], J[f'{f}_2.{s}'], 0.008 if f != 'thumb' else 0.012,
                        [273], [segs[0]], s)
            joint_blend(f'{f}_1.{s}', f'{f}_2.{s}', J[f'{f}_2.{s}'], J[f'{f}_3.{s}'], 0.005, [segs[0]], [segs[1]], s)
            joint_blend(f'{f}_2.{s}', f'{f}_3.{s}', J[f'{f}_3.{s}'], J[f'{f}_tip.{s}'], 0.004, [segs[1]], [segs[2]], s)
        # shoulder: chest/shoulder/upper_arm across the shoulder cap and the top of the chest
        m = (np.isin(owner, [259, 260, 263])) & (side == s)
        p = co[m]
        t_arm = blend_axis(p, np.array(J[f'upper_arm.{s}']) - np.array([0.03 if s == 'L' else -0.03, 0, 0]),
                           np.array(J[f'forearm.{s}']), 0.045)
        t_sh = blend_axis(p, np.array(J[f'shoulder.{s}']) + np.array([0.04 if s == 'L' else -0.04, 0, 0]),
                          np.array(J[f'upper_arm.{s}']), 0.04)
        # keep the chest region mostly on chest, lower chest untouched
        lowfade = np.clip((p[:, 2] - (J[f'upper_arm.{s}'].z - 0.10)) / 0.08, 0, 1)
        tot = W['chest'][m] + W[f'upper_arm.{s}'][m] + W[f'shoulder.{s}'][m]
        w_arm = t_arm
        w_sh = (1 - t_arm) * t_sh * lowfade
        w_ch = 1 - w_arm - w_sh
        W[f'upper_arm.{s}'][m] = tot * w_arm
        W[f'shoulder.{s}'][m] = tot * w_sh
        W['chest'][m] = tot * w_ch
    # light Laplacian smoothing on the big joints only (fingers stay crisp)
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    nbr = [[e.other_vert(v).index for e in v.link_edges] for v in bm.verts]
    bm.free()
    big = [k for k in W if not any(k.startswith(f) for f in FINGERS) and not k.startswith('hand')]
    fingerish = np.zeros(n, bool)
    for k in W:
        if any(k.startswith(f) for f in FINGERS) or k.startswith('hand'):
            fingerish |= W[k] > 0
    for _ in range(4):
        for k in big:
            w = W[k]
            avg = np.array([w[nb].mean() if nb else w[i] for i, nb in enumerate(nbr)])
            W[k] = np.where(fingerish, w, 0.5 * w + 0.5 * avg)
    # normalise
    tot = sum(W.values())
    tot[tot == 0] = 1
    for k in W:
        W[k] = W[k] / tot
    return dict(W)


def apply_weights(ob_mesh, W, ob_arm):
    for k, w in W.items():
        g = ob_mesh.vertex_groups.get(k) or ob_mesh.vertex_groups.new(name=k)
        idx = np.nonzero(w > 1e-4)[0]
        for i in idx:
            g.add([int(i)], float(w[i]), 'REPLACE')
    mod = ob_mesh.modifiers.get('armature') or ob_mesh.modifiers.new('armature', 'ARMATURE')
    mod.object = ob_arm
    mod.use_deform_preserve_volume = True
    ob_mesh.parent = ob_arm
    return mod


HAND_SETS = {273, 272} | {s for v in FINGERS.values() for s in v}


def heat_weights(ob_mesh, ob_arm):
    """Blender's bone-heat automatic weights -> {bone: np.array}."""
    for ob in bpy.context.view_layer.objects:
        ob.select_set(False)
    ob_mesh.select_set(True)
    ob_arm.select_set(True)
    bpy.context.view_layer.objects.active = ob_arm
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')
    n = len(ob_mesh.data.vertices)
    W = collections.defaultdict(lambda: np.zeros(n))
    names = {g.index: g.name for g in ob_mesh.vertex_groups}
    for v in ob_mesh.data.vertices:
        for g in v.groups:
            W[names[g.group]][v.index] = g.weight
    for g in list(ob_mesh.vertex_groups):
        ob_mesh.vertex_groups.remove(g)
    for m in list(ob_mesh.modifiers):
        if m.type == 'ARMATURE':
            ob_mesh.modifiers.remove(m)
    return W


def hybrid_weights(ob_mesh, co, J, ob_arm):
    """Bone heat for the body; exact face-set weights for the head (rigid) and the hands/fingers."""
    me = ob_mesh.data
    H = heat_weights(ob_mesh, ob_arm)
    R = skin_weights(me, co, J, ob_arm)
    vs = vert_sets(me)
    n = len(co)
    owner = np.array([max(vs[i]) for i in range(n)])
    head = np.isin(owner, list(HEAD_SETS))
    hand = np.isin(owner, list(HAND_SETS))
    neck = owner == 6
    out = collections.defaultdict(lambda: np.zeros(n))
    keys = set(H) | set(R)
    for k in keys:
        h = H[k] if k in H else np.zeros(n)
        r = R[k] if k in R else np.zeros(n)
        out[k] = np.where(head | hand | neck, r, h)
    # wrist: blend the face-set weights into the heat weights over the first 2.5 cm of the forearm
    for s in 'LR':
        a, b = np.array(J[f'hand.{s}']), np.array(J[f'forearm.{s}'])
        d = (b - a) / np.linalg.norm(b - a)
        x = (co - a) @ d
        m = (owner == 262) & ((co[:, 0] > 0) == (s == 'L')) & (x < 0.04)
        t = np.clip(x[m] / 0.04, 0, 1)
        for k in keys:
            h = H[k][m] if k in H else 0
            r = R[k][m] if k in R else 0
            out[k][m] = r * (1 - t) + h * t
    tot = sum(out.values())
    tot[tot == 0] = 1
    return {k: v / tot for k, v in out.items() if v.max() > 1e-4}
