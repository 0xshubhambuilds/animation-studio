"""Voxel sculpting: SDF primitives evaluated on voxel-centre lattices, painted into uint16 material grids.

All parts of one character share the same lattice (origin 0, voxel size vs) so that the rest pose is seamless.
Coordinates in metres, +Y up, characters face +Z.
"""
import numpy as np


class Part:
    def __init__(self, lo, hi, vs, name=''):
        lo = np.floor(np.asarray(lo, float) / vs) * vs
        hi = np.ceil(np.asarray(hi, float) / vs) * vs
        self.lo = lo
        self.vs = vs
        self.n = np.maximum(1, np.round((hi - lo) / vs).astype(int))
        self.mats = np.zeros(tuple(self.n), np.uint16)
        self.name = name
        ax = [lo[i] + (np.arange(self.n[i]) + 0.5) * vs for i in range(3)]
        self.X, self.Y, self.Z = np.meshgrid(ax[0], ax[1], ax[2], indexing='ij')

    def put(self, mask, mat):
        if np.isscalar(mat):
            self.mats[mask] = mat
        else:
            self.mats[mask] = mat[mask]

    def put_empty_only(self, mask, mat):
        m = mask & (self.mats == 0)
        self.put(m, mat)

    def erase(self, mask):
        self.mats[mask] = 0

    def solid(self):
        return self.mats > 0

    def shell(self):
        """voxels with at least one empty 6-neighbour"""
        s = self.mats > 0
        p = np.pad(s, 1)
        inner = (p[2:, 1:-1, 1:-1] & p[:-2, 1:-1, 1:-1] & p[1:-1, 2:, 1:-1] & p[1:-1, :-2, 1:-1] &
                 p[1:-1, 1:-1, 2:] & p[1:-1, 1:-1, :-2])
        return s & ~inner

    def surface_paint(self, mask, mat):
        """paint only exposed voxels within mask"""
        sh = self.shell()
        self.put(mask & sh, mat)

    def P(self):
        return self.X, self.Y, self.Z


# ---------------------------------------------------------------- SDFs (vectorised on lattice arrays)
def sd_sphere(P, c, r):
    X, Y, Z = P
    return np.sqrt((X - c[0]) ** 2 + (Y - c[1]) ** 2 + (Z - c[2]) ** 2) - r


def sd_ellipsoid(P, c, rad):
    X, Y, Z = P
    rx, ry, rz = rad
    k0 = np.sqrt(((X - c[0]) / rx) ** 2 + ((Y - c[1]) / ry) ** 2 + ((Z - c[2]) / rz) ** 2)
    return (k0 - 1.0) * min(rad)


def sd_box(P, c, h, r=0.0):
    X, Y, Z = P
    qx = np.abs(X - c[0]) - (h[0] - r)
    qy = np.abs(Y - c[1]) - (h[1] - r)
    qz = np.abs(Z - c[2]) - (h[2] - r)
    out = np.sqrt(np.maximum(qx, 0) ** 2 + np.maximum(qy, 0) ** 2 + np.maximum(qz, 0) ** 2)
    ins = np.minimum(np.maximum(qx, np.maximum(qy, qz)), 0)
    return out + ins - r


def sd_capsule(P, a, b, ra, rb=None):
    """round cone between a (radius ra) and b (radius rb)"""
    if rb is None:
        rb = ra
    X, Y, Z = P
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    ba = b - a
    L2 = ba.dot(ba)
    px, py, pz = X - a[0], Y - a[1], Z - a[2]
    h = np.clip((px * ba[0] + py * ba[1] + pz * ba[2]) / L2, 0, 1)
    dx, dy, dz = px - ba[0] * h, py - ba[1] * h, pz - ba[2] * h
    return np.sqrt(dx * dx + dy * dy + dz * dz) - (ra + (rb - ra) * h)


def seg_t(P, a, b):
    """parameter along segment a->b (unclamped)"""
    X, Y, Z = P
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    ba = b - a
    return ((X - a[0]) * ba[0] + (Y - a[1]) * ba[1] + (Z - a[2]) * ba[2]) / ba.dot(ba)


