import os, sys, math, time, json, itertools
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy, numpy as np
from scipy.spatial.transform import Rotation as SR
bpy.ops.wm.read_factory_settings(use_empty=True)
import hands2 as H2, handpose as HP, lockgeo as G, build_hands as BH
sc = bpy.context.scene
hand = H2.Hand('rig', sc.collection)
R = hand.R
keys = list(R.w.keys()); Wm = np.stack([R.w[k] for k in keys], 1); dom = np.array(keys)[np.argmax(Wm, 1)]
out = []
t0 = time.time()
for gap, perp in ((21.0, 0.0), (21.0, 40.0), (23.0, 0.0)):
    x, d, c = HP.optimise_pinch(hand, gap, cm_fixed=1.2, perp=perp)
    pose = HP.pose_from(x)
    V = hand.posed(pose) * np.array([-1.0, 1.0, 1.0])
    T, I, Wp = V[hand.pad_idx['thumb']], V[hand.pad_idx['index']], V[hand.wrist_idx]
    sub = V[::3]
    for rz, rx, roll in itertools.product(range(-60, 61, 10), range(-40, 41, 10), range(0, 360, 10)):
        Rm = SR.from_euler('zxy', [rz, rx, roll], degrees=True).as_matrix() @ HP.rot_a_to_b(I - T, np.array([0, 1.0, 0]))
        for tx, tz in ((-16, 22), (-13, 26), (-18, 14), (-12, 18)):
            t = np.array([tx, G.BODY_Y[0] - 0.2, tz]) - Rm @ T
            iw = Rm @ I + t
            dI = BH.body_sdf(iw[None])[0]
            if abs(dI) > 1.5:
                continue
            Vw = sub @ Rm.T + t
            dd = BH.body_sdf(Vw)
            pen = float(np.sum(np.minimum(dd + 0.25, 0) ** 2))
            wr = Rm @ Wp + t
            wb = max(0, wr[0] + 60) * 1.0 + max(0, wr[2] - 5) * 0.6 + max(0, -wr[1] - 45) * 0.8 + max(0, wr[1] - 60) * 0.5
            score = pen + 2.0 * wb + 4 * abs(dI)
            out.append((round(score, 2), gap, perp, rz, rx, roll, tx, tz, round(pen, 2), round(float(dd.min()), 2), round(float(dI), 2), np.round(wr, 0).tolist(), x.tolist(), Rm.tolist(), t.tolist()))
out.sort(key=lambda o: o[0])
print('evals', len(out), round(time.time() - t0, 1), 's')
for o in out[:6]: print(o[:12])
json.dump(out[:6], open(os.path.join(os.environ.get('PADLOCK_WORK', '/projects/sandbox/.work/padlock'), 'grip_candidates.json'), 'w'))
