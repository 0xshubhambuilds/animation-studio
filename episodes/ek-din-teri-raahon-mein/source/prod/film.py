"""Ek Din Teri Raahon Mein -- scene generation for every frame.

  python film.py setup              build assets, choreography, world, painting captures, cloth (cached)
  python film.py frames A B OUTDIR  write scene files for frames A..B
"""
import os
import pickle
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import bicycle as BK
import build as BD
import characters as CH
import cloth as CL
import dupatta as DP
import island as IS
import poses as PS
import rig as R
import shots as SH
import timeline as TL
import vx
import world as W
import world_assets as WA

WORK = os.environ.get('EK_WORK', '/projects/sandbox/.scratch/ek')
CACHE = WORK + '/cache.pkl'
VOX = '/projects/sandbox/.scratch/vox/target/release/vox'
PW, PH = 100, 180  # painting tiles


EXPO_ISL = 0.15  # grade exposure (EV) when the camera is on the island
EXPO_WLD = 0.62  # ... and inside the painted world
EXPO_HALF = 0.8  # s: half-width of the smoothstep ramp centred on each camera portal crossing


def island_env(exposure=EXPO_ISL):
    return vx.env(sun_dir=(0.70, 0.20, 0.68), sun_rgb=(6.2, 3.9, 2.1), sun_ang=0.045, zenith='#25306d',
                  horizon='#ff9c72', ground='#f0a58f', glow=(1.5, 0.62, 0.24), haze='#f6b39a', haze_dens=0.0035,
                  haze_falloff=0.02, haze_h0=-30.0, cloud=(0.42, 0.0022, 1.0, 1100.0), exposure=exposure)


def world_env(exposure=EXPO_WLD):
    return vx.env(sun_dir=(0.12, 0.075, -1.0), sun_rgb=(6.6, 4.0, 2.0), sun_ang=0.04, zenith='#2f3b80',
                  horizon='#ffa577', ground='#6a5862', glow=(1.6, 0.66, 0.24), haze='#f2ae90', haze_dens=0.005,
                  haze_falloff=0.03, haze_h0=-5.0, cloud=(0.40, 0.0025, 1.0, 1000.0), exposure=exposure, sky_scale=1.12)


def exposure_at(gc, t):
    """grade exposure for the frame at t. The renderer grades with the camera space's exposure, so a hard switch
    at the portal crossing made a one-frame brightness step (+21% at the entry, -15% at the exit). Ramp instead."""
    a = float(TL.smooth((t - gc.t_in + EXPO_HALF) / (2 * EXPO_HALF)))
    b = float(TL.smooth((t - gc.t_out + EXPO_HALF) / (2 * EXPO_HALF)))
    w = a - b
    if w <= 0.0:
        return EXPO_ISL
    if w >= 1.0:
        return EXPO_WLD
    return EXPO_ISL + (EXPO_WLD - EXPO_ISL) * w


# ----------------------------------------------------------------------------- painting tile schedule
def tile_grid():
    jj, ii = np.mgrid[0:PH, 0:PW]
    tw = IS.CANVAS_W / PW
    th = IS.CANVAS_H / PH
    cx = SH.A_C[0] - IS.CANVAS_W / 2 + (ii + 0.5) * tw
    cy = SH.A_C[1] + IS.CANVAS_H / 2 - (jj + 0.5) * th
    return ii, jj, cx, cy, tw, th


def tile_schedule():
    ii, jj, cx, cy, tw, th = tile_grid()
    touch = np.array([-0.12, 1.30])
    d = np.sqrt((cx - touch[0]) ** 2 + (cy - touch[1]) ** 2)
    rng = np.random.default_rng(91)
    start = TL.T_MORPH + 0.05 + 0.95 * (d / d.max()) ** 0.9 + rng.random(d.shape) * 0.06
    dur = 0.42
    return start, start + dur


def build_boy_bike_models(S, add_model, morph, M):
    """boy + bike part models with morph appear times from their frozen painted pose"""
    rng = np.random.default_rng(5)
    t = TL.T_APP0 - 0.01
    root_b, wheel, crank, steer, v = SH.bike_state(t)
    xfs = PS.bike_xfs(root_b, wheel, crank, steer)
    bpose, broot = SH.boy_pose(S['brig'], t, root_b, crank)
    Gb = S['brig'].fk(bpose, broot)
    S['boy_ids'] = []
    for p in S['boy']:
        g = Gb[p['joint']]
        idx = np.argwhere(p['mats'] > 0)
        pts = (vx.q_to_mat(g.q) @ (p['lo'] + (idx + 0.5) * CH.VS).T).T + g.t
        app = morph.appear(pts, rng, morph.t_out, morph.t_cap)
        A = np.zeros(p['mats'].shape, np.uint16)
        A[tuple(idx.T)] = np.clip(np.round(app * 1000), 0, 65534).astype(np.uint16)
        S['boy_ids'].append(add_model(vx.Model(p['mats'], A, name='boy_' + p['name'],
                                                org=np.round(p['lo'] / CH.VS).astype(int))))
    S['bike_ids'] = {}
    for nm, (part, piv) in S['bparts'].items():
        g = xfs[nm]
        idx = np.argwhere(part.mats > 0)
        pts = (vx.q_to_mat(g.q) @ (part.lo + (idx + 0.5) * BK.VS).T).T + g.t
        app = morph.appear(pts, rng, morph.t_out, morph.t_cap)
        A = np.zeros(part.mats.shape, np.uint16)
        A[tuple(idx.T)] = np.clip(np.round(app * 1000), 0, 65534).astype(np.uint16)
        S['bike_ids'][nm] = add_model(vx.Model(part.mats, A, name=nm, org=np.round(part.lo / BK.VS).astype(int)))