def sd_cyl_y(P, c, r, h):
    """vertical cylinder centred at c, radius r, half-height h"""
    X, Y, Z = P
    d_r = np.sqrt((X - c[0]) ** 2 + (Z - c[2]) ** 2) - r
    d_y = np.abs(Y - c[1]) - h
    return np.minimum(np.maximum(d_r, d_y), 0) + np.sqrt(np.maximum(d_r, 0) ** 2 + np.maximum(d_y, 0) ** 2)


def sd_cyl_axis(P, a, b, r):
    X, Y, Z = P
    t = seg_t(P, a, b)
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    ba = b - a
    L = np.linalg.norm(ba)
    cx, cy, cz = a[0] + ba[0] * t, a[1] + ba[1] * t, a[2] + ba[2] * t
    dr = np.sqrt((X - cx) ** 2 + (Y - cy) ** 2 + (Z - cz) ** 2) - r
    dy = (np.abs(t - 0.5) - 0.5) * L
    return np.minimum(np.maximum(dr, dy), 0) + np.sqrt(np.maximum(dr, 0) ** 2 + np.maximum(dy, 0) ** 2)


def sd_torus_z(P, c, R, r):
    """torus in the XY plane (axis along Z) -- e.g. wheels facing sideways use x-axis variant"""
    X, Y, Z = P
    q = np.sqrt((X - c[0]) ** 2 + (Y - c[1]) ** 2) - R
    return np.sqrt(q * q + (Z - c[2]) ** 2) - r


def sd_torus_x(P, c, R, r):
    X, Y, Z = P
    q = np.sqrt((Z - c[2]) ** 2 + (Y - c[1]) ** 2) - R
    return np.sqrt(q * q + (X - c[0]) ** 2) - r


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def rotate_pts(P, c, axis, ang):
    """rotate lattice points about point c (inverse-rotate to evaluate rotated shapes)"""
    X, Y, Z = P
    a = np.asarray(axis, float)
    a /= np.linalg.norm(a)
    x, y, z = X - c[0], Y - c[1], Z - c[2]
    ca, sa = np.cos(-ang), np.sin(-ang)
    dot = x * a[0] + y * a[1] + z * a[2]
    cx = a[1] * z - a[2] * y
    cy = a[2] * x - a[0] * z
    cz = a[0] * y - a[1] * x
    rx = x * ca + cx * sa + a[0] * dot * (1 - ca)
    ry = y * ca + cy * sa + a[1] * dot * (1 - ca)
    rz = z * ca + cz * sa + a[2] * dot * (1 - ca)
    return rx + c[0], ry + c[1], rz + c[2]


def front_layer(part, depth=1, axis_sign=1):
    """boolean grid: the first `depth` solid voxels seen from +Z (axis_sign=1) along each (x, y) column"""
    s = part.mats > 0
    nz = s.shape[2]
    out = np.zeros_like(s)
    if axis_sign > 0:
        idx = np.where(s.any(axis=2), nz - 1 - np.argmax(s[:, :, ::-1], axis=2), -1)
        step = -1
    else:
        idx = np.where(s.any(axis=2), np.argmax(s, axis=2), -1)
        step = 1
    ii, jj = np.nonzero(idx >= 0)
    for d in range(depth):
        kk = idx[ii, jj] + step * d
        ok = (kk >= 0) & (kk < nz)
        out[ii[ok], jj[ok], kk[ok]] = True
    return out & s


def vhash(X, Y, Z, seed=0):
    """deterministic per-voxel hash in [0,1) from voxel centre coordinates"""
    a = np.round(X * 1000).astype(np.int64)
    b = np.round(Y * 1000).astype(np.int64)
    c = np.round(Z * 1000).astype(np.int64)
    h = (a * 73856093) ^ (b * 19349663) ^ (c * 83492791) ^ (seed * 2654435761)
    h = (h ^ (h >> 13)) * 1274126177
    h = h ^ (h >> 16)
    return (h & 0xFFFFFF) / float(0x1000000)
