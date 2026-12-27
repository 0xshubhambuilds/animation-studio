"""Choreography: character tracks, bicycle motion along the road, camera keyframes, portal mappings."""
import numpy as np

import bicycle as BK
import camera as CAM
import island as IS
import poses as PS
import rig as R
import timeline as TL
import vx
import world as W

# portal mapping island -> world (pure translations)
T_START = np.array([0.0, 0.0, 0.55])
A_C = IS.CANVAS_C.copy()
A_U = np.array([IS.CANVAS_W / 2, 0, 0])
A_V = np.array([0, IS.CANVAS_H / 2, 0])
C0 = np.array([0.30, 1.52, 1.95])          # island camera at T_MORPH (painter's eye)
C0_TGT = np.array([0.06, 1.04, -0.55])
C0_FOV = 50.0

# bike resting spot (the boy waits here, facing -x) and the ride along the road
def _s_at(pred):
    for k in range(len(W.ROAD)):
        if pred(W.ROAD[k]):
            return W.ROAD_S[k]
    return 0.0


S_STOP = _s_at(lambda p: p[0] < -1.35 and p[1] > -2.4)   # just after the bend, heading -x
S_APP = _s_at(lambda p: p[1] > -7.6)                       # waiting on the approach leg
V_RIDE = 4.1


def portal_dict(T, T2=None, enabled=True):
    return dict(c=A_C, u=A_U, v=A_V, q=vx.QID, t=T, t2=T2) if enabled else None


def m_end():
    """translation for the exit portal: B-quad centred where the drifting camera passes backward at T_EXIT+0.3"""
    keys = world_keys()
    path = CAM.Path(keys)
    p, q, fov, ap, foc = path.pose(TL.T_EXIT + 0.30)
    centre_world = p + np.array([0, -0.43, 0])
    return centre_world - A_C


# ----------------------------------------------------------------------------- bike along the road


def ride_s(t):
    """arc length along ROAD: frozen in the painting, rides up and stops beside her, then the ride"""
    if t <= TL.T_APP0:
        return S_APP
    if t <= TL.T_BOY_ARRIVE:
        u = (t - TL.T_APP0) / (TL.T_BOY_ARRIVE - TL.T_APP0)
        return S_APP + (S_STOP - S_APP) * TL.smoother(u)
    if t <= TL.T_RIDE:
        return S_STOP
    u = t - TL.T_RIDE
    acc = 1.6
    tacc = V_RIDE / acc * 1.5
    if u < tacc:
        # smooth start: s = V*(u - tacc/pi*sin(pi u / tacc))/2 style ease
        return S_STOP + V_RIDE * (u - tacc / np.pi * np.sin(np.pi * u / tacc)) * 0.5
    return S_STOP + V_RIDE * tacc * 0.5 + V_RIDE * (u - tacc)


def bike_state(t):
    """root Xform of bike, wheel angle, crank angle, steer, lean"""
    s = ride_s(t)
    p, tng = W.road_point(s)
    yaw_r = np.arctan2(tng[0], tng[1])
    # curvature for lean / steer
    p2, t2 = W.road_point(s + 1.5)
    yaw2 = np.arctan2(t2[0], t2[1])
    dyaw = (yaw2 - yaw_r + np.pi) % (2 * np.pi) - np.pi
    kappa = dyaw / 1.5
    # offset from road centre toward +z side early on (resting spot), merging to centre-left lane
    side = np.array([-tng[1], tng[0]])  # normal pointing to the bike's left
    off = 0.45
    xz = p + side * off
    v = min(V_RIDE, abs(ride_s(t + 0.02) - ride_s(t - 0.02)) / 0.04)
    lean_r = np.clip(-np.arctan(v * v * kappa / 9.81), -0.25, 0.25)
    rest_lean = 0.07 * (1 - TL.smooth((t - TL.T_RIDE) / 0.6))
    lean = lean_r + rest_lean
    steer = np.clip(np.arctan(1.12 * kappa), -0.4, 0.4) * TL.smooth((t - TL.T_RIDE) / 0.6) + \
        0.10 * (1 - TL.smooth((t - TL.T_RIDE) / 0.6))
    q = vx.q_mul(vx.q_axis((0, 1, 0), yaw_r), vx.q_axis((0, 0, 1), lean))
    root = R.Xform(q, np.array([xz[0], W.GROUND_Y - 0.0, xz[1]]))
    dist = s - S_STOP
    wheel = dist / BK.R_WHEEL
    crank = wheel / 2.44 + 0.9
    return root, wheel, crank, steer, v