def setup():
    t0 = time.time()
    os.makedirs(WORK, exist_ok=True)
    M = vx.Materials()
    models = []

    def add_model(m):
        models.append(m)
        return len(models) - 1
    S = {}
    girl, grig, CP = CH.build_girl(M)
    boy, brig, _ = CH.build_boy(M)
    bparts, BP = BK.build(M)
    S.update(girl=girl, grig=grig, boy=boy, brig=brig, bparts=bparts, CP=CP, BP=BP)
    # ---------------- island
    static, elements, bulbs, wires, IP = IS.build_set(M)
    S['IP'] = IP
    clouds = []
    rngc = np.random.default_rng(21)
    variants = [IS.cloud_puff(IP, 100 + k) for k in range(4)]
    vids = [add_model(vx.Model(c.mats, name='cloud')) for c in variants]
    for k in range(16):
        a = rngc.uniform(0, 2 * np.pi)
        r = rngc.uniform(11, 34)
        pos = np.array([r * np.cos(a), rngc.uniform(-9.0, -4.5) - 0.12 * r, r * np.sin(a)])
        clouds.append((vids[k % 4], variants[k % 4].lo, pos, rngc.uniform(0, 2 * np.pi), rngc.uniform(0.6, 1.3)))
    S['clouds'] = clouds
    S['static_island'] = [(add_model(vx.Model(p.mats, name=p.name, org=np.round(p.lo / p.vs).astype(int))),
                           p.lo.copy(), p.vs) for p in static]
    windows = {'floor': (TL.T_FLOOR, 'radial'), 'parapet': (TL.T_PARAPET, 'rise'), 'rug': (TL.T_PROPS, 'sweep'),
               'pot1': (TL.T_PROPS, 'rise'), 'pot2': (TL.T_PROPS, 'rise'), 'pot3': (TL.T_PROPS, 'rise'),
               'tulsi': (TL.T_PROPS, 'rise'), 'pole1': (TL.T_PROPS, 'rise'), 'pole2': (TL.T_PROPS, 'rise'),
               'stool': (TL.T_PROPS, 'rise'), 'easel': (TL.T_EASEL, 'rise')}
    # un-build order: lights/props first, then easel, parapet, floor last (top-down within each)
    dep_win = {'pole1': (0.00, 0.45), 'pole2': (0.00, 0.45), 'pot1': (0.10, 0.55), 'pot2': (0.10, 0.55),
               'pot3': (0.10, 0.55), 'tulsi': (0.15, 0.6), 'stool': (0.15, 0.6), 'rug': (0.35, 0.75),
               'easel': (0.25, 0.75), 'parapet': (0.45, 0.85), 'floor': (0.60, 1.0)}
    S['built'] = []
    u0, u1 = TL.T_UNBUILD
    for k, (name, part) in enumerate(elements):
        (a, b), order = windows[name]
        bd = BD.Built(part.mats, part.lo, part.vs, a, b, order=order, seed=10 + k, centre=(0, 0, 0),
                      direction=(1, 0, 0.3), spawn=(0.7, 1.5), lateral=0.35)
        da, db = dep_win[name]
        bd.set_departure(u0 + (u1 - u0) * da, u0 + (u1 - u0) * db, seed=40 + k, wind=(0.35, 1.0, -0.5))
        S['built'].append((name, bd, add_model(bd.model(name))))
    # girl parts: built feet -> head at her island spot (world coords = island + T_START)
    pose0, root0 = SH.girl_pose(grig, 0.0)
    G0 = grig.fk(pose0, root0)
    ys = []
    for p in girl:
        g = G0[p['joint']]
        ii = np.argwhere(p['mats'] > 0)
        ys.append((vx.q_to_mat(g.q) @ (p['lo'] + (ii + 0.5) * CH.VS).T).T[:, 1] + g.t[1])
    ymin = min(y.min() for y in ys)
    ymax = max(y.max() for y in ys)
    S['girl_parts'] = []
    for k, p in enumerate(girl):
        g = G0[p['joint']]
        a, b = TL.T_GIRL
        fr = (ys[k].min() - ymin) / (ymax - ymin), (ys[k].max() - ymin) / (ymax - ymin)
        bd = BD.Built(p['mats'], p['lo'], CH.VS, a + (b - a) * fr[0], a + (b - a) * fr[1], order='rise',
                      seed=100 + k, spawn=(0.45, 0.9), lateral=0.3, model_q=g.q, model_t=g.t - SH.T_START)
        S['girl_parts'].append((p, bd, add_model(bd.model('girl_' + p['name']))))
    # string lights
    S['bulbs'] = bulbs
    rngb = np.random.default_rng(5)
    S['bulb_land'] = BD.q16(TL.T_PROPS[0] + (TL.T_PROPS[1] + 0.6 - TL.T_PROPS[0]) * np.linspace(0, 1, len(bulbs)))
    S['bulb_off'] = np.stack([rngb.uniform(-0.3, 0.3, len(bulbs)), rngb.uniform(1.0, 1.8, len(bulbs)),
                              rngb.uniform(-0.3, 0.3, len(bulbs))], 1)
    S['bulb_dep'] = BD.q16(u0 + 0.02 + np.linspace(0, 0.35, len(bulbs)))
    # ---------------- world with morph appear times
    start, arrive = tile_schedule()
    S['tile_start'] = start
    S['tile_arrive'] = arrive
    c0w = SH.C0 + SH.T_START
    morph = WA.Morph(c0w, SH.A_C + SH.T_START, SH.A_U, SH.A_V, arrive)
    morph.t_out = float(np.percentile(arrive, 60))
    morph.t_cap = float(arrive.max()) + 0.15
    WP, wstatic, trees = WA.build_world(M, add_model, morph)
    S['WP'] = WP
    S['world_static'] = wstatic
    S['trees'] = trees
    build_boy_bike_models(S, add_model, morph, M)
    # world-side doorway: frame + easel legs (no canvas back) at T_START
    easel = dict(elements)['easel']
    door = easel.mats.copy()
    keep = np.isin(door, [IP['frame'], IP['frame2']])
    door[~keep] = 0
    # two short feet so the frame stands on its own in the field
    X, Y, Z = np.meshgrid(*[easel.lo[i] + (np.arange(easel.mats.shape[i]) + 0.5) * easel.vs for i in range(3)],
                          indexing='ij')
    for sx in (-1, 1):
        foot = (np.abs(X - sx * 0.56) < 0.05) & (Y < 0.14) & (np.abs(Z - (SH.A_C[2] - 0.005)) < 0.16)
        door[foot] = IP['wood']
    S['door'] = (add_model(vx.Model(door, name='door', org=np.round(easel.lo / easel.vs).astype(int))),
                 easel.lo + SH.T_START, easel.vs)
    S['water'] = vx.boxes(WP['water'], (2 * W.LAKE_R[0] + 2, 0.02, 2 * W.LAKE_R[1] + 2), vx.QID,
                          (W.LAKE_C[0], W.WATER_Y, W.LAKE_C[1]), space=1, flags=vx.F_NOBEVEL)
    D = DP.Dupatta(lambda t: girl_G(S, t), M)
    S['DP'] = D.P
    M.save(WORK + '/materials.json')
    vx.write_models(WORK + '/models.bin', models)
    print('world + models written (%d models) %.1fs' % (len(models), time.time() - t0))
    # ---------------- cloth (needed by the exit capture)
    S['gc'] = SH.GlobalCam()
    S['dup_states'] = simulate_dupatta(S, D)
    # ---------------- painting capture (entry): window camera from C0w through the B-quad
    with open(CACHE, 'wb') as f:
        pickle.dump(S, f)
    cap = capture(S, c0w, SH.A_C + SH.T_START, t_scene=TL.T_CROSS_CAM + 0.3, name='entry')
    S['paint_entry'] = cap
    # ---------------- painting capture (exit): from the camera at T_REFORM[0] through the exit quad
    sp, pe, qe, fov, ap, foc = S['gc'].pose(TL.T_REFORM[1], space=0)
    MEND = S['gc'].MEND
    S['eye_exit_island'] = pe
    capx = capture(S, pe + MEND, SH.A_C + MEND, t_scene=TL.T_REFORM[1] - 0.05, name='exit', with_girl=True)
    S['paint_exit'] = capx
    # painted materials (shared palette) for both paintings
    add_paint_materials(S, M)
    rng = np.random.default_rng(77)
    ii, jj, cx, cy, tw, th = tile_grid()
    n = PW * PH
    key = (jj / PH) * 1.0 + (ii / PW) * 0.35 + rng.random((PH, PW)) * 0.05
    rank = np.argsort(np.argsort(key.reshape(-1))) / (n - 1)
    a, b = TL.T_PAINT
    S['paint_land'] = BD.q16(a + (b - a) * rank) + (rng.random(n) - 0.5) * 0.01
    S['paint_off'] = np.stack([rng.uniform(-0.25, 0.25, n), rng.uniform(0.15, 0.5, n), rng.uniform(0.35, 0.8, n)], 1)
    S['paint_spin'] = rng.normal(size=(n, 3))
    u0, u1 = TL.T_UNBUILD
    dkey = -cy.reshape(-1) + rng.random(n) * 0.2
    drank = np.argsort(np.argsort(dkey)) / (n - 1)
    S['paint_dep'] = BD.q16(u0 + (u1 - u0) * (0.25 + 0.45 * drank)) + (rng.random(n) - 0.5) * 0.01
    M.save(WORK + '/materials.json')
    with open(CACHE, 'wb') as f:
        pickle.dump(S, f)
    print('setup done in %.1fs, %d models, %d materials' % (time.time() - t0, len(models), len(M.items)))


