"""The girl's dupatta: rest layout, pins on her rig, collision spheres, materials and tile emission."""
import numpy as np

import cloth as CL
import vx

NU, NV = 46, 8
SP = 0.05  # particle spacing along the length (m) -> 2.25 m long, 0.35 m wide when open
MID0, MID1 = 18, 27  # pinned middle section (across the chest)

# collision spheres in rest coords: (joint, centre, radius)
SPHERES = [
    ('head', (0, 1.45, 0.0), 0.125), ('head', (0, 1.31, -0.01), 0.05),
    ('chest', (0.065, 1.15, 0.0), 0.095), ('chest', (-0.065, 1.15, 0.0), 0.095),
    ('chest', (0, 1.05, -0.005), 0.10), ('chest', (0.145, 1.225, -0.012), 0.058),
    ('chest', (-0.145, 1.225, -0.012), 0.058), ('chest', (0.0, 1.20, -0.03), 0.09),
    ('pelvis', (0.06, 0.88, 0.0), 0.105), ('pelvis', (-0.06, 0.88, 0.0), 0.105),
    ('uarmL', (0.175, 1.13, -0.015), 0.048), ('uarmR', (-0.175, 1.13, -0.015), 0.048),
    ('farmL', (0.21, 0.90, -0.01), 0.04), ('farmR', (-0.21, 0.90, -0.01), 0.04),
    ('skirtF', (0.0, 0.70, 0.04), 0.11), ('skirtB', (0.0, 0.70, -0.06), 0.11),
    ('thighL', (0.082, 0.65, 0.0), 0.07), ('thighR', (-0.082, 0.65, 0.0), 0.07),
    ('braid', (0.0, 1.20, -0.11), 0.04), ('braid', (0.0, 1.05, -0.115), 0.035),
]


def chest_curve(s):
    """s in [0,1]: girl's right shoulder top -> V across the upper chest -> left shoulder top (rest coords)"""
    x = -0.125 + 0.25 * s
    dip = np.sin(np.pi * s)
    y = 1.275 - 0.115 * dip
    z = -0.005 + 0.118 * dip ** 0.7
    return np.array([x, y, z])


def tail_path(side, d):
    """centre line of a tail, distance d from the shoulder (side +1 = left shoulder, -1 = right)"""
    x0 = side * 0.125
    if d < 0.12:  # over the shoulder toward the back
        a = d / 0.12
        return np.array([x0 * (1 - 0.15 * a), 1.275 + 0.012 * np.sin(np.pi * a), -0.005 - 0.115 * a])
    dd = d - 0.12
    return np.array([x0 * 0.85 - side * 0.02 * min(dd, 1.0), 1.275 - dd, -0.125 - 0.03 * min(dd, 0.5)])


def gather_w(d):
    """across-width spacing as a function of distance from the shoulder: gathered near the shoulder"""
    return 0.012 + 0.036 * min(1.0, max(0.0, d) / 0.45)


def pin_targets_rest():
    idx, pos = [], []
    for u in range(MID0, MID1 + 1):
        c = chest_curve((u - MID0) / (MID1 - MID0))
        for v in (3, 4):
            idx.append(u * NV + v)
            pos.append(c + np.array([0, (v - 3.5) * 0.012, 0.004]))
    return np.array(idx), np.array(pos)


def rest_layout():
    X = np.zeros((NU, NV, 3))
    for u in range(NU):
        if MID0 <= u <= MID1:
            c = chest_curve((u - MID0) / (MID1 - MID0))
            for v in range(NV):
                X[u, v] = c + np.array([0, (v - 3.5) * 0.012, 0.004 + 0.003 * abs(v - 3.5)])
        else:
            if u < MID0:
                side, d = -1, (MID0 - u) * SP
            else:
                side, d = 1, (u - MID1) * SP
            c = tail_path(side, d)
            wv = gather_w(d)
            for v in range(NV):
                off = (v - 3.5) * wv
                # width lies across the back (x), with a slight fold toward the shoulder
                X[u, v] = c + np.array([off * (0.9 if d > 0.12 else 0.4), 0, -abs(off) * 0.2 if d > 0.12 else off * 0.8])
    return X


def materials(M):
    P = {}
    P['dup'] = M.add('dupatta', '#b3122f', jitter=0.05, bevel=0.10)
    P['dup2'] = M.add('dupatta2', '#9a0f28', jitter=0.05, bevel=0.10)
    P['dupg'] = M.add('dupatta_gold', '#e4b04a', kind=3, spec=0.12, rough=0.2, jitter=0.05, bevel=0.10)
    return P


def tile_mats(P, iu, iv, nu_t, nv_t):
    m = np.full(len(iu), P['dup'], np.uint32)
    border = (iv <= 0) | (iv >= nv_t - 1)
    ends = (iu <= 2) | (iu >= nu_t - 3)
    motif = ((iu % 6) == 3) & ((iv % 6) == 4) & ~border
    alt = ((iu + iv) % 2 == 0) & ~border
    m[alt] = P['dup2']
    m[motif] = P['dupg']
    m[border] = P['dupg']
    m[ends] = P['dupg']
    # tassels: alternate gaps at the very ends
    return m


class Dupatta:
    def __init__(self, rig_posefn, M):
        """rig_posefn(t) -> G (joint -> Xform) of the girl at time t"""
        self.posefn = rig_posefn
        X = rest_layout()
        w = np.ones((NU, NV))
        self.pidx, self.prest = pin_targets_rest()
        w.reshape(-1)[self.pidx] = 0.0
        G0 = rig_posefn(0.0)
        Xw = np.array([G0['chest'].apply(p) for p in X.reshape(-1, 3)]).reshape(NU, NV, 3)
        self.c = CL.Cloth(Xw, w, stretch=1.0, shear=0.6, bend=0.10)
        self.c.xp = self.c.x.copy()
        self.P = materials(M)

    def pins(self, G):
        return np.array([G['chest'].apply(p) for p in self.prest])

    def spheres(self, G):
        C = np.array([G[j].apply(np.array(c)) for j, c, r in SPHERES])
        Rr = np.array([r for j, c, r in SPHERES]) + 0.012
        return C, Rr