# ----------------------------------------------------------------------------- the boy
def boy_pose(brig, t, root_bike, crank):
    waiting = TL.T_BOY_ARRIVE - 0.25 < t < TL.T_RIDE
    if not waiting:
        bob = 0.008 * np.sin(crank * 2)
        pose, root = PS.rider_pose(brig, root_bike, crank, lean=0.22, head_turn=0.0, bob=bob)
        # glance back at her now and then
        g = 0.35 * TL.smooth((t - TL.bar(7, 2)) / 0.5) * (1 - TL.smooth((t - TL.bar(8, 0)) / 0.5))
        g += 0.30 * TL.smooth((t - TL.bar(9, 2)) / 0.5) * (1 - TL.smooth((t - TL.bar(10, 0)) / 0.5))
        pose['head'] = vx.q_mul(vx.q_axis((0, 1, 0), g), pose['head'])
        return pose, root
    # waiting: seated, left foot planted on the ground, right foot on the raised pedal, looking at the doorway
    pose, root = PS.rider_pose(brig, root_bike, crank, lean=0.12)
    fd = TL.smooth((t - (TL.T_BOY_ARRIVE - 0.25)) / 0.35) * (1 - TL.smooth((t - (TL.T_RIDE - 0.1)) / 0.3))
    pedal = PS.pedal_world(root_bike, crank, 'L') + vx.q_rot(root_bike.q, [0, 0.055, -0.02])
    foot_ground = root_bike.apply(np.array([0.30, 0.03, -0.05])) + np.array([0, 0.06, 0])
    pole = root_bike.apply(np.array([0.5, 0.9, 0.5]))
    PS.solve_limb(brig, pose, root, 'legL', pedal + (foot_ground - pedal) * fd, pole,
                  end_q_world=root_bike.q)
    look = 1.15 * TL.smooth((t - (TL.T_MORPH + 1.6)) / 0.8)  # turns his head toward her (world +z)
    pose['head'] = vx.q_mul(vx.q_axis((0, 1, 0), -look * 0.9), R.q_euler(rx=-0.08))
    pose['chest'] = vx.q_mul(vx.q_axis((0, 1, 0), -look * 0.25), pose.get('chest', vx.QID))
    # bell: left thumb flick at T_BELL (hand lifts slightly)
    bell = np.exp(-((t - TL.T_BELL) / 0.12) ** 2) + 0.8 * np.exp(-((t - TL.T_BELL - 0.33) / 0.12) ** 2)
    if bell > 0.01:
        gw = root_bike.apply(BK.GRIP_L + np.array([-0.05, 0.03 * bell, 0.0]))
        PS.solve_limb(brig, pose, root, 'armL', gw, root_bike.apply(np.array([0.45, 0.9, -0.2])),
                      end_q_world=vx.q_mul(root_bike.q, vx.q_axis((1, 0, 0), 1.25 + 0.5 * bell)))
    return pose, root


# ----------------------------------------------------------------------------- the girl
GIRL_ISLAND = IS.GIRL_POS.copy()


WALK_ARRIVE = TL.T_CROSS_GIRL + 1.55  # she stops beside the carrier (then turns in place before sitting)
WALK_RAMP = (0.85, 0.85)               # seconds to reach walking pace / to come to rest
WALK_CYCLES = 2                        # full stride cycles over the whole walk (legs end neutral)
_WALK = {}


