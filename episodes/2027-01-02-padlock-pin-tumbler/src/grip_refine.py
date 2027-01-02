import os, sys, math, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np
from scipy.optimize import minimize
from scipy.spatial.transform import Rotation as SR
bpy.ops.wm.read_factory_settings(use_empty=True)
import hands2 as H2, handpose as HP, lockgeo as G, build_hands as BH, armhand as AH
from b3d import MM
sc = bpy.context.scene
hand = H2.Hand('rig', sc.collection)
mir = np.array([-1.0, 1.0, 1.0])
cand = json.load(open(os.path.join(os.environ.get('PADLOCK_WORK', '/projects/sandbox/.work/padlock'), 'grip_candidates.json')))[1]
x0 = np.array(cand[12]); R0 = np.array(cand[13]); t0v = np.array(cand[14])
lo = np.array([0.3, 0.5, -60, -95, -20, -45, -50]); hi = np.array([1.3, 1.4, 10, 10, 30, 10, 10])
cache = {}
def getV(xp):
    k = tuple(np.round(xp, 2))
    if k not in cache:
        AH.set_pose(hand.arm, HP.pose_from(xp))
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(hand.me.evaluated_get(dg))
        me.transform(hand.me.matrix_world)
        V = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', V)
        N = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('normal', N)
        bpy.data.meshes.remove(me)
        cache[k] = (V.reshape(-1, 3) / MM * mir, N.reshape(-1, 3) * mir)
    return cache[k]
WT = np.array([-80.0, -100.0, -35.0])
def cost(X, verbose=False):
    xp = np.clip(X[:7], lo, hi)
    V, N = getV(xp)
    Rm = SR.from_rotvec(X[7:10]).as_matrix() @ R0
    t = t0v + X[10:13]
    Vw = V @ Rm.T + t
    iT, iI = hand.pad_idx['thumb'], hand.pad_idx['index']
    dd = BH.body_sdf(Vw)
    c = 30 * (dd[iT] - 0.15) ** 2 + 30 * (dd[iI] - 0.15) ** 2
    nT, nI = Rm @ N[iT], Rm @ N[iI]
    c += 20 * (1 + nT @ np.array([0, 1.0, 0])) ** 2 + 20 * (1 + nI @ np.array([0, -1.0, 0])) ** 2
    c += 6.0 * np.sum(np.minimum(dd[::2] + 0.1, 0) ** 2)
    wr = Vw[hand.wrist_idx]
    c += 0.002 * np.sum((wr - WT) ** 2)
    c += 0.2 * np.sum(((xp - x0) / np.array([0.3, 0.3, 20, 25, 15, 15, 15])) ** 2)
    # thumb pad should stay on the front face region (x in [-21, -9], z in [6, 36])
    pT = Vw[iT]
    c += 2.0 * (max(0, pT[0] + 9) ** 2 + max(0, -21 - pT[0]) ** 2 + max(0, 6 - pT[2]) ** 2 + max(0, pT[2] - 36) ** 2)
    if verbose:
        return c, dict(dT=round(float(dd[iT]), 2), dI=round(float(dd[iI]), 2), nT=round(float(nT[1]), 2), nI=round(float(nI[1]), 2),
                       min_sdf=round(float(dd.min()), 2), n_in=int((dd < -0.3).sum()), wrist=np.round(wr, 0).tolist(), thumb=np.round(pT, 1).tolist(),
                       index=np.round(Vw[iI], 1).tolist())
    return c
X0 = np.r_[x0, np.zeros(6)]
bnds = [(a, b) for a, b in zip(lo, hi)] + [(-0.5, 0.5)] * 3 + [(-8, 8)] * 3
T0 = time.time()
r = minimize(cost, X0, method='Powell', bounds=bnds, options=dict(maxiter=8000, xtol=1e-3, ftol=1e-6))
c, info = cost(r.x, True)
print('refine', round(time.time() - T0, 1), 's cost', round(c, 3), info)
xp = np.clip(r.x[:7], lo, hi)
Rm = SR.from_rotvec(r.x[7:10]).as_matrix() @ R0
t = t0v + r.x[10:13]
print('pose x', np.round(xp, 2).tolist())
json.dump(dict(x=xp.tolist(), R=Rm.tolist(), t=t.tolist()), open(os.path.join(os.environ.get('PADLOCK_WORK', '/projects/sandbox/.work/padlock'), 'grip_L.json'), 'w'))
