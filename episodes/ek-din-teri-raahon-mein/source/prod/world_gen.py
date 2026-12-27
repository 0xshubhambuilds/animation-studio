"""Generate world voxel models: near chunks (5 cm), mid ring (15 cm), far hills (60 cm), trees, reeds."""
import numpy as np

import world as W
from sculpt import Part, sd_capsule, sd_ellipsoid, sd_sphere, vhash

CH = 256  # columns per chunk side


def near_region():
    return (-24.0, 22.0, -118.0, 6.0)


def gen_near_chunk(P, x0, z0, vs=W.VN, maxd=13.0, seed=0):
    n = CH
    xs = x0 + (np.arange(n) + 0.5) * vs
    zs = z0 + (np.arange(n) + 0.5) * vs
    X, Z = np.meshgrid(xs, zs, indexing='ij')
    d = W.road_dist(X, Z)
    if d.min() > maxd:
        return None
    h = W.height(X, Z)
    keep = d < maxd
    ky = np.floor(h / vs).astype(int)
    pad = np.pad(ky, 1, mode='edge')
    kmin = np.minimum.reduce([pad[1:-1, 1:-1], pad[:-2, 1:-1], pad[2:, 1:-1], pad[1:-1, :-2], pad[1:-1, 2:]])
    y_lo = int(kmin[keep].min()) - 2
    y_hi = int(ky[keep].max()) + 26
    ny = y_hi - y_lo
    mats = np.zeros((n, ny, n), np.uint16)
    # surface classification
    hz = vhash(X, X * 0 + 1.0, Z, 3 + seed)
    e_lake = ((X - W.LAKE_C[0]) / W.LAKE_R[0]) ** 2 + ((Z - W.LAKE_C[1]) / W.LAKE_R[1]) ** 2
    road_edge = W.ROAD_W * 0.5 + (W.vnoise(X, Z, 0.8, 5) - 0.5) * 0.35
    is_road = d < road_edge
    verge = (d >= road_edge) & (d < road_edge + 1.6 + (W.vnoise(X, Z, 1.7, 6) - 0.5) * 0.8)
    lake_shore = (e_lake < 1.35) & ~is_road
    field = ~is_road & ~verge & ~lake_shore & keep
    patch = W.vnoise(X, Z, 6.0, 7)
    field &= patch > 0.28  # a few grassy clearings
    top = np.where(hz < 0.5, P['grass'], np.where(hz < 0.8, P['grass2'], P['grass3']))
    # road surface: ruts, pebbles, colour noise
    # signed offset from road centre: approximate with nearest-point side via cross product
    rn = W.vnoise(X, Z, 1.1, 8)
    road_m = np.where(rn < 0.5, P['road'], P['road2'])
    rut = is_road & (np.abs(d - 0.62) < 0.09)
    road_m = np.where(rut, P['rut'], road_m)
    road_m = np.where(is_road & (hz > 0.985), P['stone'], road_m)
    top = np.where(is_road, road_m, top)
    top = np.where(lake_shore & (e_lake > 0.9), P['sand'], top)
    top = np.where(lake_shore & (e_lake <= 0.9), P['soil'], top)
    top = np.where(field, np.where(hz < 0.5, P['soil'], P['grass3']), top)
    # vectorised column fill
    jj = np.arange(ny)[None, :, None] + y_lo  # absolute voxel y index
    col_top = ky[:, None, :]
    col_bot = (kmin - 1)[:, None, :]
    fill = (jj <= col_top) & (jj >= col_bot) & keep[:, None, :]
    under = np.where(is_road, P['rut'], P['soil'])
    mats[fill] = np.broadcast_to(under[:, None, :], fill.shape)[fill]
    topm = (jj == col_top) & keep[:, None, :]
    mats[topm] = np.broadcast_to(top[:, None, :], topm.shape)[topm]
    # grass tufts on verges and clearings
    tuft = (verge | (~is_road & ~field & ~lake_shore)) & keep & (hz > 0.55)
    th = (vhash(X, X * 0 + 2.0, Z, 9 + seed) * 3.2).astype(int)
    for k in range(1, 4):
        m = tuft & (th >= k)
        yy = ky + k - y_lo
        ok = m & (yy < ny)
        mats[np.nonzero(ok)[0], yy[ok], np.nonzero(ok)[1]] = np.where(k == 3, P['grass2'], P['grass'])
    # wild flowers
    fl = verge & keep & (hz > 0.992)
    yy = ky + 1 - y_lo
    ok = fl & (yy < ny)
    mats[np.nonzero(ok)[0], yy[ok], np.nonzero(ok)[1]] = np.where(vhash(X, X, Z, 4)[ok] < 0.5, P['flw'], P['flp'])
    # mustard plants: one per 3x3 column cell with jitter; leafy lower half, branched flower heads on top
    gi = np.arange(0, n, 3)
    GX, GZ = np.meshgrid(gi, gi, indexing='ij')
    jx = (vhash(X[GX, GZ], X[GX, GZ] * 0 + 3.0, Z[GX, GZ], 11 + seed) * 3).astype(int)
    jz = (vhash(X[GX, GZ], X[GX, GZ] * 0 + 4.0, Z[GX, GZ], 12 + seed) * 3).astype(int)
    px = np.clip(GX + jx, 0, n - 1)
    pz = np.clip(GZ + jz, 0, n - 1)
    pf = field[px, pz]
    px, pz = px[pf], pz[pf]
    if len(px):
        rr = vhash(X[px, pz], X[px, pz] * 0 + 6.0, Z[px, pz], 14 + seed)
        r2 = vhash(X[px, pz], X[px, pz] * 0 + 7.0, Z[px, pz], 15 + seed)
        hh = 10 + (vhash(X[px, pz], X[px, pz] * 0 + 5.0, Z[px, pz], 13 + seed) * 6).astype(int)  # 0.5-0.8 m
        base = ky[px, pz] - y_lo
        for k in range(1, 17):
            m = k < hh
            yy = base + k
            ok = m & (yy < ny)
            mats[px[ok], yy[ok], pz[ok]] = P['stalk']
        # leaves: broad clumps around the stalk in the lower 60%
        for (dx, dz) in [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1)]:
            for lev in (2, 4, 6):
                xx = np.clip(px + dx, 0, n - 1)
                zz = np.clip(pz + dz, 0, n - 1)
                yy = base + lev + ((rr * 7 + dx * 3 + dz) % 2).astype(int)
                ok = (yy < ny) & (lev < hh * 0.65) & (((rr * 13 + lev + dx + 2 * dz) % 3) < 2)
                mats[xx[ok], yy[ok], zz[ok]] = np.where(r2[ok] < 0.5, P['grass3'], P['stalk'])
        # flower heads: domed cluster radius ~2 voxels with florets
        col = np.where(rr < 0.33, P['must'], np.where(rr < 0.66, P['must2'], P['must3']))
        for dx in (-2, -1, 0, 1, 2):
            for dz in (-2, -1, 0, 1, 2):
                for dy in (-2, -1, 0, 1):
                    dd = dx * dx + dz * dz + (dy * 1.6) ** 2
                    if dd > 5.2:
                        continue
                    xx = np.clip(px + dx, 0, n - 1)
                    zz = np.clip(pz + dz, 0, n - 1)
                    yy = base + hh + dy
                    ok = (yy < ny) & (yy >= 0)
                    if dd > 2.2:
                        ok &= ((rr * 31 + dx * 7 + dz * 3 + dy) % 4) < 2.6
                    mats[xx[ok], yy[ok], zz[ok]] = np.where(((r2 * 17 + dx + dz) % 5)[ok] < 1, P['must3'], col[ok])
    lo = np.array([x0, y_lo * vs, z0])
    return mats, lo