def capture(S, eye, quad_c, t_scene, name, with_girl=False):
    """render the world through a window (quad) from `eye`; returns hdr colours (PH,PW,3) + hit positions"""
    d = WORK + '/cap_' + name
    os.makedirs(d, exist_ok=True)
    fi = 0
    insts, bxs, lights = world_records(S, t_scene, 0.0, portal_view=False)
    if with_girl:
        G = girl_G(S, t_scene)
        for p, bd, mid in S['girl_parts']:
            g = G[p['joint']]
            insts.append(vx.inst(mid, (g.q, g.apply(p['lo']), CH.VS), space=1))
        if 'dup_states' in S:
            bxs += dupatta_records(S, t_scene, 0.0)
    cam = dict(space=1, p0=eye, q0=vx.look_at(eye, quad_c), p1=eye, q1=vx.look_at(eye, quad_c), fovy=40.0)
    vx.write_frame(d + '/f00000.bin', t_scene, 0.0, cam, [island_env(), world_env()], insts, bxs, lights)
    win = ','.join('%.6f' % v for v in list(eye) + list(quad_c) + list(SH.A_U) + list(SH.A_V))
    subprocess.run([VOX, '--models', WORK + '/models.bin', '--mats', WORK + '/materials.json', '--frames', d,
                    '--out', d, '--from', '0', '--to', '0', '--spp', '64', '--w', str(PW * 4), '--h', str(PH * 4),
                    '--window', win, '--rawhdr', '--bloom', '0'], check=True, capture_output=True)
    subprocess.run([VOX, '--models', WORK + '/models.bin', '--mats', WORK + '/materials.json', '--frames', d,
                    '--out', d + '/pos', '--from', '0', '--to', '0', '--spp', '1', '--w', str(PW), '--h', str(PH),
                    '--window', win, '--aovpos', '--nodenoise'], check=True, capture_output=True)
    hdr = np.fromfile(d + '/f00000.f32', np.float32).reshape(PH * 4, PW * 4, 3)
    hdr = hdr.reshape(PH, 4, PW, 4, 3).mean(axis=(1, 3))
    pos = np.fromfile(d + '/pos/f00000.pos', np.float32).reshape(PH, PW, 4)
    return dict(hdr=hdr, pos=pos, eye=np.asarray(eye, float), quad_c=np.asarray(quad_c, float))


