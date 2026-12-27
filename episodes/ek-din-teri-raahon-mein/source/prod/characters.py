"""Original voxel characters (2 cm voxels): the girl (painter) and the boy (cyclist).

Rest pose: standing, facing +Z, feet on y=0, arms in a slight A-pose.
Each character -> list of parts (name, joint, lo, mats) + joint table for rig.Rig.
"""
import numpy as np

import rig as R
from sculpt import (Part, front_layer, sd_box, sd_capsule, sd_ellipsoid, sd_sphere, smin, vhash)

VS = 0.02


def palette(M):
    P = {}
    P['skin'] = M.add('skin', '#bf8a6b', jitter=0.025, bevel=0.10)
    P['skin_sh'] = M.add('skin_sh', '#ab7759', jitter=0.025, bevel=0.10)
    P['blush'] = M.add('blush', '#c48370', jitter=0.02, bevel=0.10)
    P['lip'] = M.add('lip', '#9b4f55', jitter=0.02, bevel=0.10)
    P['eye'] = M.add('eye', '#1d120e', jitter=0.0, bevel=0.10, kind=3, spec=0.04, rough=0.05)
    P['eyew'] = M.add('eyew', '#f1e9de', jitter=0.0, bevel=0.10)
    P['brow'] = M.add('brow', '#2a1913', jitter=0.02)
    P['hair'] = M.add('hair', '#1e1412', jitter=0.10, kind=3, spec=0.0, rough=0.25, bevel=0.12)
    P['hair2'] = M.add('hair2', '#2e1f19', jitter=0.10, kind=3, spec=0.0, rough=0.25, bevel=0.12)
    P['bindi'] = M.add('bindi', '#c0102c', jitter=0.0)
    P['gold'] = M.add('gold', '#e0a93e', kind=2, rough=0.22, jitter=0.04)
    P['gajra'] = M.add('gajra', '#f2e8d2', jitter=0.05)
    # girl outfit
    P['kurti'] = M.add('kurti', '#13727a', jitter=0.05, bevel=0.12)
    P['kurti_dk'] = M.add('kurti_dk', '#0d5960', jitter=0.05, bevel=0.12)
    P['zari'] = M.add('zari', '#e7b54b', kind=3, spec=0.10, rough=0.2, jitter=0.05)
    P['churidar'] = M.add('churidar', '#efe4d2', jitter=0.04)
    P['churidar_sh'] = M.add('churidar_sh', '#dccfb9', jitter=0.04)
    P['jutti'] = M.add('jutti', '#7d1d2a', jitter=0.05)
    P['bangle'] = M.add('bangle', '#c41f35', kind=3, spec=0.08, rough=0.1, jitter=0.02)
    P['parandi'] = M.add('parandi', '#c8102e', jitter=0.06)
    # boy outfit
    P['kurta'] = M.add('kurta', '#f3eadb', jitter=0.04, bevel=0.12)
    P['kurta_sh'] = M.add('kurta_sh', '#e2d6c2', jitter=0.04, bevel=0.12)
    P['pants'] = M.add('pants', '#29324f', jitter=0.05)
    P['pants_sh'] = M.add('pants_sh', '#222a44', jitter=0.05)
    P['strap'] = M.add('strap', '#6b3f22', jitter=0.05)
    P['bag'] = M.add('bag', '#8a5530', jitter=0.06)
    P['sandal'] = M.add('sandal', '#5b3520', jitter=0.05)
    P['buckle'] = M.add('buckle', '#cfa24a', kind=2, rough=0.3)
    return P


class Builder:
    """Collects parts on the shared lattice."""

    def __init__(self):
        self.parts = []
        self.rig = R.Rig(VS)

    def part(self, name, joint, lo, hi):
        p = Part(lo, hi, VS, name)
        p.joint = joint
        self.parts.append(p)
        return p

    def finish(self):
        out = []
        for p in self.parts:
            if p.mats.any():
                out.append(dict(name=p.name, joint=p.joint, lo=p.lo.copy(), mats=p.mats))
        return out


