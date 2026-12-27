"""Pose helpers: limb IK on the rigid-part rig, bicycle part transforms, instance emission."""
import numpy as np

import bicycle as BK
import rig as R
import vx

LIMBS = {
    'legL': ('thighL', 'shinL', 'footL'),
    'legR': ('thighR', 'shinR', 'footR'),
    'armL': ('uarmL', 'farmL', 'handL'),
    'armR': ('uarmR', 'farmR', 'handR'),
}


def solve_limb(rg, pose, root, limb, target, pole, end_q_world=None):
    """Set pose for a 2-bone limb so that the end joint pivot reaches `target` (world)."""
    j1, j2, j3 = LIMBS[limb]
    J = rg.joints
    G = rg.fk(pose, root)
    gp = G[J[j1].parent]
    p1r, p2r, p3r = J[j1].pivot, J[j2].pivot, J[j3].pivot
    l1 = np.linalg.norm(p2r - p1r)
    l2 = np.linalg.norm(p3r - p2r)
    p1w = gp.apply(p1r)
    kw = R.two_bone_ik(p1w, target, l1, l2, pole)
    q1w = vx.q_mul(R.q_between(vx.q_rot(gp.q, p2r - p1r), kw - p1w), gp.q)
    pose[j1] = vx.q_mul(R.q_inv(gp.q), q1w)
    G = rg.fk(pose, root)
    g1 = G[j1]
    aw = np.asarray(target, float)
    # clamp target onto reachable sphere for the second bone
    q2w = vx.q_mul(R.q_between(vx.q_rot(g1.q, p3r - p2r), aw - kw), g1.q)
    pose[j2] = vx.q_mul(R.q_inv(g1.q), q2w)
    if end_q_world is not None:
        G = rg.fk(pose, root)
        pose[j3] = vx.q_mul(R.q_inv(G[j2].q), end_q_world)
    return pose


def char_insts(parts, ids, rg, pose, root, space=0, flags=0, clip=(0, 0, 0, 0)):
    G = rg.fk(pose, root)
    out = []
    for p, i in zip(parts, ids):
        q, t, s = rg.part_xf(G, p)
        out.append(dict(model=i, q=q, t=t, s=s, space=space, flags=flags, clip=clip, name=p['name']))
    return out


def bike_xfs(root, wheel_ang, crank_ang, steer=0.0):
    """returns dict part -> Xform (rest bike coords -> world)"""
    out = {}
    out['frame'] = root
    axis = BK.HEAD_TOP - BK.HEAD_BOT
    axis = axis / np.linalg.norm(axis)
    st = root * R.Xform.about(BK.HEAD_BOT, vx.q_axis(axis, steer))
    out['steer'] = st
    out['wheelF'] = st * R.Xform.about((0, BK.AXLE_Y, BK.FRONT_Z), vx.q_axis((1, 0, 0), wheel_ang))
    out['wheelR'] = root * R.Xform.about((0, BK.AXLE_Y, BK.REAR_Z), vx.q_axis((1, 0, 0), wheel_ang))
    out['crank'] = root * R.Xform.about(BK.BB, vx.q_axis((1, 0, 0), crank_ang))
    L = BK.CRANK_LEN
    for nm, s, ph in (('pedalL', 1, 0.0), ('pedalR', -1, np.pi)):
        a = crank_ang
        # arm tip in bike coords (rotation about +x of (s*X, L sin ph, L cos ph))
        y0, z0 = L * np.sin(ph), L * np.cos(ph)
        y = y0 * np.cos(a) - z0 * np.sin(a)
        z = y0 * np.sin(a) + z0 * np.cos(a)
        sp = BK.BB + np.array([s * BK.PEDAL_X, y, z])
        out[nm] = root * R.Xform(None, sp)
    return out


def pedal_world(root, crank_ang, side):
    L = BK.CRANK_LEN
    ph = 0.0 if side == 'L' else np.pi
    s = 1 if side == 'L' else -1
    a = crank_ang
    y0, z0 = L * np.sin(ph), L * np.cos(ph)
    y = y0 * np.cos(a) - z0 * np.sin(a)
    z = y0 * np.sin(a) + z0 * np.cos(a)
    return root.apply(BK.BB + np.array([s * (BK.PEDAL_X + 0.035), y + 0.012, z]))


def bike_insts(bparts, bids, xfs, space=0):
    out = []
    for nm, (part, piv) in bparts.items():
        g = xfs[nm]
        out.append(dict(model=bids[nm], q=g.q, t=g.apply(part.lo), s=BK.VS, space=space, flags=0,
                        clip=(0, 0, 0, 0), name=nm))
    return out