def _walk_path():
    """Smooth walking path, world xz: her island spot -> through the doorway -> beside the carrier.
    x(z) is a smootherstep in two pieces, so the heading is exactly -z where she starts, where she passes the
    doorway and where she stops, and heading + curvature are continuous everywhere.
    (Before: a 3-point polyline with per-segment timing -> yaw snaps of 12/10/19 deg at f345/f372/f392 and a
    one-frame 1.0 -> 3.4 m/s lunge at f372-373 that jolted the dupatta.)"""
    if 'P' in _WALK:
        return _WALK
    p_isl = GIRL_ISLAND + T_START  # world coords of her island spot
    rb = bike_state(TL.T_RIDE - 0.05)[0]
    stand = rb.apply(np.array([0.52, 0.0, -0.56]))
    door = np.array([-0.30, 0.0, 0.0])

    def s5(u):
        u = np.clip(u, 0.0, 1.0)
        return u * u * u * (u * (u * 6 - 15) + 10)
    z = np.linspace(p_isl[2], stand[2], 6001)
    x = np.where(z >= door[2],
                 p_isl[0] + (door[0] - p_isl[0]) * s5((p_isl[2] - z) / (p_isl[2] - door[2])),
                 door[0] + (stand[0] - door[0]) * s5((door[2] - z) / (door[2] - stand[2])))
    P = np.stack([x, np.full_like(z, IS.FLOOR_Y), z], 1)
    s = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
    tg = np.gradient(P, axis=0)
    yaw = np.unwrap(np.arctan2(tg[:, 0], tg[:, 2]))
    T = WALK_ARRIVE - TL.T_STEP
    vc = s[-1] / (T - 0.5 * WALK_RAMP[0] - 0.5 * WALK_RAMP[1])
    stand[1] = IS.FLOOR_Y
    _WALK.update(P=P, s=s, yaw=yaw, L=float(s[-1]), vc=float(vc), T=T, p0=p_isl, p1=stand)
    return _WALK


def girl_walk(t):
    """(root position in WORLD coords, yaw, distance walked / total, speed) -- one continuous walk with
    smoothstep speed ramps (continuous velocity and acceleration) and a steady pace in between."""
    W_ = _walk_path()
    L, vc, T = W_['L'], W_['vc'], W_['T']
    ta, td = WALK_RAMP
    x = t - TL.T_STEP
    if x <= 0.0:
        return W_['p0'].copy(), np.pi, 0.0, 0.0
    if x >= T:
        return W_['p1'].copy(), np.pi, 1.0, 0.0
    if x < ta:
        u = x / ta
        s, v = vc * ta * (u ** 3 - 0.5 * u ** 4), vc * (3 * u * u - 2 * u ** 3)
    elif x > T - td:
        u = (T - x) / td
        s, v = L - vc * td * (u ** 3 - 0.5 * u ** 4), vc * (3 * u * u - 2 * u ** 3)
    else:
        s, v = vc * ta * 0.5 + vc * (x - ta), vc
    p = np.array([np.interp(s, W_['s'], W_['P'][:, i]) for i in range(3)])
    yaw = float(np.interp(s, W_['s'], W_['yaw']))
    return p, yaw, s / L, v / vc


def girl_track(t):
    """root position in WORLD coords and yaw while she walks (her island spot before, the carrier spot after)"""
    p, yaw, _, _ = girl_walk(t)
    return p, yaw


