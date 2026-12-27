"""Position-based cloth (dupatta) simulation + voxel-tile output.

Grid of nu x nv particles (u along the length, v across). Constraints are graph-coloured so each colour is
projected fully vectorised (Gauss-Seidel by colour). Aerodynamic force uses relative air velocity against the
particle normal, so the cloth lifts, ripples and flutters instead of swinging as a rigid sheet.
"""
import numpy as np


class Cloth:
    def __init__(self, rest, inv_mass, stretch=1.0, shear=0.8, bend=0.12):
        self.nu, self.nv, _ = rest.shape
        self.x = rest.reshape(-1, 3).astype(np.float64).copy()
        self.xp = self.x.copy()
        self.w = inv_mass.reshape(-1).astype(np.float64)
        nu, nv = self.nu, self.nv
        idx = np.arange(nu * nv).reshape(nu, nv)
        cons = []  # list of (i, j, rest_len, stiffness) per colour
        def add(a, b, k):
            a = a.reshape(-1)
            b = b.reshape(-1)
            L = np.linalg.norm(self.x[a] - self.x[b], axis=1)
            cons.append((a, b, L, k))
        for par in (0, 1):
            add(idx[par:-1:2, :], idx[par + 1::2, :], stretch)  # u structural
            add(idx[:, par:-1:2], idx[:, par + 1::2], stretch)  # v structural
        for par in (0, 1):
            add(idx[par:-1:2, :-1], idx[par + 1::2, 1:], shear)
            add(idx[par:-1:2, 1:], idx[par + 1::2, :-1], shear)
        for par in range(4):
            add(idx[par:-2:4, :], idx[par + 2::4, :], bend)
        for par in range(4):
            add(idx[:, par:-2:4], idx[:, par + 2::4], bend)
        self.cons = [c for c in cons if len(c[0])]
        self.idx = idx

    def normals(self):
        X = self.x.reshape(self.nu, self.nv, 3)
        du = np.zeros_like(X)
        dv = np.zeros_like(X)
        du[1:-1] = X[2:] - X[:-2]
        du[0] = X[1] - X[0]
        du[-1] = X[-1] - X[-2]
        dv[:, 1:-1] = X[:, 2:] - X[:, :-2]
        dv[:, 0] = X[:, 1] - X[:, 0]
        dv[:, -1] = X[:, -1] - X[:, -2]
        n = np.cross(du, dv)
        n /= np.linalg.norm(n, axis=2, keepdims=True) + 1e-12
        return n.reshape(-1, 3)

    def step(self, dt, pins_idx, pins_pos, spheres, wind, gravity=9.81, iters=6, damping=0.012,
             lift=0.9, drag=0.10):
        x, xp, w = self.x, self.xp, self.w
        v = (x - xp) / dt
        n = self.normals()
        vrel = wind(x) - v
        vn = np.sum(vrel * n, axis=1, keepdims=True)
        acc = lift * vn * np.abs(vn) * n + drag * vrel
        acc[:, 1] -= gravity
        acc = np.clip(acc, -400, 400)
        newx = x + (x - xp) * (1 - damping) + acc * dt * dt * (w[:, None] > 0)
        self.xp = x.copy()
        x = newx
        if len(pins_idx):
            x[pins_idx] = pins_pos
        for _ in range(iters):
            for a, b, L, k in self.cons:
                d = x[b] - x[a]
                dist = np.linalg.norm(d, axis=1) + 1e-12
                wa = w[a]
                wb = w[b]
                ws = wa + wb
                ok = ws > 0
                c = (dist - L) / np.where(ok, ws, 1)
                corr = (k * c / dist)[:, None] * d
                x[a] += corr * wa[:, None] * ok[:, None]
                x[b] -= corr * wb[:, None] * ok[:, None]
            if len(pins_idx):
                x[pins_idx] = pins_pos
        # collisions with spheres (centre, radius)
        if spheres is not None and len(spheres[0]):
            C, Rr = spheres
            d = x[:, None, :] - C[None, :, :]
            dist = np.linalg.norm(d, axis=2) + 1e-12
            pen = Rr[None, :] - dist
            hit = pen > 0
            if hit.any():
                push = (pen * hit / dist)[:, :, None] * d
                x += np.sum(push, axis=1) * (w[:, None] > 0)
        self.x = x


