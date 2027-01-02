"""Solve the three hand poses once (pinch optimisation -> coarse orientation search -> local refine).

Writes WORK/hands.json: {name: {x: pose params, R: 3x3, t: mm, parent: 'root'|'key_red'|'key_brass'|'press'}}.
Run: python handsolve.py
"""
import sys
import os
import math
import json
import time
import itertools

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from scipy.optimize import minimize  # noqa: E402
from scipy.spatial.transform import Rotation as SR  # noqa: E402

import lockgeo as G  # noqa: E402
import hands2 as H2  # noqa: E402
import handpose as HP  # noqa: E402
import armhand as AH  # noqa: E402
import build_hands as BH  # noqa: E402
from b3d import MM  # noqa: E402

WORK = os.environ.get('PADLOCK_WORK', '/projects/sandbox/.work/padlock')
LO = np.array([0.3, 0.5, -60, -95, -20, -45, -50])
HI = np.array([1.3, 1.4, 10, 10, 30, 10, 10])


def union_sdf(*fs):
    def f(P):
        return np.min(np.stack([g(P) for g in fs], 0), 0)
    return f


class Solver:
    def __init__(self, hand, mirror):
        self.hand = hand
        self.mir = np.array([-1.0, 1.0, 1.0]) if mirror else np.ones(3)
        self.cache = {}

    def VN(self, xp):
        k = tuple(np.round(xp, 2))
        if k not in self.cache:
            AH.set_pose(self.hand.arm, HP.pose_from(xp))
            dg = bpy.context.evaluated_depsgraph_get()
            me = bpy.data.meshes.new_from_object(self.hand.me.evaluated_get(dg))
            me.transform(self.hand.me.matrix_world)
            V = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get('co', V)
            N = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get('normal', N)
            bpy.data.meshes.remove(me)
            self.cache[k] = (V.reshape(-1, 3) / MM * self.mir, N.reshape(-1, 3) * self.mir)
        return self.cache[k]


