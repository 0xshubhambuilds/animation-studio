"""Hands v2: armature rig (bone heat), shrinkwrapped nails, hand-authored poses, rigid placement by contacts."""
import math
import bpy
import numpy as np
from mathutils import Vector, Matrix

import lockgeo as G
from b3d import MM, mesh_from
import build_hands as BH
import armhand as AH
from handrig import FINGERS


# ------------------------------------------------------------------ nails
def nail_plate(R, f):
    """Rest-frame (mm) grid plate hovering over the dorsal tip of a finger, plus its frame."""
    if f == 'thumb':
        T = R.chains['thumb']
        a, b = T[2], T[3]
        w = R.w['thumb2']
        width_f, len_f, end_off = 0.66, 0.52, 2.2
    else:
        J = R.chains[f]
        a, b = J[2], J[3]
        w = R.w[f + '3']
        width_f, len_f, end_off = 0.62, 0.50, 2.0
    V = R.V
    u = (b - a) / np.linalg.norm(b - a)
    # dorsal direction: thumb nail faces away from the palm and toward -Y/+X; fingers toward -Y
    d0 = np.array([0.0, -1.0, 0.0]) if f != 'thumb' else np.array([0.45, -1.0, 0.0])
    d0 = d0 - (d0 @ u) * u
    d0 /= np.linalg.norm(d0)
    side = np.cross(u, d0)
    seg = np.linalg.norm(b - a)
    P = V - a
    pu, pv, pw = P @ u, P @ side, P @ d0
    band = (w > 0.5) & (np.abs(pu - 0.6 * seg) < 3.0)
    half_w = np.percentile(np.abs(pv[band]), 90) if band.sum() > 5 else 7.0
    tip_u = pu[w > 0.5].max()
    L = seg * len_f
    u1 = tip_u - end_off
    u0 = u1 - L
    Wn = 2 * half_w * width_f
    nu, nv = 16, 12
    verts = []
    for j in range(nu + 1):
        s = j / nu
        for i in range(nv + 1):
            tv = (i / nv - 0.5) * 2
            # rounded outline: narrower near the root corners and rounded free edge
            wscale = 1.0 - 0.18 * (1 - s) ** 3 - 0.25 * max(0.0, s - 0.8) ** 2 / 0.04
            vv = tv * Wn / 2 * max(wscale, 0.2)
            verts.append(a + (u0 + s * L) * u + vv * side + (half_w + 3.0) * d0)
    faces = []
    for j in range(nu):
        for i in range(nv):
            k = j * (nv + 1) + i
            faces.append((k, k + nv + 1, k + nv + 2, k + 1))
    return np.array(verts), faces, (nu, nv), d0


def make_nails(R, me_ob, coll):
    """Shrinkwrap plates onto the rest skin, then tuck edges under the skin and give thickness."""
    nails = {}
    for f in FINGERS + ['thumb']:
        V, F, (nu, nv), d0 = nail_plate(R, f)
        ob = mesh_from('nailplate_' + f, V * MM, F, smooth=True, coll=coll)
        sw = ob.modifiers.new('sw', 'SHRINKWRAP')
        sw.target = me_ob
        sw.wrap_method = 'PROJECT'
        sw.use_project_z = False
        sw.use_negative_direction = True
        sw.use_positive_direction = True
        sw.project_limit = 0.012
        # project along -d0 (toward the finger)
        sw.use_project_x = False
        sw.use_project_y = False
        ob.modifiers.remove(sw)
        sw = ob.modifiers.new('sw', 'SHRINKWRAP')
        sw.target = me_ob
        sw.wrap_method = 'NEAREST_SURFACEPOINT'
        sw.offset = 0.00022
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        Vn = np.array([v.co[:] for v in me.vertices]) / MM
        bpy.data.meshes.remove(me)
        ob.modifiers.clear()
        # edge tuck / free-edge lift
        grid = Vn.reshape(nu + 1, nv + 1, 3)
        for j in range(nu + 1):
            s = j / nu
            for i in range(nv + 1):
                tv = abs(i / nv - 0.5) * 2
                tuck = 0.38 * max(0.0, (0.25 - s) / 0.25) ** 1.5 + 0.30 * max(0.0, (tv - 0.7) / 0.3) ** 1.5
                lift = 0.12 * max(0.0, (s - 0.85) / 0.15)
                grid[j, i] += d0 * (lift - tuck)
        top = grid.reshape(-1, 3)
        bot = top - d0 * 0.34
        allv = np.vstack([top, bot])
        n = len(top)
        faces = [tuple(q) for q in F] + [tuple(reversed([x + n for x in q])) for q in F]
        ring = [j * (nv + 1) for j in range(nu + 1)] + [nu * (nv + 1) + i for i in range(1, nv + 1)] + \
               [j * (nv + 1) + nv for j in range(nu - 1, -1, -1)] + [i for i in range(nv - 1, 0, -1)]
        for k in range(len(ring)):
            p, q = ring[k], ring[(k + 1) % len(ring)]
            faces.append((p, q, q + n, p + n))
        me2 = bpy.data.meshes.new('nail_' + f)
        me2.from_pydata([tuple(x) for x in allv * MM], [], faces)
        me2.update()
        for p in me2.polygons:
            p.use_smooth = True
        ob.data = me2
        ob.name = 'nail_' + f
        nails[f] = ob
    return nails


