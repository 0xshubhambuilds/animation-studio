"""World space (inside the painting): road through mustard fields toward the sunset, gulmohar trees, a lake,
distant hills. The doorway (B-quad) is at z = 0 facing +Z; ground top at y = 0.05 near the doorway.

Near region uses 5 cm voxels (chunked), mid ring 15 cm, far hills 60 cm.
"""
import numpy as np

from sculpt import vhash

VN = 0.05
VM = 0.15
VF = 0.60
GROUND_Y = 0.05

# road centre-line control points (x, z); riders travel in this order (index increasing = direction of ride)
ROAD_PTS = np.array([[0.5, -150.0], [0.4, -100.0], [0.0, -60.0], [-0.4, -32.0], [0.0, -15.0], [0.3, -8.5],
                     [0.3, -4.8], [0.0, -2.8], [-1.0, -2.05], [-2.6, -1.95], [-4.6, -2.35], [-6.8, -3.6],
                     [-8.8, -6.2], [-10.2, -10.5], [-10.8, -17.0], [-10.4, -25.0], [-9.2, -33.0], [-8.0, -42.0],
                     [-7.8, -52.0], [-8.8, -64.0], [-10.5, -80.0], [-12.0, -100.0], [-13.0, -140.0]])
ROAD_W = 2.6
LAKE_C = np.array([-4.3, -43.0])
LAKE_R = np.array([2.4, 9.0])
WATER_Y = -0.30


def catmull(P, n=40):
    out = []
    for i in range(len(P) - 1):
        p0 = P[max(i - 1, 0)]
        p1 = P[i]
        p2 = P[i + 1]
        p3 = P[min(i + 2, len(P) - 1)]
        for u in np.linspace(0, 1, n, endpoint=False):
            u2, u3 = u * u, u * u * u
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u2 +
                              (-p0 + 3 * p1 - 3 * p2 + p3) * u3))
    out.append(P[-1])
    return np.array(out)


ROAD = catmull(ROAD_PTS, 60)
_seg = np.linalg.norm(np.diff(ROAD, axis=0), axis=1)
ROAD_S = np.concatenate([[0], np.cumsum(_seg)])


def road_point(s):
    """position (x, z) and unit tangent at arc length s"""
    s = np.clip(s, 0, ROAD_S[-1] - 1e-3)
    i = np.searchsorted(ROAD_S, s) - 1
    i = np.clip(i, 0, len(ROAD) - 2)
    u = (s - ROAD_S[i]) / (ROAD_S[i + 1] - ROAD_S[i])
    p = ROAD[i] + (ROAD[i + 1] - ROAD[i]) * u
    tng = ROAD[i + 1] - ROAD[i]
    tng = tng / np.linalg.norm(tng)
    return p, tng


def road_s_of_x(x):
    """arc length where the first straight stretch passes x"""
    for k in range(len(ROAD) - 1):
        if (ROAD[k, 0] - x) * (ROAD[k + 1, 0] - x) <= 0:
            u = (x - ROAD[k, 0]) / (ROAD[k + 1, 0] - ROAD[k, 0])
            return ROAD_S[k] + u * (ROAD_S[k + 1] - ROAD_S[k])
    return 0.0


def road_dist(x, z):
    """distance from (x, z) arrays to the road centre-line (coarse polyline, chunked for memory)"""
    pts = ROAD[::3]
    d = np.full(x.shape, 1e9)
    sarr = np.zeros(x.shape)
    for i in range(len(pts) - 1):
        a = pts[i]
        b = pts[i + 1]
        ab = b - a
        L2 = ab.dot(ab)
        t = np.clip(((x - a[0]) * ab[0] + (z - a[1]) * ab[1]) / L2, 0, 1)
        dx = x - (a[0] + ab[0] * t)
        dz = z - (a[1] + ab[1] * t)
        dd = np.sqrt(dx * dx + dz * dz)
        m = dd < d
        d = np.where(m, dd, d)
    return d


def vnoise(x, z, scale, seed):
    xs = x / scale
    zs = z / scale
    xi = np.floor(xs)
    zi = np.floor(zs)
    fx = xs - xi
    fz = zs - zi
    def h(a, b):
        return vhash(a, b * 0 + 7.0, b, seed)
    ux = fx * fx * (3 - 2 * fx)
    uz = fz * fz * (3 - 2 * fz)
    a = h(xi, zi)
    b = h(xi + 1, zi)
    c = h(xi, zi + 1)
    d = h(xi + 1, zi + 1)
    return a + (b - a) * ux + (c - a) * uz + (a - b - c + d) * ux * uz


