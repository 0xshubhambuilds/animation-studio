"""Pose optimisation (opposed pads at a gap) and roll-sweep placement for the armature hands."""
import math
import json
import numpy as np
import bpy
from scipy.optimize import minimize

import armhand as AH
import hands2 as H2
from b3d import MM


def pose_from(x):
    ci, cm, tf, tt, ts, t1, t2 = x
    p = {}
    for f, (a, b, c, sp), cc in (('index', (-50, -45, -15, -4), ci), ('middle', (-55, -50, -18, 0), cm),
                                  ('ring', (-68, -62, -26, 3), cm * 1.05), ('little', (-74, -62, -26, 6), cm * 1.1)):
        p[f + '1'] = (a * cc, sp)
        p[f + '2'] = (b * cc, 0)
        p[f + '3'] = (c * cc, 0)
    p['thumb0'] = (tf, ts, tt)
    p['thumb1'] = (t1, 0)
    p['thumb2'] = (t2, 0)
    return p


def pads_normals(hand, pose, names=('thumb', 'index')):
    AH.set_pose(hand.arm, pose)
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(hand.me.evaluated_get(dg))
    me.transform(hand.me.matrix_world)
    idx = [hand.pad_idx[k] for k in names] + [hand.wrist_idx, hand.knuck_idx]
    P = np.array([me.vertices[i].co[:] for i in idx]) / MM
    N = np.array([me.vertices[i].normal[:] for i in idx])
    bpy.data.meshes.remove(me)
    return P, N


def optimise_pinch(hand, gap, x0=None, pad2='index', cm_fixed=None, perp=0.0):
    x0 = np.array([0.75, 0.8, -30.0, -45.0, 8.0, -12.0, -12.0]) if x0 is None else np.asarray(x0, float)
    lo = np.array([0.3, 0.3, -60, -95, -20, -45, -50])
    hi = np.array([1.3, 1.3, 10, 10, 30, 10, 10])
    if cm_fixed is not None:
        x0[1] = lo[1] = hi[1] = cm_fixed

    def cost(x):
        x = np.clip(x, lo, hi)
        P, N = pads_normals(hand, pose_from(x), ('thumb', pad2))
        T, I, Wr, Kn = P
        nT, nI = N[0], N[1]
        d = np.linalg.norm(I - T)
        u = (I - T) / d
        c = 3.0 * (d - gap) ** 2 + 60 * (1 - nT @ u) ** 2 + 60 * (1 + nI @ u) ** 2
        fo = (Kn - Wr) / np.linalg.norm(Kn - Wr)
        c += perp * (u @ fo) ** 2
        c += 0.02 * np.sum(((x - x0) / np.array([0.3, 0.3, 20, 25, 15, 15, 15])) ** 2)
        return c
    r = minimize(cost, x0, method='Nelder-Mead', options=dict(maxiter=1200, xatol=0.01, fatol=1e-5))
    x = np.clip(r.x, lo, hi)
    P, N = pads_normals(hand, pose_from(x), ('thumb', pad2))
    d = float(np.linalg.norm(P[1] - P[0]))
    fo = (P[3] - P[2]) / np.linalg.norm(P[3] - P[2])
    u = (P[1] - P[0]) / d
    print('pinch axis . forearm', round(float(u @ fo), 3))
    return x, d, float(r.fun)


def rot_a_to_b(a, b):
    a = a / np.linalg.norm(a)
    b = b / np.linalg.norm(b)
    v = np.cross(a, b)
    c = float(a @ b)
    if np.linalg.norm(v) < 1e-9:
        return np.eye(3) if c > 0 else -np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K * (1 / (1 + c))


def rot_axis(axis, ang):
    axis = axis / np.linalg.norm(axis)
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + math.sin(ang) * K + (1 - math.cos(ang)) * K @ K


def sweep_place(hand, pose, mirror, thumb_tgt, pinch_dir, sdf, wrist_score, pad2='index', step=3):
    """Align thumb->pad2 with pinch_dir, thumb pad on thumb_tgt, choose roll about the pinch axis."""
    V = hand.posed(pose)
    if mirror:
        V = V * np.array([-1.0, 1.0, 1.0])
    T, I = V[hand.pad_idx['thumb']], V[hand.pad_idx[pad2]]
    W = V[hand.wrist_idx]
    R0 = rot_a_to_b(I - T, np.asarray(pinch_dir, float))
    sub = V[::3]
    best = None
    for deg in range(0, 360, step):
        Rm = rot_axis(np.asarray(pinch_dir, float), math.radians(deg)) @ R0
        t = np.asarray(thumb_tgt) - Rm @ T
        Vw = sub @ Rm.T + t
        d = sdf(Vw)
        pen = float(np.sum(np.minimum(d + 0.25, 0) ** 2))
        w = Rm @ W + t
        s = pen * 0.05 + wrist_score(w)
        if best is None or s < best[0]:
            best = (s, deg, Rm, t, pen, float(d.min()), w)
    return best