def walk_legs(pose, phase, amp):
    pose['thighL'] = R.q_euler(rx=-amp * np.sin(phase))
    pose['thighR'] = R.q_euler(rx=amp * np.sin(phase))
    pose['shinL'] = R.q_euler(rx=max(0.0, amp * 1.3 * np.sin(phase + 1.3)))
    pose['shinR'] = R.q_euler(rx=max(0.0, -amp * 1.3 * np.sin(phase + 1.3)))
    # arm swing around the standing arm pose (rx -0.05), so amp -> 0 lands exactly on it
    pose['uarmL'] = vx.q_mul(R.q_euler(rz=0.09), R.q_euler(rx=-0.05 + amp * 0.6 * np.sin(phase)))
    pose['uarmR'] = vx.q_mul(R.q_euler(rz=-0.09), R.q_euler(rx=-0.05 - amp * 0.6 * np.sin(phase)))
    pose['skirtF'] = R.q_euler(rx=-0.35 * amp * abs(np.sin(phase)))
    pose['skirtB'] = R.q_euler(rx=0.25 * amp * abs(np.sin(phase)))


def girl_pose(grig, t, bike=None, boy=None):
    """full pose + root in WORLD coordinates (island positions are + T_START)"""
    pose = {}
    breathe = np.sin(2 * np.pi * t / (TL.BEAT * 4)) * 0.012
    pose['chest'] = R.q_euler(rx=breathe)
    pose['braid'] = R.q_euler(rx=0.05 * np.sin(t * 1.7), rz=0.04 * np.sin(t * 1.1))
    pose['uarmL'] = R.q_euler(rz=0.09, rx=-0.05)
    pose['uarmR'] = R.q_euler(rz=-0.09, rx=-0.05)
    if t >= TL.T_SIT[0] and bike is not None:
        root_bike = bike
        sit_u = TL.smoother((t - TL.T_SIT[0]) / (TL.T_SIT[1] - TL.T_SIT[0]))
        hand = None
        if boy is not None:
            hand = boy['chest'].apply(np.array([0.0, 1.10, -0.11]))
        pose_s, root_s = PS.sidesaddle_pose(grig, root_bike, sway=np.sin(t * 2.1) * 0.6, look=0.25,
                                            hand_on_boy=hand)
        if sit_u >= 1.0:
            # during the ride: dupatta-holding left hand, gentle head motion, looks at the boy now and then
            h = 0.25 + 0.45 * TL.smooth((t - TL.bar(8, 2)) / 0.6) * (1 - TL.smooth((t - TL.bar(9, 1)) / 0.6))
            pose_s['head'] = vx.q_mul(vx.q_axis((0, 1, 0), -h), R.q_euler(rx=-0.05 + 0.03 * np.sin(t * 1.3)))
            return pose_s, root_s
        # transition: standing beside the carrier (facing +z) -> seated
        p_stand, _ = girl_track(TL.T_SIT[0])
        yaw_stand = 0.0  # facing +z (toward the doorway) before sitting
        root_a = R.Xform(vx.q_axis((0, 1, 0), yaw_stand), p_stand)
        # blend root transforms
        q = vx.q_slerp(root_a.q, root_s.q, sit_u)
        tt = root_a.t + (root_s.t - root_a.t) * sit_u
        tt[1] += 0.10 * np.sin(np.pi * sit_u)  # little hop onto the carrier
        out = {}
        for k in set(list(pose_s.keys()) + list(pose.keys())):
            a = pose.get(k, vx.QID)
            b = pose_s.get(k, vx.QID)
            out[k] = vx.q_slerp(a, b, sit_u)
        return out, R.Xform(q, tt)
    p, yaw, walk_u, walk_v = girl_walk(t)
    # turn toward +z before sitting (starts from the walk's final heading, -z, at zero turn rate)
    if t > WALK_ARRIVE:
        u = TL.smooth((t - (TL.T_CROSS_GIRL + 1.55)) / (TL.T_SIT[0] - TL.T_CROSS_GIRL - 1.55))
        yaw = np.pi * (1 - u)
    look = 0.0
    if TL.T_TURN - 0.6 < t < TL.T_REACH:
        u = TL.smooth((t - (TL.T_TURN - 0.6)) / 0.9)
        look = 0.55 * u * (1 - TL.smooth((t - (TL.T_REACH - 0.6)) / 0.6))
    if t > TL.T_BELL - 0.2:
        look = -0.4 * TL.smooth((t - TL.T_BELL + 0.2) / 0.4)  # she looks at him when the bell rings
    pose['head'] = vx.q_mul(R.q_euler(ry=look), R.q_euler(rx=-0.04 + 0.02 * np.sin(t * 0.9)))
    root = R.Xform(vx.q_axis((0, 1, 0), yaw), p)
    walking = TL.T_STEP < t < WALK_ARRIVE
    if walking:
        # strides follow the distance walked (no foot skating through the speed ramps); stride size follows the pace
        phase = walk_u * WALK_CYCLES * 2 * np.pi
        k = np.sqrt(np.clip(walk_v, 0.0, 1.0))
        walk_legs(pose, phase, 0.34 * k)
        root = R.Xform(root.q, root.t + np.array([0, 0.012 * k * abs(np.sin(phase)), 0]))
    # reach & touch
    if TL.T_REACH - 0.2 < t < TL.T_STEP + 0.7:
        G = grig.fk(pose, root)
        rest_hand = G['handR'].apply(grig.joints['handR'].pivot)
        u = TL.smooth((t - (TL.T_REACH - 0.2)) / (TL.T_TOUCH - TL.T_REACH + 0.2))
        touch = np.array([-0.12, 1.30, IS.CANVAS_C[2] + 0.035]) + T_START
        tgt = rest_hand + (touch - rest_hand) * u
        if t > TL.T_STEP:
            k = TL.smooth((t - TL.T_STEP) / 0.7)
            tgt = tgt + (rest_hand - tgt) * k
        PS.solve_limb(grig, pose, root, 'armR', tgt, root.apply(np.array([-0.6, 0.9, -0.3])))
    return pose, root