def add_paint_materials(S, M):
    """painterly quantisation (log space) shared by both paintings -> unlit emissive materials"""
    cols = np.concatenate([S['paint_entry']['hdr'].reshape(-1, 3), S['paint_exit']['hdr'].reshape(-1, 3)])
    lg = np.log1p(np.maximum(cols, 0) * 4.0)
    q = np.round(lg / 0.06) * 0.06
    keys, inv = np.unique(np.round(q, 3), axis=0, return_inverse=True)
    pal = np.expm1(keys) / 4.0
    ids = np.array([M.add('paint_%d' % i, (0, 0, 0), kind=1, emit=tuple(float(x) for x in c), jitter=0.0,
                          bevel=0.05) for i, c in enumerate(pal)], np.uint32)
    n = PH * PW
    inv = inv.reshape(-1)
    S['paint_entry']['mat'] = ids[inv[:n]]
    S['paint_exit']['mat'] = ids[inv[n:]]
    print('painting palette', len(pal))


# ----------------------------------------------------------------------------- characters per time
def girl_G(S, t):
    rb, wheel, crank, steer, v = SH.bike_state(t)
    bpose, broot = SH.boy_pose(S['brig'], t, rb, crank)
    Gb = S['brig'].fk(bpose, broot)
    pose, root = SH.girl_pose(S['grig'], t, bike=rb, boy=Gb)
    return S['grig'].fk(pose, root)


def wind_at(t):
    def f(x):
        if t < SH_cross_time():
            ramp = TL.smooth((t - TL.T_WIND + 0.3) / 0.8)
            gust = 0.55 + 0.30 * np.sin(t * 1.9) + 0.18 * np.sin(t * 4.7 + 1.0)
            base = np.array([0.9, 0.35, 3.0]) * gust * (0.25 + 0.75 * ramp)
        else:
            base = np.array([0.6, 0.15, 1.2]) * (0.7 + 0.3 * np.sin(t * 1.3))
        turb = np.stack([np.sin(x[:, 1] * 7 + t * 5.1) * 0.8, np.sin(x[:, 0] * 6 + t * 4.0) * 0.5,
                         np.sin(x[:, 2] * 5 + x[:, 1] * 3 + t * 6.3) * 0.8], 1) * 0.8
        return base[None, :] + turb
    return f


def SH_cross_time():
    return TL.T_CROSS_GIRL