def solve(name, hand, mirror, gap, cm, pads, sdf, wrist_target, face_fn, n_coarse=4, perp=0.0, pad2='index',
          keepout=None, wrist_w=0.004):
    """pads: {'thumb': (inward_normal), pad2: (inward_normal)}; face_fn(thumb_pt, pad2_pt) -> penalty."""
    t0 = time.time()
    S = Solver(hand, mirror)
    x, d, c = HP.optimise_pinch(hand, gap, cm_fixed=cm, perp=perp, pad2=pad2)
    V, N = S.VN(x)
    iT, iI = hand.pad_idx['thumb'], hand.pad_idx[pad2]
    T, I, Wp = V[iT], V[iI], V[hand.wrist_idx]
    nin_T = np.asarray(pads['thumb'], float)
    nin_I = np.asarray(pads[pad2], float)
    # coarse: align the pinch axis with the contact axis (thumb -> pad2 = -nin_T direction reversed)
    axis = nin_T / np.linalg.norm(nin_T)
    R0 = HP.rot_a_to_b(I - T, axis)
    sub = V[::3]
    cands = []
    for rz, rx, roll in itertools.product(range(-40, 41, 10), range(-40, 41, 10), range(0, 360, 10)):
        Rm = SR.from_euler('zx', [rz, rx], degrees=True).as_matrix()
        Rm = HP.rot_axis(axis, math.radians(roll)) @ Rm @ R0
        for tp in face_fn('candidates'):
            t = np.asarray(tp) - Rm @ T
            ip = Rm @ I + t
            dI = float(sdf(ip[None])[0])
            if abs(dI) > 2.0:
                continue
            Vw = sub @ Rm.T + t
            dd = sdf(Vw)
            pen = float(np.sum(np.minimum(dd + 0.25, 0) ** 2))
            wr = Rm @ Wp + t
            score = pen + wrist_w * float(np.sum((wr - wrist_target) ** 2)) + 4 * abs(dI) + face_fn(Rm @ T + t, ip)
            if keepout is not None:
                score += keepout(Vw)
            cands.append((score, Rm, t))
    cands.sort(key=lambda c_: c_[0])
    print(f'{name}: pinch gap {d:.2f}, {len(cands)} coarse candidates in {time.time() - t0:.1f}s')
    best = None
    for score, R0c, t0c in cands[:n_coarse]:
        def cost(X, verbose=False):
            xp = np.clip(X[:7], LO, HI)
            V, N = S.VN(xp)
            Rm = SR.from_rotvec(X[7:10]).as_matrix() @ R0c
            t = t0c + X[10:13]
            Vw = V @ Rm.T + t
            dd = sdf(Vw)
            c = 30 * (dd[iT] - 0.12) ** 2 + 30 * (dd[iI] - 0.12) ** 2
            nT, nI = Rm @ N[iT], Rm @ N[iI]
            c += 20 * (1 - nT @ nin_T) ** 2 + 20 * (1 - nI @ nin_I) ** 2
            c += 6.0 * np.sum(np.minimum(dd[::2] + 0.1, 0) ** 2)
            wr = Vw[hand.wrist_idx]
            c += wrist_w * np.sum((wr - wrist_target) ** 2)
            c += 0.2 * np.sum(((xp - x) / np.array([0.3, 0.3, 20, 25, 15, 15, 15])) ** 2)
            c += face_fn(Vw[iT], Vw[iI])
            if keepout is not None:
                c += keepout(Vw[::2])
            if verbose:
                return c, dict(dT=round(float(dd[iT]), 2), dI=round(float(dd[iI]), 2),
                               nT=round(float(nT @ nin_T), 2), nI=round(float(nI @ nin_I), 2),
                               min_sdf=round(float(dd.min()), 2), n_in=int((dd < -0.4).sum()),
                               wrist=np.round(wr, 0).tolist(), thumb=np.round(Vw[iT], 1).tolist(),
                               pad2=np.round(Vw[iI], 1).tolist())
            return c
        X0 = np.r_[x, np.zeros(6)]
        bnds = [(a, b) for a, b in zip(LO, HI)] + [(-0.6, 0.6)] * 3 + [(-10, 10)] * 3
        r = minimize(cost, X0, method='Powell', bounds=bnds, options=dict(maxiter=8000, xtol=1e-3, ftol=1e-6))
        if best is None or r.fun < best[0]:
            best = (r.fun, r.x, R0c, t0c, cost)
    fun, X, R0c, t0c, cost = best
    c, info = cost(X, True)
    xp = np.clip(X[:7], LO, HI)
    Rm = SR.from_rotvec(X[7:10]).as_matrix() @ R0c
    t = t0c + X[10:13]
    print(f'{name}: refined cost {c:.2f} {info} in {time.time() - t0:.1f}s')
    return dict(x=xp.tolist(), R=Rm.tolist(), t=t.tolist(), info=info)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    hand = H2.Hand('rig', sc.collection)
    only = sys.argv[1:]
    path = os.path.join(WORK, 'hands.json')
    out = json.load(open(path)) if os.path.exists(path) else {}
    # ---- left hand holding the padlock: thumb on the front face, index on the back face
    def face_grip(a, b=None):
        if isinstance(a, str):
            return [(-17.0, G.BODY_Y[0] - 0.2, 14.0), (-15.0, G.BODY_Y[0] - 0.2, 20.0), (-13.0, G.BODY_Y[0] - 0.2, 26.0)]
        pT, pI = a, b
        return 2.0 * (max(0, pT[0] + 8) ** 2 + max(0, -21 - pT[0]) ** 2 + max(0, 5 - pT[2]) ** 2 +
                      max(0, pT[2] - 34) ** 2 + max(0, pI[0] + 4) ** 2 + max(0, 4 - pI[2]) ** 2)
    def keep_grip(Vw):
        m = (Vw[:, 0] > -10.5) & (Vw[:, 2] > -3.0)
        return 2.0 * float(np.sum((Vw[m, 0] + 10.5) ** 2))
    def face_grip(a, b=None):
        if isinstance(a, str):
            return [(-17.0, G.BODY_Y[0] - 0.2, 14.0), (-16.0, G.BODY_Y[0] - 0.2, 20.0), (-15.0, G.BODY_Y[0] - 0.2, 26.0)]
        pT, pI = a, b
        return 2.0 * (max(0, pT[0] + 11.5) ** 2 + max(0, -21 - pT[0]) ** 2 + max(0, 8 - pT[2]) ** 2 +
                      max(0, pT[2] - 34) ** 2 + max(0, pI[0] + 11) ** 2 + max(0, 8 - pI[2]) ** 2) + \
            10.0 * ((pT[1] - (G.BODY_Y[0] - 0.2)) ** 2 + (pI[1] - (G.BODY_Y[1] + 0.2)) ** 2)
    r = None if only == ['keys'] else solve('grip_L', hand, True, 21.0, 1.2, {'thumb': (0, 1.0, 0), 'index': (0, -1.0, 0)}, BH.body_sdf,
              np.array([-80.0, 30.0, -40.0]), face_grip, perp=40.0, keepout=keep_grip, wrist_w=0.01, n_coarse=8)
    if r is not None:
        r['parent'] = 'root'
        r['mirror'] = True
        out['hand_L'] = r
    if only == ['grip']:
        json.dump(out, open(path, 'w'), indent=1)
        print('saved grip only')
        return
    if only == ['keys']:
        pass
    # ---- right hand pinching each key head (key frame: head spans z -31..-5, faces at y = +-half)
    for key, half, nm in (('key_red', 2.3, 'hand_R_red'), ('key_brass', 1.0, 'hand_R_br')):
        if key == 'key_red':
            head = BH.box_sdf((-13.4, -half, -31.2), (11.8, half, -5.2))
        else:
            head = BH.box_sdf((-13.2, -half, -29.6), (11.6, half, -5.0))
        blade = BH.box_sdf((-4.6, -1.0, -5.5), (3.4, 1.0, 26.0))
        body = lambda P: BH.body_sdf(P + np.array([0, 0, G.KEY_FULL_TIP - G.TIP_S]))  # noqa: E731
        sdf = union_sdf(head, blade)

        def face_key(a, b=None, half=half):
            if isinstance(a, str):
                return [(1.0, -half - 0.2, -19.0), (3.0, -half - 0.2, -23.0), (-1.0, -half - 0.2, -16.0)]
            pT, pI = a, b
            return 2.0 * (max(0, pT[2] + 9) ** 2 + max(0, -28 - pT[2]) ** 2 + max(0, abs(pT[0]) - 8) ** 2 +
                          max(0, pI[2] + 9) ** 2 + max(0, -28 - pI[2]) ** 2)
        def keep_key(Vw):
            # nothing in front of the key head toward the camera, nothing above the key shoulder
            m1 = Vw[:, 1] < -14.0
            m2 = Vw[:, 2] > -4.0
            return 0.5 * float(np.sum((Vw[m1, 1] + 14.0) ** 2)) + 2.0 * float(np.sum((Vw[m2, 2] + 4.0) ** 2))
        r = solve(nm, hand, False, 2 * half + 0.4, 1.25, {'thumb': (0, 1.0, 0), 'index': (0, -1.0, 0)}, sdf,
                  np.array([45.0, 15.0, -125.0]), face_key, keepout=keep_key, wrist_w=0.01, n_coarse=6)
        r['parent'] = key
        r['mirror'] = False
        out[nm] = r
    if only == ['keys']:
        json.dump(out, open(path, 'w'), indent=1)
        print('saved keys only')
        return
    # ---- right thumb pressing the open shackle top (lock frame at the open height)
    top = G.ARC_CENTER_LOCKED + G.LEG_X + G.SHACKLE_R + G.POP_H
    arc_c = np.array([0.0, 0.0, G.ARC_CENTER_LOCKED + G.POP_H])

    def shackle_sdf(P):
        q = P - arc_c
        rxz = np.sqrt(q[:, 0] ** 2 + q[:, 2] ** 2)
        d_arc = np.sqrt((rxz - G.LEG_X) ** 2 + q[:, 1] ** 2) - G.SHACKLE_R
        d_arc = np.where(q[:, 2] >= 0, d_arc, 1e3)
        d_leg = np.minimum(np.sqrt((np.abs(q[:, 0]) - G.LEG_X) ** 2 + q[:, 1] ** 2) - G.SHACKLE_R + np.maximum(q[:, 2], 0) * 1e3, 1e3)
        return np.minimum(np.minimum(d_arc, d_leg), BH.body_sdf(P))

    def face_press(a, b=None):
        if isinstance(a, str):
            return [(-2.0, -0.5, top + 0.2), (2.0, -0.5, top + 0.2)]
        return 0.0
    S = Solver(hand, False)
    x, d, c = HP.optimise_pinch(hand, 30.0, cm_fixed=1.3)
    # press: only the thumb touches; use a relaxed pose and orientation search for the thumb pad facing down
    V, N = S.VN(np.array([0.9, 1.3, -5.0, -12.0, -4.0, -4.0, -8.0]))
    iT = hand.pad_idx['thumb']
    best = None
    for az, el, roll in itertools.product(range(0, 360, 15), range(-30, 61, 15), range(0, 360, 15)):
        Rm = SR.from_euler('zyx', [az, el, roll], degrees=True).as_matrix()
        nT = Rm @ N[iT]
        if nT[2] > -0.85:
            continue
        t = np.array([-1.0, -0.4, top + 0.15]) - Rm @ V[iT]
        Vw = V[::3] @ Rm.T + t
        dd = shackle_sdf(Vw)
        pen = float(np.sum(np.minimum(dd + 0.25, 0) ** 2))
        wr = Rm @ V[hand.wrist_idx] + t
        sc_ = pen + 0.004 * float(np.sum((wr - np.array([95.0, -70.0, top + 45.0])) ** 2))
        if best is None or sc_ < best[0]:
            best = (sc_, Rm, t, pen, wr, float(dd.min()))
    print('press: score', round(best[0], 2), 'pen', round(best[3], 2), 'min sdf', round(best[5], 2), 'wrist', np.round(best[4], 0).tolist())
    out['hand_R_pr'] = dict(x=[0.9, 1.3, -5.0, -12.0, -4.0, -4.0, -8.0], R=best[1].tolist(), t=best[2].tolist(),
                            parent='press', mirror=False)
    json.dump(out, open(os.path.join(WORK, 'hands.json'), 'w'), indent=1)
    print('saved hands.json')


if __name__ == '__main__':
    main()
