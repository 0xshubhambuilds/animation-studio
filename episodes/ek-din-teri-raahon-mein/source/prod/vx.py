"""Python side of the voxel pipeline: materials, models, quaternions, per-frame scene files.

File formats match vox/src/scene.rs (little-endian).
"""
import json
import struct

import numpy as np

# ----------------------------------------------------------------- colours / materials
def hexrgb(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


class Materials:
    """Global material table. Index 0 is 'empty'."""

    def __init__(self):
        self.items = [dict(albedo=[0, 0, 0])]
        self.names = {}

    def add(self, name, color, kind=0, emit=(0, 0, 0), rough=0.5, jitter=0.06, spec=0.0, bevel=0.14):
        if name in self.names:
            return self.names[name]
        c = hexrgb(color) if isinstance(color, str) else tuple(color)
        self.items.append(dict(albedo=list(map(float, c)), kind=int(kind), emit=list(map(float, emit)),
                               rough=float(rough), jitter=float(jitter), spec=float(spec), bevel=float(bevel)))
        i = len(self.items) - 1
        self.names[name] = i
        return i

    def __getitem__(self, name):
        return self.names[name]

    def save(self, path):
        with open(path, 'w') as f:
            json.dump(self.items, f)


# ----------------------------------------------------------------- models
class Model:
    """Dense uint16 material grid (x, y, z) with optional appear/vanish times in ms."""

    def __init__(self, mats, app=None, van=None, name='', org=(0, 0, 0)):
        self.org = tuple(int(v) for v in org)
        self.mats = np.ascontiguousarray(mats, dtype=np.uint16)
        self.app = None if app is None else np.ascontiguousarray(app, dtype=np.uint16)
        self.van = None if van is None else np.ascontiguousarray(van, dtype=np.uint16)
        self.name = name

    @property
    def dims(self):
        return self.mats.shape


def write_models(path, models):
    with open(path, 'wb') as f:
        f.write(struct.pack('<II', 0x324d5856, len(models)))
        for m in models:
            dx, dy, dz = m.mats.shape
            assert max(dx, dy, dz) < 65535
            xs, ys, zs = np.nonzero(m.mats)
            flags = (1 if m.app is not None else 0) | (2 if m.van is not None else 0)
            f.write(struct.pack('<IIIII', dx, dy, dz, flags, len(xs)))
            f.write(struct.pack('<iii', *m.org))
            for a in (xs, ys, zs):
                f.write(a.astype('<u2').tobytes())
            f.write(m.mats[xs, ys, zs].astype('<u2').tobytes())
            if m.app is not None:
                f.write(m.app[xs, ys, zs].astype('<u2').tobytes())
            if m.van is not None:
                f.write(m.van[xs, ys, zs].astype('<u2').tobytes())


# ----------------------------------------------------------------- quaternions (x, y, z, w)
def q_axis(axis, ang):
    a = np.asarray(axis, float)
    a = a / np.linalg.norm(a)
    s = np.sin(ang / 2)
    return np.array([a[0] * s, a[1] * s, a[2] * s, np.cos(ang / 2)])


def q_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return np.array([aw * bx + ax * bw + ay * bz - az * by,
                     aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw,
                     aw * bw - ax * bx - ay * by - az * bz])


def q_rot(q, v):
    q = np.asarray(q, float)
    v = np.asarray(v, float)
    u = q[:3]
    t = 2 * np.cross(u, v)
    return v + q[3] * t + np.cross(u, t)


def q_from_mat(m):
    m = np.asarray(m, float)
    tr = m[0, 0] + m[1, 1] + m[2, 2]
    if tr > 0:
        s = np.sqrt(tr + 1.0) * 2
        w = 0.25 * s
        x = (m[2, 1] - m[1, 2]) / s
        y = (m[0, 2] - m[2, 0]) / s
        z = (m[1, 0] - m[0, 1]) / s
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = np.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        w = (m[2, 1] - m[1, 2]) / s
        x = 0.25 * s
        y = (m[0, 1] + m[1, 0]) / s
        z = (m[0, 2] + m[2, 0]) / s
    elif m[1, 1] > m[2, 2]:
        s = np.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        w = (m[0, 2] - m[2, 0]) / s
        x = (m[0, 1] + m[1, 0]) / s
        y = 0.25 * s
        z = (m[1, 2] + m[2, 1]) / s
    else:
        s = np.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
        w = (m[1, 0] - m[0, 1]) / s
        x = (m[0, 2] + m[2, 0]) / s
        y = (m[1, 2] + m[2, 1]) / s
        z = 0.25 * s
    q = np.array([x, y, z, w])
    return q / np.linalg.norm(q)


def q_to_mat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def look_at(pos, target, up=(0, 1, 0)):
    """Camera quaternion: camera looks along local -Z, +Y up."""
    f = np.asarray(target, float) - np.asarray(pos, float)
    f /= np.linalg.norm(f)
    r = np.cross(f, up)
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    m = np.stack([r, u, -f], axis=1)
    return q_from_mat(m)


def q_slerp(a, b, t):
    a = np.asarray(a, float)
    b = np.asarray(b, float)
    d = np.dot(a, b)
    if d < 0:
        b = -b
        d = -d
    if d > 0.9995:
        q = a + (b - a) * t
        return q / np.linalg.norm(q)
    th = np.arccos(np.clip(d, -1, 1))
    return (np.sin((1 - t) * th) * a + np.sin(t * th) * b) / np.sin(th)


QID = np.array([0.0, 0.0, 0.0, 1.0])


# ----------------------------------------------------------------- env / frames
def env(sun_dir=(0.6, 0.15, -0.4), sun_rgb=(9, 6, 3.5), sun_ang=0.03, zenith='#2e3a7a', horizon='#ffb27a',
        ground='#5a4a6a', glow=(1.6, 0.8, 0.35), haze='#ffc49a', haze_dens=0.0, haze_falloff=0.05, haze_h0=0.0,
        cloud=(0.0, 0.002, 1.0, 1200.0), exposure=0.0, sky_scale=1.0, horizon_lin=None):
    def lin(c):
        c = hexrgb(c) if isinstance(c, str) else c
        return [((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92 for x in c]
    sd = np.asarray(sun_dir, float)
    sd = sd / np.linalg.norm(sd)
    return dict(sun_dir=sd, sun_rgb=np.asarray(sun_rgb, float), sun_ang=sun_ang, zenith=lin(zenith),
                horizon=lin(horizon) if horizon_lin is None else horizon_lin, ground=lin(ground),
                glow=np.asarray(glow, float), haze=lin(haze), haze_dens=haze_dens, haze_falloff=haze_falloff,
                haze_h0=haze_h0, cloud=list(cloud), exposure=exposure, sky_scale=sky_scale)


def _env_bytes(e):
    vals = (list(e['sun_dir']) + list(e['sun_rgb']) + [e['sun_ang']] + list(e['zenith']) + list(e['horizon']) +
            list(e['ground']) + list(e['glow']) + list(e['haze']) + [e['haze_dens'], e['haze_falloff'],
                                                                      e['haze_h0']] + list(e['cloud']) +
            [e['exposure'], e['sky_scale']])
    assert len(vals) == 31, len(vals)
    return struct.pack('<31f', *vals)


INST_DT = np.dtype([('model', '<u4'), ('space', '<u4'), ('flags', '<u4'), ('q0', '<f4', 4), ('t0', '<f4', 3),
                    ('s0', '<f4'), ('q1', '<f4', 4), ('t1', '<f4', 3), ('s1', '<f4'), ('clip', '<f4', 4)])
BOX_DT = np.dtype([('mat', '<u4'), ('space', '<u4'), ('flags', '<u4'), ('win', '<u4'), ('size', '<f4', 3), ('q0', '<f4', 4),
                   ('t0', '<f4', 3), ('q1', '<f4', 4), ('t1', '<f4', 3), ('clip', '<f4', 4)])
LIGHT_DT = np.dtype([('space', '<u4'), ('pos', '<f4', 3), ('rgb', '<f4', 3), ('radius', '<f4')])

F_NOSHADOW, F_NOCAM, F_SLERP, F_NOBEVEL = 1, 2, 4, 8


def inst(model, xf0, xf1=None, space=0, flags=0, clip=(0, 0, 0, 0)):
    """xf = (q, t, s). Returns a numpy record."""
    if xf1 is None:
        xf1 = xf0
    r = np.zeros((), INST_DT)
    r['model'] = model
    r['space'] = space
    r['flags'] = flags
    r['q0'], r['t0'], r['s0'] = xf0
    r['q1'], r['t1'], r['s1'] = xf1
    r['clip'] = clip
    return r


def boxes(mat, size, q0, t0, q1=None, t1=None, space=0, flags=0, app_ms=0, van_ms=0, clip=(0, 0, 0, 0)):
    """Vectorised box records. size (N,3) or (3,), q (N,4), t (N,3).
    app_ms/van_ms: visible for app <= t_ms < van (van 0 = never vanish); scalars or (N,) arrays."""
    t0 = np.atleast_2d(np.asarray(t0, np.float32))
    n = len(t0)
    r = np.zeros(n, BOX_DT)
    r['mat'] = mat
    r['space'] = space
    r['flags'] = flags
    r['win'] = (np.asarray(app_ms, np.int64) & 0xffff) | ((np.asarray(van_ms, np.int64) & 0xffff) << 16)
    r['size'] = size
    r['q0'] = q0
    r['t0'] = t0
    r['q1'] = q0 if q1 is None else q1
    r['t1'] = t0 if t1 is None else t1
    r['clip'] = clip
    return r


def write_frame(path, time, shutter, cam, envs, insts, bxs=None, lights=None, portal=None):
    """cam: dict(space, p0, q0, p1, q1, fovy, aperture, focus)."""
    out = [struct.pack('<Iff', 0x31465856, time, shutter)]
    out.append(struct.pack('<I3f4f3f4f3f', cam.get('space', 0), *cam['p0'], *cam['q0'], *cam['p1'], *cam['q1'],
                           cam['fovy'], cam.get('aperture', 0.0), cam.get('focus', 10.0)))
    for e in envs:
        out.append(_env_bytes(e))
    if portal is None:
        out.append(struct.pack('<I3f3f3f4f3fI3f', 0, *([0.0] * 9), 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0))
    else:
        t2 = portal.get('t2')
        out.append(struct.pack('<I3f3f3f4f3fI3f', 1, *portal['c'], *portal['u'], *portal['v'], *portal['q'],
                               *portal['t'], 0 if t2 is None else 1, *(t2 if t2 is not None else (0, 0, 0))))
    ia = np.array(insts, dtype=INST_DT) if len(insts) else np.zeros(0, INST_DT)
    out.append(struct.pack('<I', len(ia)))
    out.append(ia.tobytes())
    ba = np.concatenate(bxs) if bxs is not None and len(bxs) else np.zeros(0, BOX_DT)
    out.append(struct.pack('<I', len(ba)))
    out.append(ba.tobytes())
    la = np.array(lights, dtype=LIGHT_DT) if lights else np.zeros(0, LIGHT_DT)
    out.append(struct.pack('<I', len(la)))
    out.append(la.tobytes())
    with open(path, 'wb') as f:
        f.write(b''.join(out))


def light(pos, rgb, radius=0.02, space=0):
    r = np.zeros((), LIGHT_DT)
    r['space'] = space
    r['pos'] = pos
    r['rgb'] = rgb
    r['radius'] = radius
    return r