def simulate_dupatta(S, D):
    t_start = TL.T_DUPATTA[0] - 0.6
    t_end = TL.T_REFORM[1] + 0.2
    sub = 8
    dt = 1.0 / (TL.FPS * sub)
    G = girl_G(S, t_start)
    for k in range(int(1.5 / dt)):
        D.c.step(dt, D.pidx, D.pins(G), D.spheres(G), lambda x: np.zeros_like(x), iters=6, damping=0.05)
    sample_ts = []
    for fi in range(TL.NF):
        tf = fi / TL.FPS
        if t_start <= tf <= t_end:
            sample_ts += [tf - TL.SHUTTER / 2, tf + TL.SHUTTER / 2]
    sample_ts = np.array(sorted(sample_ts))
    states = {}
    si = 0
    nsteps = int(np.ceil((t_end - t_start) / dt))
    extra_c = []
    for k in range(nsteps):
        t_new = t_start + (k + 1) * dt
        G = girl_G(S, t_new)
        C, Rr = D.spheres(G)
        if t_new > TL.T_BOY_ARRIVE - 0.5:
            rb, wheel, crank, steer, v = SH.bike_state(t_new)
            bpose, broot = SH.boy_pose(S['brig'], t_new, rb, crank)
            Gb = S['brig'].fk(bpose, broot)
            ex = [Gb['chest'].apply(np.array([0, 1.2, -0.02])), Gb['pelvis'].apply(np.array([0, 0.95, -0.02])),
                  rb.apply(np.array([0, BK.AXLE_Y, BK.REAR_Z])), rb.apply(np.array([0, BK.AXLE_Y + 0.2, BK.REAR_Z]))]
            C = np.concatenate([C, np.array(ex)])
            Rr = np.concatenate([Rr, np.array([0.17, 0.16, 0.30, 0.25])])
        prev = D.c.x.copy()
        D.c.step(dt, D.pidx, D.pins(G), (C, Rr), wind_at(t_new), iters=6)
        # ground plane
        D.c.x[:, 1] = np.maximum(D.c.x[:, 1], W.GROUND_Y + 0.02)
        while si < len(sample_ts) and sample_ts[si] <= t_new:
            a = (sample_ts[si] - (t_new - dt)) / dt
            states[round(sample_ts[si], 5)] = (prev + (D.c.x - prev) * a).astype(np.float32)
            si += 1
    return states


# ----------------------------------------------------------------------------- records
PLANE_ISL = (0.0, 0.0, 1.0, -SH.A_C[2])  # island keep z >= canvas plane
PLANE_WLD = (0.0, 0.0, -1.0, 0.0)        # world keep z <= 0 (B-plane at entry)


def world_records(S, t, sh, portal_view=True):
    """world-space instances + boxes (space 1) at time t"""
    ta, tb = t - sh / 2, t + sh / 2
    insts = []
    bxs = []
    for mid, lo, vs in S['world_static']:
        flags = vx.F_NOSHADOW if vs > W.VN + 1e-6 else 0
        insts.append(vx.inst(mid, (vx.QID, lo, vs), space=1, flags=flags))
    for mid, q, lo, vs in S['trees']:
        insts.append(vx.inst(mid, (q, lo, vs), space=1))
    mid, lo, vs = S['door']
    insts.append(vx.inst(mid, (vx.QID, lo, vs), space=1))
    bxs.append(S['water'])
    # bike + boy (motion-blurred: two states)
    st = []
    for tt in (ta, tb):
        rb, wheel, crank, steer, v = SH.bike_state(tt)
        xfs = PS.bike_xfs(rb, wheel, crank, steer)
        bpose, broot = SH.boy_pose(S['brig'], tt, rb, crank)
        st.append((xfs, S['brig'].fk(bpose, broot)))
    for nm, (part, piv) in S['bparts'].items():
        ga, gb = st[0][0][nm], st[1][0][nm]
        flags = vx.F_SLERP if nm.startswith('wheel') or nm == 'crank' else 0
        insts.append(vx.inst(S['bike_ids'][nm], (ga.q, ga.apply(part.lo), BK.VS), (gb.q, gb.apply(part.lo), BK.VS),
                             space=1, flags=flags))
    for p, mid in zip(S['boy'], S['boy_ids']):
        ga, gb = st[0][1][p['joint']], st[1][1][p['joint']]
        insts.append(vx.inst(mid, (ga.q, ga.apply(p['lo']), CH.VS), (gb.q, gb.apply(p['lo']), CH.VS), space=1))
    # gulmohar petals drifting down along the canopy stretch
    bxs += petals(S, t, sh)
    return insts, bxs, []


def petals(S, t, sh):
    rng = np.random.default_rng(12)
    n = 260
    trees = [(x, z) for (x, z, s, y) in WA.TREES_G]
    k = rng.integers(0, len(trees), n)
    base = np.array([trees[i] for i in k])
    off = rng.normal(0, 1.6, (n, 2))
    period = rng.uniform(3.5, 6.0, n)
    phase = rng.uniform(0, 1, n)
    out = []
    for tt in (t - sh / 2, t + sh / 2):
        u = ((tt / period) + phase) % 1.0
        y = 4.6 - u * 4.6
        x = base[:, 0] + off[:, 0] + 0.6 * np.sin(u * 6.0 + phase * 9) + u * 1.2
        z = base[:, 1] + off[:, 1] + 0.5 * np.cos(u * 5.0 + phase * 7)
        q = BD.axis_angle_quats(rng.normal(size=(n, 3)) + 0.0, (tt * 3.0 + phase * 10) % (2 * np.pi))
        out.append((np.stack([x, y + W.GROUND_Y, z], 1), q))
    mats = np.where(rng.random(n) < 0.6, S['WP']['gul'], S['WP']['gul2'])
    res = []
    for m in np.unique(mats):
        s = mats == m
        res.append(vx.boxes(int(m), (0.045, 0.012, 0.04), out[0][1][s], out[0][0][s], out[1][1][s], out[1][0][s],
                            space=1, flags=vx.F_NOSHADOW))
    return res