def rider_pose(brig, root_bike, crank_ang, lean=0.22, head_turn=0.0, bob=0.0):
    """Boy seated on the saddle, hands on grips, feet on pedals. Returns (pose, root Xform)."""
    pose = {}
    # pelvis: sit bones on saddle; forward lean about x
    seat = BK.SADDLE + np.array([0.0, 0.03, -0.02])
    sit_rest = np.array([0.0, 0.84, -0.01])  # rest-pose point that rests on the saddle
    q_lean = vx.q_axis((1, 0, 0), lean * 0.45)
    root_local = R.Xform(q_lean, seat - vx.q_rot(q_lean, sit_rest) + np.array([0, bob, 0]))
    root = root_bike * root_local
    pose['chest'] = vx.q_axis((1, 0, 0), lean * 0.55)
    pose['head'] = vx.q_mul(vx.q_axis((0, 1, 0), head_turn), vx.q_axis((1, 0, 0), -lean * 0.8))
    for side in ('L', 'R'):
        tgt = pedal_world(root_bike, crank_ang, side)
        pole = root_bike.apply(np.array([0.10 if side == 'L' else -0.10, 0.9, 0.6]))
        solve_limb(brig, pose, root, 'leg' + side, tgt + vx.q_rot(root_bike.q, [0, 0.055, -0.02]), pole,
                   end_q_world=vx.q_mul(root_bike.q, vx.q_axis((1, 0, 0), 0.05)))
        grip = BK.GRIP_L if side == 'L' else BK.GRIP_R
        gw = root_bike.apply(grip + np.array([0, -0.01, -0.01]))
        pole = root_bike.apply(np.array([0.45 if side == 'L' else -0.45, 0.9, -0.2]))
        solve_limb(brig, pose, root, 'arm' + side, gw, pole,
                   end_q_world=vx.q_mul(root_bike.q, vx.q_axis((1, 0, 0), 1.25)))
    # kurta panels follow thighs (front) and stay back-ish (back)
    G = brig.fk(pose, root)
    pose['skirtF'] = vx.q_axis((1, 0, 0), -1.0)
    pose['skirtB'] = vx.q_axis((1, 0, 0), 0.25)
    return pose, root


def sidesaddle_pose(grig, root_bike, sway=0.0, look=0.35, hand_on_boy=None):
    """Girl sitting sideways on the carrier, facing the bike's left (+x), legs hanging left."""
    pose = {}
    q_face = vx.q_axis((0, 1, 0), np.pi / 2)
    seat = np.array([0.03, BK.CARRIER_Y + 0.055, -0.56])
    sit_rest = np.array([0.0, 0.80, -0.04])
    root_local = R.Xform(q_face, seat - vx.q_rot(q_face, sit_rest))
    root = root_bike * root_local * R.Xform.about((0, 0.85, 0), vx.q_axis((0, 0, 1), sway * 0.05))
    pose['chest'] = vx.q_mul(vx.q_axis((0, 1, 0), -0.25), vx.q_axis((1, 0, 0), 0.06))
    pose['head'] = vx.q_mul(vx.q_axis((0, 1, 0), -look), vx.q_axis((1, 0, 0), -0.05))
    # thighs forward (hip flexion), shins hanging
    for side, sx in (('L', 1), ('R', -1)):
        knee_tgt = root.apply(np.array([sx * 0.085, 0.84, 0.36]))
        ankle_tgt = root.apply(np.array([sx * 0.08 + 0.005 * sx, 0.47 + 0.02 * sway * sx, 0.44]))
        pole = root.apply(np.array([sx * 0.09, 1.2, 1.2]))
        solve_limb(grig, pose, root, 'leg' + side, ankle_tgt, pole,
                   end_q_world=vx.q_mul(root.q, vx.q_axis((1, 0, 0), 0.25)))
    pose['skirtF'] = vx.q_axis((1, 0, 0), -1.40)
    pose['skirtB'] = vx.q_axis((1, 0, 0), 0.30)
    # arms: right hand on boy's back (toward bike front), left hand on lap
    G = grig.fk(pose, root)
    if hand_on_boy is not None:
        pole = root.apply(np.array([-0.5, 0.9, 0.0]))
        solve_limb(grig, pose, root, 'armR', hand_on_boy, pole)
    lap = root.apply(np.array([0.06, 0.88, 0.26]))
    solve_limb(grig, pose, root, 'armL', lap, root.apply(np.array([0.45, 1.0, -0.1])))
    return pose, root