def build_girl(M):
    P = palette(M)
    B = Builder()
    rg = B.rig
    # joints
    rg.joint('pelvis', None, (0, 0.92, 0))
    rg.joint('chest', 'pelvis', (0, 1.00, -0.005))
    rg.joint('head', 'chest', (0, 1.30, -0.01))
    rg.joint('braid', 'head', (0, 1.37, -0.095))
    for s, nm in ((1, 'L'), (-1, 'R')):
        rg.joint('uarm' + nm, 'chest', (s * 0.158, 1.228, -0.012))
        rg.joint('farm' + nm, 'uarm' + nm, (s * 0.198, 0.995, -0.018))
        rg.joint('hand' + nm, 'farm' + nm, (s * 0.222, 0.785, 0.004))
        rg.joint('thigh' + nm, 'pelvis', (s * 0.082, 0.835, 0.0))
        rg.joint('shin' + nm, 'thigh' + nm, (s * 0.080, 0.455, 0.004))
        rg.joint('foot' + nm, 'shin' + nm, (s * 0.076, 0.085, -0.004))
    rg.joint('skirtF', 'pelvis', (0, 0.835, 0.0))
    rg.joint('skirtB', 'pelvis', (0, 0.85, -0.02))

    # ---------------- head (with neck, hair, face, earrings)
    hd = B.part('head', 'head', (-0.14, 1.24, -0.16), (0.14, 1.62, 0.15))
    Ph = hd.P()
    neck = sd_capsule(Ph, (0, 1.26, -0.012), (0, 1.36, -0.004), 0.036)
    skull = sd_ellipsoid(Ph, (0, 1.448, -0.004), (0.098, 0.118, 0.104))
    jaw = sd_ellipsoid(Ph, (0, 1.39, 0.008), (0.074, 0.06, 0.08))
    headsd = smin(skull, jaw, 0.03)
    hd.put(np.minimum(neck, headsd) <= 0, P['skin'])
    # ears
    for s in (1, -1):
        hd.put(sd_ellipsoid(Ph, (s * 0.097, 1.432, -0.006), (0.016, 0.026, 0.018)) <= 0, P['skin_sh'])
    # hair: thin sleek shell over the skull, centre parting, swept back over the ears
    X, Y, Z = Ph
    hairv = sd_ellipsoid(Ph, (0, 1.458, -0.012), (0.106, 0.124, 0.112)) <= 0
    hairv &= ~(sd_ellipsoid(Ph, (0, 1.448, -0.004), (0.098, 0.118, 0.104)) <= 0) | (Z < -0.02) | (Y > 1.51)
    face_open = (Z > 0.02) & (Y < 1.505)
    hairv &= ~face_open
    hairv &= ~((Y < 1.395) & (Z > -0.07))
    hairv &= ~(Y < 1.355)
    hairv |= sd_ellipsoid(Ph, (0, 1.375, -0.09), (0.048, 0.04, 0.036)) <= 0
    hm = np.where(vhash(X, Y, Z, 3) < 0.30, P['hair2'], P['hair']).astype(np.uint16)
    hd.put(hairv, hm)
    hd.put(hairv & (np.abs(X) < 0.011) & (Y > 1.52) & (Z > -0.03), P['hair2'])
    # face paint on the front-most layer only (pixel-art face on the 2 cm grid)
    fl = front_layer(hd, 1) & ~hairv
    def cell(x, y):
        return (np.abs(X - x) < 0.005) & (np.abs(Y - y) < 0.005)
    def paint(cells, mat):
        m = np.zeros_like(fl)
        for (x, y) in cells:
            m |= cell(x, y)
        hd.put(fl & m, mat)
    for sx in (1, -1):
        paint([(sx * 0.03, 1.43), (sx * 0.03, 1.45), (sx * 0.05, 1.45)], P['eye'])
        paint([(sx * 0.05, 1.43)], P['eyew'])
        paint([(sx * 0.03, 1.49), (sx * 0.05, 1.49)], P['brow'])
        paint([(sx * 0.07, 1.41)], P['blush'])
    paint([(0.01, 1.37), (-0.01, 1.37)], P['lip'])
    paint([(0.01, 1.51), (-0.01, 1.51)], P['gold'])  # maang tikka
    # nose: one-voxel bump in front of the two centre columns
    nz = np.zeros_like(fl)
    for sx in (0.01, -0.01):
        c = cell(sx, 1.41) & fl
        ii, jj, kk = np.nonzero(c)
        for a, b, k in zip(ii, jj, kk):
            if k + 1 < hd.mats.shape[2]:
                nz[a, b, k + 1] = True
    hd.put(nz, P['skin_sh'])
    # jhumka earrings
    for s in (1, -1):
        hd.put((np.abs(X - s * 0.1) < 0.011) & (Y > 1.37) & (Y < 1.41) & (np.abs(Z + 0.0) < 0.011), P['gold'])
        hd.put((np.abs(X - s * 0.1) < 0.021) & (Y > 1.35) & (Y < 1.37) & (np.abs(Z) < 0.021), P['gold'])

    # ---------------- braid (own joint)
    br = B.part('braid', 'braid', (-0.06, 0.86, -0.17), (0.06, 1.39, -0.04))
    Pb = br.P()
    X, Y, Z = Pb
    n = 9
    for i in range(n):
        t = i / (n - 1)
        y = 1.36 - t * 0.42
        z = -0.10 - 0.018 * np.sin(t * np.pi) - 0.004 * t
        r = 0.032 - 0.012 * t
        xo = 0.009 * (1 if i % 2 else -1)
        br.put(sd_sphere(Pb, (xo, y, z), r) <= 0, P['hair'] if i % 2 else P['hair2'])
    # gajra: jasmine buds woven into the upper braid (single scattered voxels, reads as flowers)
    gsh = br.shell() & (Y > 1.17) & (Y < 1.36)
    br.put(gsh & (vhash(X, Y, Z, 9) < 0.28), P['gajra'])
    # parandi tassel
    br.put(sd_capsule(Pb, (0, 0.95, -0.105), (0, 0.885, -0.105), 0.016, 0.011) <= 0, P['parandi'])
    br.put((np.abs(Y - 0.945) < 0.011) & (sd_sphere(Pb, (0, 0.945, -0.105), 0.025) <= 0), P['gold'])

    # ---------------- chest (torso + kurti top + neckline)
    ch = B.part('chest', 'chest', (-0.20, 0.96, -0.13), (0.20, 1.30, 0.13))
    Pc = ch.P()
    X, Y, Z = Pc
    torso = sd_ellipsoid(Pc, (0, 1.13, -0.008), (0.142, 0.15, 0.092))
    waist = sd_ellipsoid(Pc, (0, 1.005, -0.006), (0.118, 0.07, 0.085))
    bust = np.minimum(sd_sphere(Pc, (0.052, 1.135, 0.042), 0.052), sd_sphere(Pc, (-0.052, 1.135, 0.042), 0.052))
    sh_l = sd_sphere(Pc, (0.148, 1.225, -0.012), 0.046)
    sh_r = sd_sphere(Pc, (-0.148, 1.225, -0.012), 0.046)
    body = smin(smin(torso, waist, 0.04), bust, 0.03)
    body = smin(body, np.minimum(sh_l, sh_r), 0.04)
    ch.put(body <= 0, P['kurti'])
    # neckline: U opening on front showing skin; gold piping
    neck_open = (body <= 0) & (Z > 0.0) & (Y > 1.165) & (np.abs(X) < 0.058 + (Y - 1.165) * 0.9)
    ch.put(neck_open, P['skin'])
    rim = ch.shell() & (body <= 0) & ~neck_open & (Z > -0.02) & (Y > 1.145) & (np.abs(X) < 0.08 + (Y - 1.145) * 0.9)
    ch.put(rim, P['zari'])
    # little gold buttis (dots) on the kurti
    grid = ((np.round(X / VS - 0.5).astype(int) % 4) == 1) & ((np.round(Y / VS - 0.5).astype(int) % 4) == 1)
    dots = front_layer(ch, 1) & (ch.mats == P['kurti']) & grid & (Z > 0.03)
    ch.put(dots, P['zari'])

    # ---------------- pelvis (hips, kurti waist) + skirt panels
    pv = B.part('pelvis', 'pelvis', (-0.19, 0.76, -0.13), (0.19, 0.99, 0.13))
    Pp = pv.P()
    X, Y, Z = Pp
    hips = sd_ellipsoid(Pp, (0, 0.875, -0.008), (0.152, 0.105, 0.102))
    waist2 = sd_ellipsoid(Pp, (0, 0.97, -0.006), (0.12, 0.06, 0.086))
    pv.put(smin(hips, waist2, 0.04) <= 0, P['kurti'])
    grid = ((np.round(X / VS - 0.5).astype(int) % 4) == 1) & ((np.round(Y / VS - 0.5).astype(int) % 4) == 1)
    pv.put(front_layer(pv, 1) & (pv.mats == P['kurti']) & grid & (Z > 0.03), P['zari'])

    def skirt(name, joint, front):
        sp = B.part(name, joint, (-0.23, 0.52, -0.20 if not front else -0.02), (0.23, 0.90, 0.02 if not front else 0.20))
        Pq = sp.P()
        X, Y, Z = Pq
        # flared elliptic cone: y from 0.88 (top) to 0.56 (hem)
        t = np.clip((0.88 - Y) / 0.30, 0, 1)
        rx = 0.150 + 0.028 * t
        rz = 0.100 + 0.022 * t
        e = (X / rx) ** 2 + ((Z + 0.008) / rz) ** 2
        inside = (e <= 1.0) & (Y <= 0.88) & (Y >= 0.58)
        if front:
            inside &= Z >= 0.0
        else:
            inside &= Z < 0.0
        # side slits: cut a thin gap at the sides below the hip
        slit = (np.abs(Z + 0.008) < 0.022) & (Y < 0.78)
        inside &= ~slit
        sp.put(inside, P['kurti'])
        # hem border (gold zari band 2 voxels) + darker inner band
        sp.put(inside & (Y < 0.62), P['zari'])
        sp.put(inside & (Y >= 0.62) & (Y < 0.64), P['kurti_dk'])
        grid = ((np.round(X / VS - 0.5).astype(int) % 4) == 1) & ((np.round(Y / VS - 0.5).astype(int) % 4) == 1)
        fl = front_layer(sp, 1, 1 if front else -1)
        sp.put(fl & (sp.mats == P['kurti']) & grid, P['zari'])
        return sp
    skirt('skirtF', 'skirtF', True)
    skirt('skirtB', 'skirtB', False)

    # ---------------- arms
    for s, nm in ((1, 'L'), (-1, 'R')):
        ua = B.part('uarm' + nm, 'uarm' + nm, (s * 0.16 - 0.08, 0.95, -0.08), (s * 0.16 + 0.08, 1.27, 0.06))
        Pu = ua.P()
        X, Y, Z = Pu
        arm = sd_capsule(Pu, (s * 0.160, 1.222, -0.012), (s * 0.198, 0.995, -0.018), 0.040, 0.034)
        ua.put(arm <= 0, P['kurti'])
        fa = B.part('farm' + nm, 'farm' + nm, (s * 0.21 - 0.07, 0.74, -0.07), (s * 0.21 + 0.07, 1.03, 0.07))
        Pf = fa.P()
        X, Y, Z = Pf
        fore = sd_capsule(Pf, (s * 0.198, 0.995, -0.018), (s * 0.222, 0.785, 0.004), 0.033, 0.026)
        fa.put(fore <= 0, P['skin'])
        tt = (0.995 - Y) / 0.21
        fa.put((fore <= 0) & (tt < 0.38), P['kurti'])  # 3/4 sleeve
        fa.put((fore <= 0) & (tt >= 0.38) & (tt < 0.47), P['zari'])  # sleeve border
        fa.put((fore <= 0) & (tt > 0.82) & (tt < 0.97), P['bangle'])
        fa.put((fore <= 0) & (tt > 0.88) & (tt < 0.93), P['gold'])
        hn = B.part('hand' + nm, 'hand' + nm, (s * 0.225 - 0.06, 0.66, -0.06), (s * 0.225 + 0.06, 0.80, 0.07))
        Pn = hn.P()
        hand = sd_ellipsoid(Pn, (s * 0.228, 0.735, 0.012), (0.022, 0.048, 0.036))
        thumb = sd_capsule(Pn, (s * 0.218, 0.765, 0.035), (s * 0.214, 0.73, 0.05), 0.012)
        hn.put(np.minimum(hand, thumb) <= 0, P['skin'])

    # ---------------- legs
    for s, nm in ((1, 'L'), (-1, 'R')):
        th = B.part('thigh' + nm, 'thigh' + nm, (s * 0.08 - 0.09, 0.42, -0.09), (s * 0.08 + 0.09, 0.88, 0.09))
        Pt = th.P()
        leg = sd_capsule(Pt, (s * 0.082, 0.835, 0.0), (s * 0.080, 0.455, 0.004), 0.066, 0.050)
        th.put((leg <= 0) & (Pt[1] < 0.80), P['churidar'])
        th.put(sd_sphere(Pt, (s * 0.082, 0.835, 0.0), 0.05) <= 0, P['churidar'])
        sn = B.part('shin' + nm, 'shin' + nm, (s * 0.078 - 0.07, 0.05, -0.07), (s * 0.078 + 0.07, 0.49, 0.07))
        Ps = sn.P()
        X, Y, Z = Ps
        shin = sd_capsule(Ps, (s * 0.080, 0.455, 0.004), (s * 0.076, 0.085, -0.004), 0.049, 0.034)
        sn.put(shin <= 0, P['churidar'])
        # churidar gathers (ruching) near the ankle
        sn.put((shin <= 0) & (Y < 0.22) & (((Y / VS).astype(int) % 2) == 0), P['churidar_sh'])
        ft = B.part('foot' + nm, 'foot' + nm, (s * 0.076 - 0.06, 0.0, -0.07), (s * 0.076 + 0.06, 0.12, 0.20))
        Pf = ft.P()
        X, Y, Z = Pf
        foot = sd_box(Pf, (s * 0.076, 0.035, 0.05), (0.038, 0.035, 0.105), 0.025)
        ankle = sd_sphere(Pf, (s * 0.076, 0.085, -0.004), 0.034)
        ft.put(np.minimum(foot, ankle) <= 0, P['skin'])
        ft.put((foot <= 0) & ((Y < 0.045) | (Z > 0.05)), P['jutti'])
        ft.put((foot <= 0) & (Y >= 0.045) & (Y < 0.065) & (Z > 0.03) & (Z < 0.07), P['zari'])
    return B.finish(), rg, P