# ------------------------------------------------------------------ rig
class Hand:
    def __init__(self, name, coll):
        self.coll = coll
        R = BH.rig()
        self.R = R
        V, F = BH.base_mesh()
        arm, me_ob, old_nails = AH.build_rig(name, coll)
        for n in old_nails:
            bpy.data.objects.remove(n, do_unlink=True)
        self.arm, self.me = arm, me_ob
        nails = make_nails(R, me_ob, coll)
        self.nails = []
        for f, nob in nails.items():
            bone = 'thumb2' if f == 'thumb' else f + '3'
            mw = nob.matrix_world.copy()
            nob.parent = arm
            nob.parent_type = 'BONE'
            nob.parent_bone = bone
            bpy.context.view_layer.update()
            nob.matrix_world = mw
            self.nails.append(nob)
        # pad vertex indices (rest)
        self.pad_idx = {}
        for f in ('thumb', 'index', 'middle', 'ring', 'index_side'):
            p, n = BH.pad_rest(f)
            self.pad_idx[f] = int(np.argmin(np.linalg.norm(V - p, axis=1)))
        self.wrist_idx = int(np.argmin(np.linalg.norm(V - np.array([8.0, 0.0, 0.0]), axis=1)))
        self.knuck_idx = int(np.argmin(np.linalg.norm(V - R.chains['middle'][0] - np.array([0, -8.0, 0]), axis=1)))

    def posed(self, pose):
        AH.set_pose(self.arm, pose)
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(self.me.evaluated_get(dg))
        me.transform(self.me.matrix_world)
        V = np.array([v.co[:] for v in me.vertices]) / MM
        bpy.data.meshes.remove(me)
        return V

    def bake(self, pose, name, mirror):
        AH.set_pose(self.arm, pose)
        hob, nob = AH.bake(self.arm, self.me, self.nails, name, self.coll, mirror=mirror)
        hob.data.materials.append(BH.skin_material())
        nob.data.materials.append(BH.nail_material())
        # redness attribute
        red = BH.redness(self.R, self.R.V)
        a = hob.data.attributes.new('red', 'FLOAT', 'POINT')
        a.data.foreach_set('value', red.astype(np.float32))
        return hob, nob

    def hide_rig(self):
        for ob in [self.arm, self.me] + self.nails:
            ob.hide_render = True
            ob.hide_viewport = True


def kabsch(A, B, w):
    ca = (A * w[:, None]).sum(0) / w.sum()
    cb = (B * w[:, None]).sum(0) / w.sum()
    Hm = ((A - ca) * w[:, None]).T @ (B - cb)
    U, S, Vt = np.linalg.svd(Hm)
    d = np.sign(np.linalg.det(Vt.T @ U.T))
    Rm = Vt.T @ np.diag([1, 1, d]) @ U.T
    return Rm, cb - Rm @ ca


def place(hand, pose, mirror, contacts, wrist_target, wrist_w=0.35):
    """contacts: [(pad_name, target_mm)], wrist_target: point (mm) the wrist should head toward."""
    V = hand.posed(pose)
    if mirror:
        V = V * np.array([-1.0, 1.0, 1.0])
    A = [V[hand.pad_idx[p]] for p, _ in contacts] + [V[hand.wrist_idx]]
    B = [t for _, t in contacts] + [wrist_target]
    w = np.array([1.0] * len(contacts) + [wrist_w])
    Rm, t = kabsch(np.array(A), np.array(B), w)
    Vw = (Rm @ V.T).T + t
    res = [float(np.linalg.norm(Vw[hand.pad_idx[p]] - tgt)) for p, tgt in contacts]
    return Rm, t, Vw, res


def to_matrix(Rm, t):
    M = Matrix.Identity(4)
    for i in range(3):
        for j in range(3):
            M[i][j] = Rm[i, j]
        M[i][3] = t[i] * MM
    return M