def girl_records(S, t, sh):
    """girl parts: island space before crossing, both (clipped) while crossing, world after"""
    ta, tb = t - sh / 2, t + sh / 2
    Ga, Gb = girl_G(S, ta), girl_G(S, tb)
    zr = Ga['pelvis'].t[2]
    insts = []
    bxs = []
    crossing = (-0.55 < zr < 0.6) and TL.T_STEP < t < TL.T_SIT[0]
    in_world = zr <= -0.55 or t >= TL.T_SIT[0]
    for p, bd, mid in S['girl_parts']:
        ga, gb = Ga[p['joint']], Gb[p['joint']]
        xa = (ga.q, ga.apply(p['lo']), CH.VS)
        xb = (gb.q, gb.apply(p['lo']), CH.VS)
        if in_world and not crossing:
            insts.append(vx.inst(mid, xa, xb, space=1))
        else:
            isl_a = (xa[0], xa[1] - SH.T_START, CH.VS)
            isl_b = (xb[0], xb[1] - SH.T_START, CH.VS)
            insts.append(vx.inst(mid, isl_a, isl_b, space=0, clip=PLANE_ISL if crossing else (0, 0, 0, 0)))
            if crossing:
                insts.append(vx.inst(mid, xa, xb, space=1, clip=PLANE_WLD))
        r = bd.boxes_for_frame(t, sh)
        if r:
            bxs += r
    return insts, bxs


def dupatta_records(S, t, sh):
    st = S['dup_states']
    ka, kb = round(t - sh / 2, 5), round(t + sh / 2, 5)
    if sh == 0.0:
        keys = np.array(sorted(st.keys()))
        kk = keys[np.argmin(np.abs(keys - t))]
        ka = kb = kk
    if ka not in st or kb not in st:
        return []
    Xa = st[ka].reshape(DP.NU, DP.NV, 3)
    Xb = st[kb].reshape(DP.NU, DP.NV, 3)
    ca, qa, sza, iu, iv, _ = CL.tiles(Xa, up=2)
    cb, qb, szb, _, _, _ = CL.tiles(Xb, up=2)
    nut, nvt = (DP.NU - 1) * 2, (DP.NV - 1) * 2
    mats = DP.tile_mats(S['DP'], iu, iv, nut, nvt)
    a, b = TL.T_DUPATTA
    cu = nut / 2
    land = BD.q16(a + (b - a) * np.abs(iu - cu) / cu)
    u = np.clip((t - (land - 0.25)) / 0.25, 0, 1)
    sc = 1 - (1 - u) ** 3
    show = u > 0
    out = []
    if t >= TL.T_REFORM[1]:
        return []
    for m in np.unique(mats):
        k = (mats == m) & show
        if not k.any():
            continue
        size = sza[k] * sc[k, None] + (1 - sc[k, None]) * 0.2 * sza[k]
        z = ca[k][:, 2]
        if t < TL.T_STEP:
            out.append(vx.boxes(int(m), size, qa[k], ca[k] - SH.T_START, qb[k], cb[k] - SH.T_START, space=0))
            continue
        isl = z > -0.08
        wld = z < 0.08
        if isl.any():
            out.append(vx.boxes(int(m), size[isl], qa[k][isl], ca[k][isl] - SH.T_START, qb[k][isl],
                                cb[k][isl] - SH.T_START, space=0, clip=PLANE_ISL))
        if wld.any():
            out.append(vx.boxes(int(m), size[wld], qa[k][wld], ca[k][wld], qb[k][wld], cb[k][wld], space=1,
                                clip=PLANE_WLD))
    return out