def surface(X, up=2):
    """bilinear upsample of an (nu, nv, 3) grid by `up` -> fine grid"""
    nu, nv, _ = X.shape
    uu = np.linspace(0, nu - 1, (nu - 1) * up + 1)
    vv = np.linspace(0, nv - 1, (nv - 1) * up + 1)
    i0 = np.clip(np.floor(uu).astype(int), 0, nu - 2)
    j0 = np.clip(np.floor(vv).astype(int), 0, nv - 2)
    fu = (uu - i0)[:, None, None]
    fv = (vv - j0)[None, :, None]
    A = X[i0][:, j0]
    B = X[i0 + 1][:, j0]
    Cc = X[i0][:, j0 + 1]
    D = X[i0 + 1][:, j0 + 1]
    return A * (1 - fu) * (1 - fv) + B * fu * (1 - fv) + Cc * (1 - fu) * fv + D * fu * fv


def mats_to_quats(e1, e2, e3):
    """rows of orthonormal frames (N,3)x3 as matrix columns -> quaternions (N,4) (x,y,z,w)"""
    m00, m10, m20 = e1[:, 0], e1[:, 1], e1[:, 2]
    m01, m11, m21 = e2[:, 0], e2[:, 1], e2[:, 2]
    m02, m12, m22 = e3[:, 0], e3[:, 1], e3[:, 2]
    tr = m00 + m11 + m22
    q = np.zeros((len(e1), 4))
    s = np.sqrt(np.maximum(tr + 1.0, 1e-12)) * 2
    c0 = tr > 0
    q[c0, 3] = 0.25 * s[c0]
    q[c0, 0] = (m21 - m12)[c0] / s[c0]
    q[c0, 1] = (m02 - m20)[c0] / s[c0]
    q[c0, 2] = (m10 - m01)[c0] / s[c0]
    c1 = ~c0 & (m00 > m11) & (m00 > m22)
    s1 = np.sqrt(np.maximum(1.0 + m00 - m11 - m22, 1e-12)) * 2
    q[c1, 3] = (m21 - m12)[c1] / s1[c1]
    q[c1, 0] = 0.25 * s1[c1]
    q[c1, 1] = (m01 + m10)[c1] / s1[c1]
    q[c1, 2] = (m02 + m20)[c1] / s1[c1]
    c2 = ~c0 & ~c1 & (m11 > m22)
    s2 = np.sqrt(np.maximum(1.0 + m11 - m00 - m22, 1e-12)) * 2
    q[c2, 3] = (m02 - m20)[c2] / s2[c2]
    q[c2, 0] = (m01 + m10)[c2] / s2[c2]
    q[c2, 1] = 0.25 * s2[c2]
    q[c2, 2] = (m12 + m21)[c2] / s2[c2]
    c3 = ~c0 & ~c1 & ~c2
    s3 = np.sqrt(np.maximum(1.0 + m22 - m00 - m11, 1e-12)) * 2
    q[c3, 3] = (m10 - m01)[c3] / s3[c3]
    q[c3, 0] = (m02 + m20)[c3] / s3[c3]
    q[c3, 1] = (m12 + m21)[c3] / s3[c3]
    q[c3, 2] = 0.25 * s3[c3]
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    return q


def tiles(X, up=2, thick=0.011, grow=1.12):
    """voxel tiles from particle grid X (nu,nv,3): returns centres (N,3), quats (N,4), sizes (N,3), (iu, iv)"""
    F = surface(X, up)
    c = 0.25 * (F[:-1, :-1] + F[1:, :-1] + F[:-1, 1:] + F[1:, 1:])
    du = 0.5 * ((F[1:, :-1] - F[:-1, :-1]) + (F[1:, 1:] - F[:-1, 1:]))
    dv = 0.5 * ((F[:-1, 1:] - F[:-1, :-1]) + (F[1:, 1:] - F[1:, :-1]))
    lu = np.linalg.norm(du, axis=2)
    lv = np.linalg.norm(dv, axis=2)
    e1 = du / (lu[..., None] + 1e-12)
    e3 = dv - e1 * np.sum(dv * e1, axis=2, keepdims=True)
    e3 /= np.linalg.norm(e3, axis=2, keepdims=True) + 1e-12
    e2 = np.cross(e3, e1)
    nu, nv = c.shape[:2]
    q = mats_to_quats(e1.reshape(-1, 3), e2.reshape(-1, 3), e3.reshape(-1, 3))
    size = np.stack([lu.reshape(-1) * grow, np.full(nu * nv, thick), lv.reshape(-1) * grow], 1)
    iu, iv = np.meshgrid(np.arange(nu), np.arange(nv), indexing='ij')
    return c.reshape(-1, 3), q, size, iu.reshape(-1), iv.reshape(-1), e1.reshape(-1, 3)
