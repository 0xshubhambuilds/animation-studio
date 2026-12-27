"""Assemble world-space models + static instances; assign per-voxel morph appear times.

Appear time of a world voxel = arrival time of the painting tile it projects into (from C0w), plus a short
random delay; voxels outside the painting's view cone appear in a wave spreading outward from its edge.
"""
import numpy as np

import vx
import world as W
import world_gen as WG

TREES_G = [(-4.2, -6.2, 1.0, 0.3), (3.6, -11.5, 1.05, 1.2), (-7.4, -14.5, 1.1, 2.0), (-6.2, -21.5, 0.95, 2.7),
           (-13.4, -31.0, 1.0, 4.0), (-4.6, -56.5, 1.05, 5.1), (-12.6, -50.0, 0.9, 0.9)]
TREES_R = [(9, -22), (-22, -12), (-24, -48), (14, -60), (16, -9), (-30, -82), (22, -36), (-20, -98),
           (7, -95), (-40, -26), (28, -70), (-34, -62), (5, -34)]


class Morph:
    """projective mapping C0w -> painting plane (B-quad at world z = zq)"""

    def __init__(self, c0w, quad_c, quad_u, quad_v, tile_arrival):
        self.c0 = np.asarray(c0w, float)
        self.qc = np.asarray(quad_c, float)
        self.qu = np.asarray(quad_u, float)
        self.qv = np.asarray(quad_v, float)
        self.n = np.cross(self.qu, self.qv)
        self.n /= np.linalg.norm(self.n)
        self.arr = tile_arrival  # (H, W) arrival times

    def project(self, P):
        """world points (N,3) -> (s, t) in [-1,1]^2 on the quad plane (rays from c0), and in-front mask"""
        d = P - self.c0
        dn = d @ self.n
        cn = (self.qc - self.c0) @ self.n
        lam = cn / np.where(np.abs(dn) < 1e-9, 1e-9, dn)
        X = self.c0 + d * lam[:, None] - self.qc
        s = X @ self.qu / (self.qu @ self.qu)
        t = X @ self.qv / (self.qv @ self.qv)
        return s, t, lam > 0

    def appear(self, P, rng, t_out_base, t_cap):
        s, t, front = self.project(P)
        H, Wd = self.arr.shape
        inside = front & (np.abs(s) <= 1) & (np.abs(t) <= 1)
        ix = np.clip(((s + 1) / 2 * Wd).astype(int), 0, Wd - 1)
        iy = np.clip(((1 - t) / 2 * H).astype(int), 0, H - 1)
        app = np.where(inside, self.arr[iy, ix], 0.0)
        out = np.maximum(np.abs(s), np.abs(t)) - 1.0
        out = np.where(front, out, 3.0)
        app_out = t_out_base + np.clip(out, 0, 3) * 0.45
        app = np.where(inside, app, np.minimum(app_out, t_cap))
        return app + rng.random(len(P)) * 0.22


def build_world(M, add_model, morph=None, rng_seed=1):
    """returns (P, static instance list [(model, lo, vs)], appear-time arrays assigned)"""
    P = W.palette(M)
    rng = np.random.default_rng(rng_seed)
    out = []
    span = 256 * W.VN
    def with_app(mats, lo, vs):
        if morph is None:
            return vx.Model(mats, org=np.round(lo / vs).astype(int))
        idx = np.argwhere(mats > 0)
        pts = lo + (idx + 0.5) * vs
        app = morph.appear(pts, rng, morph.t_out, morph.t_cap)
        A = np.zeros(mats.shape, np.uint16)
        A[tuple(idx.T)] = np.clip(np.round(app * 1000), 0, 65534).astype(np.uint16)
        return vx.Model(mats, A, org=np.round(lo / vs).astype(int))
    x0r, x1r, z0r, z1r = WG.near_region()
    for x0 in np.arange(-25.6, x1r, span):
        for z0 in np.arange(-121.6, z1r, span):
            r = WG.gen_near_chunk(P, x0, z0)
            if r is None:
                continue
            mats, lo = r
            out.append((add_model(with_app(mats, lo, W.VN)), lo, W.VN))
    spanm = 256 * W.VM
    for x0 in np.arange(-115.2, 100.0, spanm):
        for z0 in np.arange(-230.4, 50.0, spanm):
            r = WG.gen_mid_chunk(P, x0, z0)
            if r is None:
                continue
            mats, lo = r
            out.append((add_model(with_app(mats, lo, W.VM)), lo, W.VM))
    for mats, lo, vs in WG.gen_hills(P):
        out.append((add_model(with_app(mats, lo, vs)), lo, vs))
    trees = []
    gvars = [WG.gulmohar(P, s) for s in (1, 2, 3)]
    rvars = [WG.round_tree(P, s) for s in (4, 5, 6)]
    for k, (x, z, sc, yaw) in enumerate(TREES_G):
        g = gvars[k % 3]
        y = float(W.height(np.array([x]), np.array([z]))[0]) - 0.02
        q = vx.q_axis((0, 1, 0), yaw)
        lo = vx.q_rot(q, g.lo * sc) + np.array([x, y, z])
        mats = g.mats
        if morph is not None:
            idx = np.argwhere(mats > 0)
            loc = g.lo + (idx + 0.5) * g.vs
            pts = (vx.q_to_mat(q) @ (loc * sc).T).T + np.array([x, y, z])
            app = morph.appear(pts, rng, morph.t_out, morph.t_cap)
            A = np.zeros(mats.shape, np.uint16)
            A[tuple(idx.T)] = np.clip(np.round(app * 1000), 0, 65534).astype(np.uint16)
            mid = add_model(vx.Model(mats, A))
        else:
            mid = add_model(vx.Model(mats))
        trees.append((mid, q, lo, g.vs * sc))
    for k, (x, z) in enumerate(TREES_R):
        g = rvars[k % 3]
        y = float(W.height(np.array([x * 1.0]), np.array([z * 1.0]))[0]) - 0.04
        q = vx.q_axis((0, 1, 0), k * 1.3)
        lo = vx.q_rot(q, g.lo) + np.array([x, y, z])
        if morph is not None:
            idx = np.argwhere(g.mats > 0)
            loc = g.lo + (idx + 0.5) * g.vs
            pts = (vx.q_to_mat(q) @ loc.T).T + np.array([x, y, z])
            app = morph.appear(pts, rng, morph.t_out, morph.t_cap)
            A = np.zeros(g.mats.shape, np.uint16)
            A[tuple(idx.T)] = np.clip(np.round(app * 1000), 0, 65534).astype(np.uint16)
            mid = add_model(vx.Model(g.mats, A))
        else:
            mid = add_model(vx.Model(g.mats))
        trees.append((mid, q, lo, g.vs))
    rd = WG.reeds(P)
    out.append((add_model(with_app(rd.mats, rd.lo, rd.vs)), rd.lo, rd.vs))
    return P, out, trees