def paint_tiles(S, t, sh):
    """painting tiles: on the canvas (island) until the morph; stage-A flight in world space; exit reform"""
    ii, jj, cx, cy, tw, th = tile_grid()
    out = []
    ta, tb = t - sh / 2, t + sh / 2
    n = PW * PH
    E = S['paint_entry']
    X = S['paint_exit']
    rng = np.random.default_rng(77)
    relief = rng.random(n) * 0.003
    canvas_isl = np.stack([cx.reshape(-1), cy.reshape(-1), np.full(n, SH.A_C[2] - 0.0095) + relief], 1)
    qid = np.tile(vx.QID, (n, 1))
    if t < TL.T_MORPH:
        # build fly-in
        land = S['paint_land']
        def pose(tt):
            u = np.clip((tt - (land - BD.FLIGHT)) / BD.FLIGHT, 0, 1)
            e = 1 - (1 - u) ** 2
            return canvas_isl + S['paint_off'] * (1 - e)[:, None], BD.axis_angle_quats(S['paint_spin'], (1 - e) ** 2 * 2.0)
        vis = land - BD.FLIGHT <= tb
        if not vis.any():
            return out
        p0, q0 = pose(ta)
        p1, q1 = pose(tb)
        mats = E['mat']
        app = np.clip(np.round((land - BD.FLIGHT) * 1000), 0, 65534).astype(np.int64)
        for m in np.unique(mats[vis]):
            k = vis & (mats == m)
            out.append(vx.boxes(int(m), (tw, th, 0.006), q0[k], p0[k], q1[k], p1[k], app_ms=app[k], space=0,
                                flags=vx.F_NOSHADOW))
        return out
    if t < TL.T_REFORM[0] - 1.0:
        # stage A: along rays from C0w to the captured surface points, then shrink (stage B)
        eye = E['eye']
        start = S['tile_start'].reshape(-1)
        arrive = S['tile_arrive'].reshape(-1)
        pos = E['pos'].reshape(-1, 4)
        c_w = canvas_isl + SH.T_START
        d0 = np.linalg.norm(c_w - eye, axis=1)
        hit = pos[:, 3] > 0
        dist_t = np.where(hit, np.linalg.norm(pos[:, :3] - eye, axis=1), 420.0)
        lam_t = np.maximum(dist_t / d0, 1.0)
        def pose(tt):
            u = np.clip((tt - start) / (arrive - start), 0, 1)
            e = u * u * (3 - 2 * u)
            lam = np.exp(np.log(lam_t) * e)
            p = eye + (c_w - eye) * lam[:, None]
            shrink = 1 - TL.smooth((tt - arrive - 0.05) / 0.28)
            return p, lam * shrink
        p0, s0 = pose(ta)
        p1, s1 = pose(tb)
        alive = s1 > 0.002
        mats = E['mat']
        for m in np.unique(mats[alive]):
            k = alive & (mats == m)
            sz = np.stack([tw * s1[k], th * s1[k], 0.006 * s1[k]], 1)
            out.append(vx.boxes(int(m), sz, qid[k], p0[k], qid[k], p1[k], space=1, flags=vx.F_NOSHADOW))
        return out
    # exit reform: tiles fly from the exit-capture surface points to the canvas (world space via MEND)
    MEND = S['gc'].MEND
    eye = X['eye']
    pos = X['pos'].reshape(-1, 4)
    c_w = canvas_isl + MEND
    d0 = np.linalg.norm(c_w - eye, axis=1)
    hit = pos[:, 3] > 0
    dist_t = np.where(hit, np.linalg.norm(pos[:, :3] - eye, axis=1), 420.0)
    lam_t = np.maximum(dist_t / d0, 1.0)
    a, b = TL.T_REFORM
    dd = np.sqrt((cx - 0.0) ** 2 + (cy - 1.0) ** 2).reshape(-1)
    st0 = a + (b - a - 0.9) * (1 - dd / dd.max()) + rng.random(n) * 0.08
    en0 = st0 + 0.9
    mats = X['mat']
    # same switch instant as the portal (write_frame: portal on while t < T_REFORM[1]); a later switch leaves
    # frames where the world-space tiles are invisible and the bare canvas shows
    if t < b:
        def pose(tt):
            u = np.clip((tt - st0) / (en0 - st0), 0, 1)
            e = u * u * (3 - 2 * u)
            lam = np.exp(np.log(lam_t) * (1 - e))
            grow = TL.smooth((tt - st0 + 0.3) / 0.3)
            return eye + (c_w - eye) * lam[:, None], lam * grow
        p0, s0 = pose(ta)
        p1, s1 = pose(tb)
        alive = s1 > 0.002
        for m in np.unique(mats[alive]):
            k = alive & (mats == m)
            sz = np.stack([tw * s1[k], th * s1[k], 0.006 * s1[k]], 1)
            out.append(vx.boxes(int(m), sz, qid[k], p0[k], qid[k], p1[k], space=1, flags=vx.F_NOSHADOW))
        return out
    # on the canvas in island space, then the un-build carries them away
    dep = S['paint_dep']
    def pose(tt):
        ud = np.maximum(tt - dep, 0)
        d = np.array([0.35, 1.0, -0.5]) / np.linalg.norm([0.35, 1.0, -0.5])
        p = canvas_isl + d[None] * (0.6 * ud + 1.1 * ud * ud)[:, None] + S['paint_spin'] * (0.25 * ud * ud)[:, None]
        q = BD.axis_angle_quats(S['paint_spin'], 3.0 * ud)
        sc = np.clip(1.0 - (ud - 0.45) / 0.5, 0, 1)
        return p, q, sc
    p0, q0, s0 = pose(ta)
    p1, q1, s1 = pose(tb)
    alive = s1 > 0.002
    for m in np.unique(mats[alive]):
        k = alive & (mats == m)
        sz = np.stack([tw * s1[k], th * s1[k], np.full(k.sum(), 0.006)], 1)
        out.append(vx.boxes(int(m), sz, q0[k], p0[k], q1[k], p1[k], space=0, flags=vx.F_NOSHADOW))
    return out