def build_boy(M):
    P = palette(M)
    B = Builder()
    rg = B.rig
    rg.joint('pelvis', None, (0, 0.98, 0))
    rg.joint('chest', 'pelvis', (0, 1.07, -0.005))
    rg.joint('head', 'chest', (0, 1.39, -0.01))
    for s, nm in ((1, 'L'), (-1, 'R')):
        rg.joint('uarm' + nm, 'chest', (s * 0.188, 1.318, -0.012))
        rg.joint('farm' + nm, 'uarm' + nm, (s * 0.232, 1.055, -0.02))
        rg.joint('hand' + nm, 'farm' + nm, (s * 0.256, 0.815, 0.004))
        rg.joint('thigh' + nm, 'pelvis', (s * 0.09, 0.90, 0.0))
        rg.joint('shin' + nm, 'thigh' + nm, (s * 0.088, 0.49, 0.004))
        rg.joint('foot' + nm, 'shin' + nm, (s * 0.084, 0.09, -0.004))
    rg.joint('skirtF', 'pelvis', (0, 0.90, 0.02))
    rg.joint('skirtB', 'pelvis', (0, 0.92, -0.02))

    hd = B.part('head', 'head', (-0.15, 1.33, -0.17), (0.15, 1.75, 0.15))
    Ph = hd.P()
    X, Y, Z = Ph
    neck = sd_capsule(Ph, (0, 1.34, -0.012), (0, 1.46, -0.004), 0.043)
    skull = sd_ellipsoid(Ph, (0, 1.548, -0.006), (0.1, 0.12, 0.106))
    jaw = sd_ellipsoid(Ph, (0, 1.482, 0.008), (0.08, 0.064, 0.084))
    hd.put(np.minimum(neck, smin(skull, jaw, 0.03)) <= 0, P['skin'])
    for s in (1, -1):
        hd.put(sd_ellipsoid(Ph, (s * 0.099, 1.528, -0.008), (0.016, 0.027, 0.018)) <= 0, P['skin_sh'])
    # short tousled hair: snug shell + a few clumps on top/back, side-swept fringe
    skull_in = sd_ellipsoid(Ph, (0, 1.548, -0.006), (0.1, 0.12, 0.106)) <= 0
    hv = sd_ellipsoid(Ph, (0, 1.566, -0.016), (0.108, 0.126, 0.116)) <= 0
    hv &= ~skull_in | (Y > 1.60) | (Z < -0.03)
    hv &= ~((Z > 0.02) & (Y < 1.61 - 0.02 * (X > 0.0)))
    hv &= ~((Y < 1.52) & (Z > -0.07))
    hv &= ~(Y < 1.46)
    rng = np.random.default_rng(5)
    for _ in range(18):
        th = rng.uniform(0, 2 * np.pi)
        ph = rng.uniform(0.1, 1.0)
        c = (0.1 * np.sin(ph) * np.cos(th), 1.57 + 0.115 * np.cos(ph), -0.02 + 0.105 * np.sin(ph) * np.sin(th))
        if c[2] > 0.03:
            continue
        hv |= (sd_sphere(Ph, c, rng.uniform(0.02, 0.028)) <= 0) & (Y > 1.56)
    hm = np.where(vhash(X, Y, Z, 4) < 0.35, P['hair2'], P['hair']).astype(np.uint16)
    hd.put(hv, hm)
    fl = front_layer(hd, 1) & ~hv
    def cell(x, y):
        return (np.abs(X - x) < 0.005) & (np.abs(Y - y) < 0.005)
    def paint(cells, mat):
        m = np.zeros_like(fl)
        for (x, y) in cells:
            m |= cell(x, y)
        hd.put(fl & m, mat)
    for sx in (1, -1):
        paint([(sx * 0.03, 1.53), (sx * 0.03, 1.55)], P['eye'])
        paint([(sx * 0.05, 1.53)], P['eyew'])
        paint([(sx * 0.03, 1.59), (sx * 0.05, 1.59)], P['brow'])
    paint([(0.01, 1.47), (-0.01, 1.47)], P['lip'])
    nz = np.zeros_like(fl)
    for sx in (0.01, -0.01):
        c = cell(sx, 1.51) & fl
        ii, jj, kk = np.nonzero(c)
        for a, b, k in zip(ii, jj, kk):
            if k + 1 < hd.mats.shape[2]:
                nz[a, b, k + 1] = True
    hd.put(nz, P['skin_sh'])

    ch = B.part('chest', 'chest', (-0.23, 1.02, -0.14), (0.23, 1.40, 0.14))
    Pc = ch.P()
    X, Y, Z = Pc
    torso = sd_ellipsoid(Pc, (0, 1.21, -0.008), (0.168, 0.17, 0.10))
    waist = sd_ellipsoid(Pc, (0, 1.075, -0.006), (0.14, 0.07, 0.092))
    shl = np.minimum(sd_sphere(Pc, (0.176, 1.312, -0.012), 0.052), sd_sphere(Pc, (-0.176, 1.312, -0.012), 0.052))
    body = smin(smin(torso, waist, 0.04), shl, 0.05)
    ch.put(body <= 0, P['kurta'])
    # placket + collar
    sh = ch.shell()
    ch.put(front_layer(ch, 1) & (np.abs(X - 0.01) < 0.005) & (Y > 1.20), P['kurta_sh'])
    ch.put(sh & (Z > 0.0) & (Y > 1.33) & (np.abs(X) < 0.07), P['kurta_sh'])
    ch.put(sh & (Z > 0.06) & (Y > 1.355) & (np.abs(X) < 0.03), P['skin'])
    # satchel strap: diagonal band from right shoulder to left hip (front and back)
    u = (X * 0.62 + (Y - 1.2) * 0.78)
    ch.put(sh & (np.abs(u) < 0.022), P['strap'])
    ch.put(sh & (np.abs(u) < 0.022) & (np.abs(Y - 1.20) < 0.011) & (Z > 0), P['buckle'])

    pv = B.part('pelvis', 'pelvis', (-0.21, 0.82, -0.14), (0.21, 1.06, 0.14))
    Pp = pv.P()
    X, Y, Z = Pp
    hips = sd_ellipsoid(Pp, (0, 0.94, -0.008), (0.148, 0.10, 0.098))
    w2 = sd_ellipsoid(Pp, (0, 1.03, -0.006), (0.14, 0.06, 0.092))
    pv.put(smin(hips, w2, 0.04) <= 0, P['kurta'])
    # satchel bag on left hip
    pv.put(sd_box(Pp, (0.17, 0.93, 0.0), (0.03, 0.08, 0.09), 0.015) <= 0, P['bag'])
    pv.put((sd_box(Pp, (0.17, 0.93, 0.0), (0.035, 0.08, 0.095), 0.015) <= 0) & (Pp[1] > 0.985), P['strap'])
    pv.put((np.abs(Pp[1] - 0.975) < 0.011) & (np.abs(Pp[2]) < 0.011) & (Pp[0] > 0.19), P['buckle'])

    def skirt(name, joint, front):
        sp = B.part(name, joint, (-0.23, 0.62, -0.20 if not front else -0.02), (0.23, 0.95, 0.02 if not front else 0.20))
        Pq = sp.P()
        X, Y, Z = Pq
        t = np.clip((0.93 - Y) / 0.27, 0, 1)
        rx = 0.15 + 0.035 * t
        rz = 0.10 + 0.035 * t
        e = (X / rx) ** 2 + ((Z + 0.008) / rz) ** 2
        inside = (e <= 1.0) & (Y <= 0.93) & (Y >= 0.66)
        inside &= (Z >= 0.0) if front else (Z < 0.0)
        sp.put(inside, P['kurta'])
        sp.put(inside & (Y < 0.68), P['kurta_sh'])
        return sp
    skirt('skirtF', 'skirtF', True)
    skirt('skirtB', 'skirtB', False)

    for s, nm in ((1, 'L'), (-1, 'R')):
        ua = B.part('uarm' + nm, 'uarm' + nm, (s * 0.19 - 0.09, 1.0, -0.09), (s * 0.19 + 0.09, 1.37, 0.07))
        Pu = ua.P()
        ua.put(sd_capsule(Pu, (s * 0.19, 1.31, -0.012), (s * 0.232, 1.055, -0.02), 0.046, 0.038) <= 0, P['kurta'])
        fa = B.part('farm' + nm, 'farm' + nm, (s * 0.245 - 0.07, 0.77, -0.08), (s * 0.245 + 0.07, 1.09, 0.07))
        Pf = fa.P()
        X, Y, Z = Pf
        fore = sd_capsule(Pf, (s * 0.232, 1.055, -0.02), (s * 0.256, 0.815, 0.004), 0.037, 0.029)
        fa.put(fore <= 0, P['skin'])
        tt = (1.055 - Y) / 0.24
        fa.put((fore <= 0) & (tt < 0.30), P['kurta_sh'])  # rolled sleeve cuff
        hn = B.part('hand' + nm, 'hand' + nm, (s * 0.26 - 0.06, 0.68, -0.06), (s * 0.26 + 0.06, 0.83, 0.08))
        Pn = hn.P()
        hand = sd_ellipsoid(Pn, (s * 0.262, 0.762, 0.012), (0.025, 0.052, 0.04))
        thumb = sd_capsule(Pn, (s * 0.25, 0.795, 0.038), (s * 0.246, 0.758, 0.055), 0.013)
        hn.put(np.minimum(hand, thumb) <= 0, P['skin'])
        if s == 1:
            # wrist watch
            fa.put((fore <= 0) & (tt > 0.86) & (tt < 0.95), P['strap'])
            fa.put((fore <= 0) & (tt > 0.88) & (tt < 0.93) & (Z > 0.01), P['buckle'])
    for s, nm in ((1, 'L'), (-1, 'R')):
        th = B.part('thigh' + nm, 'thigh' + nm, (s * 0.09 - 0.1, 0.45, -0.1), (s * 0.09 + 0.1, 0.95, 0.1))
        Pt = th.P()
        leg = sd_capsule(Pt, (s * 0.09, 0.90, 0.0), (s * 0.088, 0.49, 0.004), 0.066, 0.052)
        th.put((leg <= 0) & (Pt[1] < 0.86), P['pants'])
        th.put(sd_sphere(Pt, (s * 0.09, 0.90, 0.0), 0.05) <= 0, P['pants'])
        sn = B.part('shin' + nm, 'shin' + nm, (s * 0.086 - 0.07, 0.05, -0.07), (s * 0.086 + 0.07, 0.53, 0.07))
        Ps = sn.P()
        X, Y, Z = Ps
        shin = sd_capsule(Ps, (s * 0.088, 0.49, 0.004), (s * 0.084, 0.09, -0.004), 0.05, 0.04)
        sn.put(shin <= 0, P['pants'])
        sn.put((shin <= 0) & (Y < 0.13), P['pants_sh'])
        ft = B.part('foot' + nm, 'foot' + nm, (s * 0.084 - 0.06, 0.0, -0.08), (s * 0.084 + 0.06, 0.13, 0.21))
        Pf = ft.P()
        X, Y, Z = Pf
        foot = sd_box(Pf, (s * 0.084, 0.035, 0.055), (0.042, 0.035, 0.115), 0.025)
        ankle = sd_sphere(Pf, (s * 0.084, 0.09, -0.004), 0.038)
        ft.put(np.minimum(foot, ankle) <= 0, P['skin'])
        ft.put((foot <= 0) & (Y < 0.025), P['sandal'])
        ft.put((foot <= 0) & (np.abs(Z - 0.06) < 0.015), P['sandal'])
        ft.put((foot <= 0) & (np.abs(Z + 0.0) < 0.011) & (Y < 0.06), P['sandal'])
    return B.finish(), rg, P