def gen_mid_chunk(P, x0, z0, vs=W.VM, n=256, inner=11.5, outer=95.0, seed=0):
    xs = x0 + (np.arange(n) + 0.5) * vs
    zs = z0 + (np.arange(n) + 0.5) * vs
    X, Z = np.meshgrid(xs, zs, indexing='ij')
    d = W.road_dist(X, Z)
    keep = (d >= inner) & (d < outer)
    if not keep.any():
        return None
    h = W.height(X, Z)
    ky = np.floor(h / vs).astype(int)
    pad = np.pad(ky, 1, mode='edge')
    kmin = np.minimum.reduce([pad[1:-1, 1:-1], pad[:-2, 1:-1], pad[2:, 1:-1], pad[1:-1, :-2], pad[1:-1, 2:]])
    y_lo = int(kmin[keep].min()) - 2
    y_hi = int(ky[keep].max()) + 9
    ny = y_hi - y_lo
    mats = np.zeros((n, ny, n), np.uint16)
    hz = vhash(X, X * 0 + 1.0, Z, 21 + seed)
    patch = W.vnoise(X, Z, 14.0, 22)
    fieldy = patch > 0.42
    e_lake = ((X - W.LAKE_C[0]) / W.LAKE_R[0]) ** 2 + ((Z - W.LAKE_C[1]) / W.LAKE_R[1]) ** 2
    top = np.where(hz < 0.5, P['grass'], P['grass3'])
    top = np.where(fieldy, np.where(hz < 0.6, P['must'], P['must2']), top)
    top = np.where(e_lake < 1.35, P['sand'], top)
    jj = np.arange(ny)[None, :, None] + y_lo
    fill = (jj <= ky[:, None, :]) & (jj >= (kmin - 1)[:, None, :]) & keep[:, None, :]
    mats[fill] = P['soil']
    topm = (jj == ky[:, None, :]) & keep[:, None, :]
    mats[topm] = np.broadcast_to(top[:, None, :], topm.shape)[topm]
    # flower bumps in yellow fields, bushes in green areas
    bump = keep & fieldy & (hz > 0.55)
    yy = ky + 1 - y_lo
    ok = bump & (yy < ny)
    mats[np.nonzero(ok)[0], yy[ok], np.nonzero(ok)[1]] = np.where(hz[ok] > 0.8, P['must3'], P['must'])
    bush = keep & ~fieldy & (hz > 0.93) & (e_lake > 1.35)
    for k in range(1, 3):
        yy = ky + k - y_lo
        ok = bush & (yy < ny)
        mats[np.nonzero(ok)[0], yy[ok], np.nonzero(ok)[1]] = P['tree2']
    return mats, np.array([x0, y_lo * vs, z0])