def height(x, z):
    """terrain surface height (top of ground)"""
    d = road_dist(x, z)
    n = (vnoise(x, z, 9.0, 1) - 0.5) * 0.9 + (vnoise(x, z, 3.0, 2) - 0.5) * 0.25
    far = np.clip((d - 4.0) / 18.0, 0, 1)
    h = GROUND_Y + n * far * 1.0 + far * 0.15
    # gentle hill to the far left
    h += 3.5 * np.exp(-(((x + 45) / 22) ** 2 + ((z + 40) / 30) ** 2))
    # lake basin
    e = ((x - LAKE_C[0]) / LAKE_R[0]) ** 2 + ((z - LAKE_C[1]) / LAKE_R[1]) ** 2
    basin = np.clip(1.25 - e, 0, 1)
    h = h - basin * 0.9
    # road bed: flatten to GROUND_Y with a slight crown
    road = np.clip(1 - (d - ROAD_W * 0.5) / 1.2, 0, 1)
    h = h * (1 - road) + (GROUND_Y + 0.0) * road
    return h


def palette(M):
    P = {}
    P['road'] = M.add('road', '#8a5a3c', jitter=0.10)
    P['road2'] = M.add('road2', '#9b6a47', jitter=0.10)
    P['rut'] = M.add('rut', '#6e452e', jitter=0.08)
    P['stone'] = M.add('road_stone', '#b8a89a', jitter=0.08)
    P['grass'] = M.add('w_grass', '#5d8a35', jitter=0.12)
    P['grass2'] = M.add('w_grass2', '#78a043', jitter=0.12)
    P['grass3'] = M.add('w_grass3', '#4a7029', jitter=0.10)
    P['dry'] = M.add('w_dry', '#a39a4a', jitter=0.10)
    P['soil'] = M.add('w_soil', '#6b4a32', jitter=0.10)
    P['stalk'] = M.add('stalk', '#5b8a2e', jitter=0.10)
    P['must'] = M.add('mustard', '#f2c418', jitter=0.10)
    P['must2'] = M.add('mustard2', '#e6a812', jitter=0.10)
    P['must3'] = M.add('mustard3', '#ffd84a', jitter=0.08)
    P['bark'] = M.add('bark', '#5a3b2a', jitter=0.08)
    P['bark2'] = M.add('bark2', '#4a3022', jitter=0.08)
    P['gul'] = M.add('gulmohar', '#ef4a1e', jitter=0.10)
    P['gul2'] = M.add('gulmohar2', '#ff7a26', jitter=0.10)
    P['gul3'] = M.add('gulmohar3', '#c82214', jitter=0.10)
    P['gleaf'] = M.add('gul_leaf', '#4f7a2a', jitter=0.10)
    P['tree'] = M.add('tree_leaf', '#3d6b2c', jitter=0.12)
    P['tree2'] = M.add('tree_leaf2', '#557f33', jitter=0.12)
    P['water'] = M.add('water', '#2d5a6b', kind=4, jitter=0.0, bevel=0.0)
    P['reed'] = M.add('reed', '#7c8a3a', jitter=0.10)
    P['sand'] = M.add('sand', '#b99a6b', jitter=0.08)
    P['flw'] = M.add('w_flw', '#f6f0e4', jitter=0.05)
    P['flp'] = M.add('w_flp', '#e07aa8', jitter=0.05)
    P['hill1'] = M.add('hill1', '#7a5f7d', jitter=0.06)
    P['hill2'] = M.add('hill2', '#5d4a6c', jitter=0.06)
    P['hill3'] = M.add('hill3', '#8d6a7a', jitter=0.06)
    P['pole'] = M.add('pole', '#6b5a4c', jitter=0.06)
    P['wire'] = M.add('w_wire', '#2a2522', jitter=0.0)
    P['wall'] = M.add('w_wall', '#e3cfae', jitter=0.06)
    P['roof'] = M.add('w_roof', '#a8513a', jitter=0.08)
    P['temple'] = M.add('w_temple', '#f0e2c8', jitter=0.05)
    P['flag'] = M.add('w_flag', '#ff7a1a', jitter=0.03)
    return P