def island_records(S, t, sh):
    ta, tb = t - sh / 2, t + sh / 2
    insts, bxs, lights = [], [], []
    w = 2 * np.pi / TL.DUR
    for mid, lo, pos, ph, amp in S['clouds']:
        o = [np.array([amp * np.sin(w * tt + ph), 0.15 * np.sin(2 * w * tt + ph), 0.5 * amp * np.cos(w * tt + ph)])
             for tt in (ta, tb)]
        insts.append(vx.inst(mid, (vx.QID, pos + lo + o[0], 0.25), (vx.QID, pos + lo + o[1], 0.25),
                             flags=vx.F_NOSHADOW))
    # floating motes: closed Lissajous loops, period = film length (seamless)
    rngm = np.random.default_rng(31)
    nm = 46
    ang = rngm.uniform(0, 2 * np.pi, nm)
    rad = rngm.uniform(1.6, 3.2, nm)
    c0 = np.stack([rad * np.cos(ang), rngm.uniform(0.4, 3.0, nm), rad * np.sin(ang)], 1)
    k1 = rngm.integers(1, 4, nm)
    k2 = rngm.integers(1, 4, nm)
    ph = rngm.uniform(0, 2 * np.pi, (nm, 3))
    mp = []
    for tt in (ta, tb):
        mp.append(c0 + np.stack([0.35 * np.sin(k1 * w * tt + ph[:, 0]), 0.22 * np.sin(k2 * w * tt + ph[:, 1]),
                                 0.35 * np.cos(k1 * w * tt + ph[:, 2])], 1))
    tw = 0.5 + 0.5 * np.sin(3 * w * t * k2 + ph[:, 0])
    sz = (0.008 + 0.007 * tw)[:, None] * np.ones((1, 3))
    qid = np.tile(vx.QID, (nm, 1))
    bxs.append(vx.boxes(S['IP']['mote'], sz, qid, mp[0], qid, mp[1], flags=vx.F_NOSHADOW | vx.F_NOBEVEL))
    for mid, lo, vs in S['static_island']:
        insts.append(vx.inst(mid, (vx.QID, lo, vs)))
    for name, bd, mid in S['built']:
        insts.append(vx.inst(mid, (vx.QID, bd.lo, bd.vs)))
        r = bd.boxes_for_frame(t, sh)
        if r:
            bxs += r
    IP = S['IP']
    bl = S['bulbs']
    bland = S['bulb_land']
    bdep = S['bulb_dep']
    def bulb_pose(tt):
        u = np.clip((tt - (bland - BD.FLIGHT)) / BD.FLIGHT, 0, 1)
        e = 1 - (1 - u) ** 3
        sway = np.stack([0.01 * np.sin(tt * 1.7 + bl[:, 0] * 3), 0 * bl[:, 0], 0.012 * np.sin(tt * 1.3 + bl[:, 2] * 2)], 1)
        ud = np.maximum(tt - bdep, 0)
        lift = np.stack([0.3 * ud, 0.6 * ud + 1.2 * ud * ud, -0.4 * ud], 1)
        return bl + S['bulb_off'] * (1 - e)[:, None] + sway + lift, np.clip(1 - (ud - 0.4) / 0.4, 0, 1)
    visb = (bland - BD.FLIGHT <= tb)
    b0, s0 = bulb_pose(ta)
    b1, s1 = bulb_pose(tb)
    visb &= s1 > 0.01
    if visb.any():
        qid = np.tile(vx.QID, (visb.sum(), 1))
        on = TL.T_LIGHTS_ON <= t
        sz = np.stack([0.035 * s1[visb], 0.045 * s1[visb], 0.035 * s1[visb]], 1)
        bxs.append(vx.boxes(IP['bulb_on'] if on else IP['bulb_off'], sz, qid, b0[visb], qid, b1[visb],
                            flags=vx.F_NOSHADOW))
        if on:
            ramp = TL.smooth((t - TL.T_LIGHTS_ON) / 0.25)
            for p, s in zip(b1[visb][::2], s1[visb][::2]):
                lights.append(vx.light(p, (0.22 * ramp * s, 0.13 * ramp * s, 0.05 * ramp * s), 0.02))
    return insts, bxs, lights


def write_frame(S, fi, path):
    t = fi / TL.FPS
    sh = TL.SHUTTER
    gc = S['gc']
    ta = t - sh / 2
    sp = gc.space_at(ta)
    _, pa, qa, fova, apa, foca = gc.pose(ta, space=sp, ref_t=ta)
    _, pb, qb, fovb, apb, focb = gc.pose(t + sh / 2, space=sp, ref_t=ta)
    _, pc, qc, fov, ap, foc = gc.pose(t, space=sp, ref_t=ta)
    cam = dict(space=sp, p0=pa, q0=qa, p1=pb, q1=qb, fovy=fov, aperture=ap, focus=foc)
    insts, bxs, lights = island_records(S, t, sh)
    gi, gb = girl_records(S, t, sh)
    insts += gi
    bxs += gb
    bxs += dupatta_records(S, t, sh)
    bxs += paint_tiles(S, t, sh)
    world_needed = t >= TL.T_MORPH - 0.05 and t < TL.T_REFORM[1] + 0.1
    if world_needed:
        wi, wb, wl = world_records(S, t, sh)
        insts += wi
        bxs += wb
    portal = None
    if TL.T_MORPH <= t < TL.T_REFORM[1]:
        if t < TL.T_PORTAL_SWITCH:
            portal = SH.portal_dict(SH.T_START, gc.MEND)
        else:
            portal = SH.portal_dict(gc.MEND, SH.T_START)
    # the renderer grades with the camera space's exposure; the other space's value is unused, keep its default
    ex = exposure_at(gc, t)
    envs = [island_env(ex), world_env()] if sp == 0 else [island_env(), world_env(ex)]
    vx.write_frame(path, t, sh, cam, envs, insts, bxs, lights, portal=portal)


def main():
    if sys.argv[1] == 'setup':
        setup()
        return
    if sys.argv[1] == 'frames':
        a, b, out = int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
        os.makedirs(out, exist_ok=True)
        with open(CACHE, 'rb') as f:
            S = pickle.load(f)
        gc = SH.GlobalCam()
        if np.abs(gc.MEND - S['gc'].MEND).max() > 1e-9:
            raise SystemExit('camera change moved the exit portal: re-run setup')
        S['gc'] = gc
        for fi in range(a, b + 1):
            write_frame(S, fi, out + '/f%05d.bin' % fi)


if __name__ == '__main__':
    main()