# ----------------------------------------------------------------------------- cameras
def island_keys():
    K = CAM.Key
    return [
        K(0.0, (-6.9, 4.6, 8.2), (0.05, 0.55, 0.0), fov=36.0, hold=True),
        K(0.40, (-6.9, 4.6, 8.2), (0.05, 0.55, 0.0), fov=36.0),
        K(TL.bar(2, 0), (-4.8, 3.2, 5.8), (0.05, 0.85, -0.05), fov=35.0),
        K(TL.bar(2, 3), (-2.7, 2.0, 3.0), (0.1, 1.1, 0.0), fov=34.0),
        K(TL.bar(3, 1), (-2.35, 1.40, 1.05), (-0.32, 1.00, 0.32), fov=38.0, ap=0.010),
        K(TL.bar(3, 2.25), (-2.25, 1.38, 0.30), (-0.32, 1.02, 0.42), fov=37.0, ap=0.010),
        # orbit behind her (radius ~2 m around GIRL_POS) to the painter's-eye side
        K(7.85, (-1.84, 1.45, 1.88), (-0.25, 1.05, 0.15), fov=39.0, ap=0.007),
        K(TL.bar(4, 0) + 0.2, (-0.01, 1.55, 2.37), (-0.05, 1.08, -0.30), fov=42.0, ap=0.004),
        K(TL.T_MORPH, C0, C0_TGT, fov=C0_FOV, ap=0.0),
        K(TL.T_CROSS_CAM, (0.24, 1.42, -0.55), (0.05, 1.15, -4.0), fov=48.0),
    ]