def gen_hills(P, vs=W.VF):
    """far hills ridges at the horizon (toward -Z), 60 cm voxels, 3 layers"""
    out = []
    rng = np.random.default_rng(9)
    for layer, (zc, amp, col, xspan) in enumerate([(-190, 14, P['hill3'], 260), (-260, 26, P['hill1'], 360),
                                                   (-340, 40, P['hill2'], 460)]):
        nx = int(xspan / vs)
        nz = int(60 / vs)
        xs = -xspan / 2 + (np.arange(nx) + 0.5) * vs
        zs = zc - 30 + (np.arange(nz) + 0.5) * vs
        X, Z = np.meshgrid(xs, zs, indexing='ij')
        prof = (np.sin(X / 23 + layer) * 0.5 + 0.5) * 0.6 + (np.sin(X / 9.3 + 2 * layer) * 0.5 + 0.5) * 0.25 + \
            (np.sin(X / 51 + 1.7 * layer) * 0.5 + 0.5) * 0.45
        ridge = np.exp(-((Z - zc) / 14.0) ** 2)
        h = amp * prof * ridge - 2.0
        ky = np.floor(h / vs).astype(int)
        ny = int(ky.max()) + 2
        y_lo = -3
        mats = np.zeros((nx, ny - y_lo, nz), np.uint16)
        jj = np.arange(ny - y_lo)[None, :, None] + y_lo
        fill = (jj <= ky[:, None, :]) & (jj >= ky[:, None, :] - 3)
        mats[fill] = col
        out.append((mats, np.array([-xspan / 2, y_lo * vs, zc - 30]), vs))
    return out