def world_keys():
    """world-space keys from the camera crossing until just before the exit (riders pull away)"""
    K = CAM.Key
    TS = T_START
    k0 = island_keys()[-1]
    keys = [K(k0.t, k0.pos + TS, k0.tgt + TS, fov=k0.fov)]
    rb = bike_state(TL.T_RIDE - 0.05)[0]
    car = rb.apply(np.array([0.0, 0.9, -0.40]))
    keys += [
        K(TL.T_CROSS_CAM + 0.6, (0.25, 1.40, -0.45), (-0.2, 1.05, -2.6), fov=46.0),
        K(TL.bar(5, 3.0), (0.95, 1.34, -0.50), car + np.array([0.0, 0.05, -0.2]), fov=44.0, ap=0.006),
        K(TL.T_BELL, (1.25, 1.28, -0.62), car + np.array([-0.15, 0.0, -0.1]), fov=42.0, ap=0.008),
    ]
    bell = keys[-1]

    # ride: camera = smoothed bike heading frame (x = bike's left, z = forward) + spline offset
    def heading(t):
        acc = np.zeros(2)
        for dt in np.linspace(-0.6, 0.6, 13):
            r = bike_state(t + dt)[0]
            fz = vx.q_rot(r.q, [0, 0, 1])
            acc += np.array([fz[0], fz[2]]) * np.exp(-(dt / 0.35) ** 2)
        return np.arctan2(acc[0], acc[1])

    def to_rel(t, x):
        """world point -> smoothed bike heading frame (x = bike's left, y up from the bike origin, z = forward)"""
        r = bike_state(t)[0]
        yaw = heading(t)
        d = np.asarray(x, float) - r.t
        return np.array([d[0] * np.cos(yaw) - d[2] * np.sin(yaw), d[1], d[0] * np.sin(yaw) + d[2] * np.cos(yaw)])

    OK = CAM.Key
    # sit -> ride: one continuous orbit from the bell key (behind-left) to the riding side view. The world-side
    # doorway stands ~2.6 m to the bike's left, between those two places, so the orbit passes inside it
    # (left offset <= 2.15 m while level with the frame) and only widens once the camera is clear of it.
    # (Before: the ride path started on the far side 0.1 s after the sit key -> a 3 m whip at f452-455.)
    tb0 = TL.T_BELL
    rel = CAM.Path([
        OK(tb0, to_rel(tb0, bell.pos), to_rel(tb0, bell.tgt), fov=42.0, ap=0.008),
        OK(tb0 + 1.05, (2.08, 1.30, -1.30), (-0.05, 1.05, -0.30), fov=47.5, ap=0.008),
        OK(tb0 + 1.75, (2.05, 1.30, -0.30), (0.0, 1.05, -0.30), fov=48.0, ap=0.008),
        OK(tb0 + 2.35, (2.75, 1.24, 0.60), (0.0, 0.98, -0.28), fov=45.0, ap=0.008),
        OK(TL.bar(7, 2.0), (3.4, 1.24, 1.0), (0.0, 0.98, 0.0), fov=41.0, ap=0.007),
        OK(TL.bar(8, 0.5), (3.2, 1.22, 2.3), (0.0, 1.00, -0.1), fov=42.0, ap=0.007),
        OK(TL.bar(8, 3.5), (4.4, 1.65, 4.0), (0.0, 0.90, -0.15), fov=38.0, ap=0.004),
        OK(TL.bar(9, 2.5), (2.9, 2.3, 1.2), (0.0, 0.95, -0.1), fov=42.0, ap=0.006),
        OK(TL.bar(10, 0.5), (1.4, 3.6, -2.2), (0.0, 0.90, 0.15), fov=44.0, ap=0.004),
        OK(TL.bar(10, 2.5), (0.2, 1.90, -3.3), (0.0, 1.05, 1.6), fov=42.0, ap=0.004),
    ])
    t_a0 = TL.T_SIT[1] - 0.3  # origin of the original 0.1 s ride-sample grid: every later sample time is kept
    t_b = TL.bar(10, 2.5)
    grid = np.arange(t_a0 + 0.1, t_b + 1e-6, 0.1)
    pre = (t_a0 + 0.1) - 0.1 * np.arange(1, 40)
    pre = np.sort(pre[pre > tb0 + 0.05])
    for t in np.concatenate([pre, grid]):
        v = rel.eval(t)
        r = bike_state(t)[0]
        yaw = heading(t)
        q = vx.q_axis((0, 1, 0), yaw)
        p = r.t + vx.q_rot(q, v[0:3])
        g = r.t + vx.q_rot(q, v[3:6])
        keys.append(K(t, p, g, fov=v[6], ap=v[7]))
    # decelerate and drift backward: riders pull away into the sunset
    r = bike_state(t_b)[0]
    fz = vx.q_rot(vx.q_axis((0, 1, 0), heading(t_b)), [0, 0, 1])
    p_last = keys[-1].pos
    keys.append(K(TL.T_EXIT, p_last + fz * 2.2, p_last + fz * 8.0 + np.array([0, -0.5, 0]), fov=42.0))
    keys.append(K(TL.T_EXIT + 0.6, p_last + fz * 1.6, p_last + fz * 9.0 + np.array([0, -0.5, 0]), fov=43.0))
    return keys


_RIDE = None


def ride_cam():
    global _RIDE
    if _RIDE is None:
        _RIDE = CAM.Path(world_keys())
    return _RIDE


def exit_keys(MEND):
    """island-space keys after the camera backs out through the exit portal (converted later with MEND)"""
    K = CAM.Key
    return [
        K(TL.bar(11, 2.0), (0.10, 1.32, 1.30), (0.0, 1.0, -0.55), fov=46.0),
        K(TL.bar(12, 0.0), (-0.9, 1.6, 2.9), (0.0, 1.0, -0.4), fov=40.0),
        K(TL.bar(12, 2.0), (-3.6, 2.9, 5.2), (0.05, 0.7, -0.1), fov=37.0),
        K(TL.DUR - 0.42, (-6.9, 4.6, 8.2), (0.05, 0.55, 0.0), fov=36.0, hold=True),
        K(TL.DUR, (-6.9, 4.6, 8.2), (0.05, 0.55, 0.0), fov=36.0, hold=True),
    ]


class GlobalCam:
    """one C1 path in world coordinates; island segments are mapped with T_START (entry) / MEND (exit)"""

    def __init__(self):
        self.MEND = m_end()
        keys = []
        for k in island_keys()[:-1]:
            keys.append(CAM.Key(k.t, k.pos + T_START, k.tgt + T_START, fov=k.fov, ap=k.ap, focus=k.focus,
                                hold=k.hold))
        keys += world_keys()
        for k in exit_keys(self.MEND):
            keys.append(CAM.Key(k.t, k.pos + self.MEND, k.tgt + self.MEND, fov=k.fov, ap=k.ap, focus=k.focus,
                                hold=k.hold))
        self.path = CAM.Path(keys)
        # crossing times: entry plane z_world = 0 (A_C z + T_START z); exit plane z = A_C z + MEND z
        ts = np.linspace(TL.T_MORPH, TL.bar(6, 0), 4000)
        zs = np.array([self.path.eval(t)[2] for t in ts])
        k = np.nonzero((zs[:-1] >= 0.0) & (zs[1:] < 0.0))[0]
        self.t_in = float(ts[k[0] + 1]) if len(k) else TL.T_CROSS_CAM
        ze = A_C[2] + self.MEND[2]
        ts = np.linspace(TL.bar(10, 3), TL.bar(11, 3), 4000)
        zs = np.array([self.path.eval(t)[2] for t in ts])
        k = np.nonzero((zs[:-1] <= ze) & (zs[1:] > ze))[0]
        self.t_out = float(ts[k[0] + 1]) if len(k) else TL.T_EXIT + 0.3

    def space_at(self, t):
        return 0 if (t < self.t_in or t >= self.t_out) else 1

    def offset(self, space_t):
        return T_START if space_t < self.t_in else self.MEND

    def pose(self, t, space=None, ref_t=None):
        """pose at t, expressed in `space` (default: space at ref_t or t)"""
        rt = t if ref_t is None else ref_t
        sp = self.space_at(rt) if space is None else space
        pos, q, fov, ap, foc = self.path.pose(t)
        if sp == 0:
            pos = pos - (T_START if rt < (self.t_in + self.t_out) / 2 else self.MEND)
        return sp, pos, q, fov, ap, foc