def gulmohar(P, seed, vs=0.05):
    rng = np.random.default_rng(seed)
    p = Part((-3.6, 0.0, -3.6), (3.6, 6.4, 3.6), vs, 'gulmohar')
    X, Y, Z = p.P()
    # trunk + main branches
    p.put(sd_capsule(p.P(), (0, 0, 0), (0.1, 2.6, 0.05), 0.16, 0.11) <= 0, P['bark'])
    tips = []
    for k in range(6):
        a = k * 2 * np.pi / 6 + rng.uniform(-0.3, 0.3)
        r = rng.uniform(1.8, 2.8)
        tip = np.array([r * np.cos(a), rng.uniform(3.9, 4.8), r * np.sin(a)])
        p.put(sd_capsule(p.P(), (0.1, 2.4, 0.05), tip, 0.09, 0.04) <= 0, P['bark2'])
        tips.append(tip)
    # umbrella canopy: flattened clusters at branch tips + crown
    canopy = np.zeros(p.mats.shape, bool)
    for tip in tips + [np.array([0.0, 4.9, 0.0])]:
        for _ in range(5):
            c = tip + rng.normal(0, [0.55, 0.22, 0.55])
            canopy |= sd_ellipsoid(p.P(), c, (rng.uniform(0.7, 1.1), rng.uniform(0.35, 0.55),
                                              rng.uniform(0.7, 1.1))) <= 0
    h = vhash(X, Y, Z, seed)
    canopy &= h > 0.34  # airy
    col = np.where(h < 0.52, P['gul'], np.where(h < 0.70, P['gul2'], np.where(h < 0.84, P['gleaf'], P['gul3'])))
    col = np.where((Y > 4.6) & (h > 0.8), P['gul2'], col)
    p.put(canopy & (p.mats == 0), col.astype(np.uint16))
    return p


def round_tree(P, seed, vs=0.08):
    rng = np.random.default_rng(seed)
    p = Part((-3.2, 0.0, -3.2), (3.2, 7.5, 3.2), vs, 'tree')
    X, Y, Z = p.P()
    p.put(sd_capsule(p.P(), (0, 0, 0), (0, 3.0, 0), 0.22, 0.15) <= 0, P['bark'])
    canopy = np.zeros(p.mats.shape, bool)
    for _ in range(22):
        c = np.array([rng.normal(0, 1.1), rng.uniform(3.4, 6.0), rng.normal(0, 1.1)])
        canopy |= sd_ellipsoid(p.P(), c, (rng.uniform(0.6, 1.2), rng.uniform(0.45, 0.8), rng.uniform(0.6, 1.2))) <= 0
    for k in range(5):
        a = k * 1.25 + rng.uniform(0, 0.5)
        tip = np.array([1.4 * np.cos(a), rng.uniform(3.6, 4.6), 1.4 * np.sin(a)])
        p.put(sd_capsule(p.P(), (0, 2.6, 0), tip, 0.09, 0.05) <= 0, P['bark'])
    h = vhash(X, Y, Z, seed + 1)
    canopy &= h > 0.30
    p.put(canopy & (p.mats == 0), np.where(h < 0.62, P['tree'], P['tree2']).astype(np.uint16))
    return p


def reeds(P, vs=0.05):
    """reed clumps around the lake edge (one model, placed in world coords)"""
    e0 = W.LAKE_C
    p = Part((e0[0] - W.LAKE_R[0] - 1, W.WATER_Y - 0.3, e0[1] - W.LAKE_R[1] - 1),
             (e0[0] + W.LAKE_R[0] + 1, W.WATER_Y + 1.3, e0[1] + W.LAKE_R[1] + 1), vs, 'reeds')
    X, Y, Z = p.P()
    e = ((X - e0[0]) / W.LAKE_R[0]) ** 2 + ((Z - e0[1]) / W.LAKE_R[1]) ** 2
    ring = (e > 0.78) & (e < 1.02)
    h2 = vhash(X, Y * 0, Z, 31)
    stem = ring & (h2 > 0.86)
    hh = W.WATER_Y + 0.4 + vhash(X, Y * 0, Z, 32) * 0.8
    gy = W.height(X[:, :1, :], Z[:, :1, :])
    p.put(stem & (Y < hh) & (Y > gy - 0.1), P['reed'])
    p.put(stem & (Y < hh) & (Y > hh - 0.15) & (vhash(X, Y * 0, Z, 33) > 0.5), P['bark'])
    return p
