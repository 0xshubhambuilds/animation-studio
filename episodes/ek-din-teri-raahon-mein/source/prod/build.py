"""Cube-by-cube build / un-build choreography.

Every voxel of a built element gets a landing time. Landings are quantised onto the 16th-note grid of the
music (with a few ms of jitter) so the build pulses with the santoor notes. A cube flies in on an arc with a
decaying spin, does a small settle bounce as a free box, and then the static grid voxel takes over
(model appear time = landing + settle). Un-build is the mirror: the grid voxel vanishes and a box lifts off.
"""
import numpy as np

import vx

BPM = 48 * 60 / 33.5
BEAT = 60 / BPM
S16 = BEAT / 4
FLIGHT = 0.55
SETTLE = 0.14


def q16(t):
    return np.round(np.asarray(t) / S16) * S16


def axis_angle_quats(axes, angles):
    axes = axes / (np.linalg.norm(axes, axis=1, keepdims=True) + 1e-12)
    s = np.sin(angles / 2)[:, None]
    return np.concatenate([axes * s, np.cos(angles / 2)[:, None]], 1)


def qmul_arr(a, b):
    ax, ay, az, aw = a[:, 0], a[:, 1], a[:, 2], a[:, 3]
    bx, by, bz, bw = b[:, 0], b[:, 1], b[:, 2], b[:, 3]
    return np.stack([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz], 1)


def qrot_arr(q, v):
    u = q[:, :3]
    t = 2 * np.cross(u, v)
    return v + q[:, 3:4] * t + np.cross(u, t)


class Built:
    """One built element: voxel targets with landing (and optional departure) times."""

    def __init__(self, mats, lo, vs, t0, t1, order='rise', seed=0, centre=None, direction=None,
                 spawn=(1.6, 2.6), lateral=0.5, from_dir=None, quant=True, model_q=None, model_t=None):
        self.vs = vs
        self.lo = np.asarray(lo, float)
        self.mats = mats
        ii, jj, kk = np.nonzero(mats)
        self.idx = np.stack([ii, jj, kk], 1)
        self.mat = mats[ii, jj, kk].astype(np.uint32)
        local = self.lo + (self.idx + 0.5) * vs
        self.q_model = vx.QID if model_q is None else np.asarray(model_q, float)
        self.t_model = np.zeros(3) if model_t is None else np.asarray(model_t, float)
        self.target = (vx.q_to_mat(self.q_model) @ local.T).T + self.t_model
        rng = np.random.default_rng(seed)
        n = len(self.mat)
        jit = rng.random(n)
        if order == 'rise':
            key = local[:, 1] + 0.08 * jit
        elif order == 'radial':
            c = np.zeros(3) if centre is None else np.asarray(centre, float)
            key = np.linalg.norm((local - c)[:, [0, 2]], axis=1) + 0.06 * jit
        elif order == 'sweep':
            d = np.asarray(direction, float)
            key = local @ d + 0.04 * jit
        elif order == 'random':
            key = jit
        else:
            raise ValueError(order)
        rank = np.argsort(np.argsort(key, kind='stable'), kind='stable') / max(1, n - 1)
        land = t0 + (t1 - t0) * rank
        if quant:
            land = q16(land) + (rng.random(n) - 0.5) * 0.012
        self.land = land
        self.app_ms = np.round((land + SETTLE) * 1000).astype(np.int64)
        # spawn offsets: from above (default) or from a direction
        h = spawn[0] + (spawn[1] - spawn[0]) * rng.random(n)
        lat = (rng.random((n, 2)) - 0.5) * 2 * lateral
        if from_dir is None:
            self.off = np.stack([lat[:, 0], h, lat[:, 1]], 1)
        else:
            fd = np.asarray(from_dir, float)
            fd = fd / np.linalg.norm(fd)
            side = np.cross(fd, [0, 1, 0])
            if np.linalg.norm(side) < 1e-6:
                side = np.array([1.0, 0, 0])
            side /= np.linalg.norm(side)
            up = np.cross(side, fd)
            self.off = fd[None] * h[:, None] + side[None] * lat[:, :1] + up[None] * (lat[:, 1:] + 0.3)
        self.spin_axis = rng.normal(size=(n, 3))
        self.spin_ang = (rng.random(n) - 0.5) * 2 * 2.4
        self.depart = None
        self.dep_off = None

    def set_departure(self, t0, t1, order_key=None, seed=1, wind=(0.4, 1.0, -0.6), quant=True):
        rng = np.random.default_rng(seed)
        n = len(self.mat)
        key = order_key if order_key is not None else -self.target[:, 1] + 0.1 * rng.random(n)
        rank = np.argsort(np.argsort(key, kind='stable'), kind='stable') / max(1, n - 1)
        dep = t0 + (t1 - t0) * rank
        if quant:
            dep = q16(dep) + (rng.random(n) - 0.5) * 0.012
        self.depart = dep
        self.van_ms = np.round(dep * 1000).astype(np.int64)
        w = np.asarray(wind, float)
        self.dep_dir = w / np.linalg.norm(w)
        self.dep_rand = rng.normal(size=(n, 3))
        self.dep_spin = rng.normal(size=(n, 3))

    def pose_at(self, t, sel):
        """position + quaternion of selected cubes at time t (in flight / settle / departing)"""
        tgt = self.target[sel]
        land = self.land[sel]
        u = (t - (land - FLIGHT)) / FLIGHT
        self._scale = np.clip(u / 0.3, 0, 1) ** 0.7
        pos = tgt.copy()
        q = np.tile(self.q_model, (len(tgt), 1))
        fl = u < 1.0
        if fl.any():
            uf = np.clip(u[fl], 0, 1)
            e = uf * uf * (3 - 2 * uf) * 0.35 + (1 - (1 - uf) ** 2) * 0.65  # gentle launch, soft landing
            arc = np.sin(np.pi * uf) * 0.18
            off = self.off[sel][fl]
            pos[fl] = tgt[fl] + off * (1 - e)[:, None] + np.array([0, 1.0, 0]) * arc[:, None] * \
                np.linalg.norm(off, axis=1)[:, None] * 0.25
            ang = self.spin_ang[sel][fl] * (1 - e) ** 2
            q[fl] = qmul_arr(axis_angle_quats(self.spin_axis[sel][fl], ang), q[fl])
        st = (u >= 1.0)
        if st.any():
            ts = t - land[st]
            amp = 0.30 * self.vs * np.exp(-ts / 0.045) * np.sin(ts / SETTLE * np.pi * 2.0)
            pos[st, 1] += np.where(ts < SETTLE, amp, 0.0)
        if self.depart is not None:
            dep = self.depart[sel]
            ud = t - dep
            dm = ud > 0
            if dm.any():
                tt = ud[dm]
                acc = 2.2
                d = self.dep_dir[None, :] * (0.6 * tt + 0.5 * acc * tt * tt)[:, None]
                swirl = self.dep_rand[sel][dm] * (0.25 * tt * tt)[:, None]
                pos[dm] = tgt[dm] + d + swirl
                q[dm] = qmul_arr(axis_angle_quats(self.dep_spin[sel][dm], 3.0 * tt), q[dm])
                self._scale[dm] = np.clip(1.0 - (tt - 0.45) / 0.5, 0, 1)
        return pos, q

    def boxes_for_frame(self, t, shutter, space=0, dep_life=1.0):
        """box records for cubes that are free (flying/settling/departing) during [t-sh/2, t+sh/2]"""
        ta, tb = t - shutter / 2, t + shutter / 2
        free = ((self.land - FLIGHT) <= tb) & ((self.land + SETTLE) >= ta)
        if self.depart is not None:
            free |= (self.depart <= tb) & (self.depart + dep_life >= ta)
        sel = np.nonzero(free)[0]
        if len(sel) == 0:
            return None
        p0, q0 = self.pose_at(ta, sel)
        sc0 = self._scale.copy()
        p1, q1 = self.pose_at(tb, sel)
        sc = np.maximum(0.5 * (sc0 + self._scale), 0.02)
        land = self.land[sel]
        app = np.clip(np.round((land - FLIGHT) * 1000), 0, 65534).astype(np.int64)
        van = np.clip(np.round((land + SETTLE) * 1000), 1, 65534).astype(np.int64)
        if self.depart is not None:
            dep = self.depart[sel]
            # a cube is a box before settling, a grid voxel between, and a box again after departure
            departing = dep <= tb
            app = np.where(departing & (dep >= land + SETTLE), np.round(dep * 1000), app).astype(np.int64)
            van = np.where(departing, np.round((dep + dep_life) * 1000), van).astype(np.int64)
        app = np.clip(app, 0, 65534)
        van = np.clip(van, 1, 65534)
        recs = []
        mats = self.mat[sel]
        for m in np.unique(mats):
            k = mats == m
            sz = np.repeat((sc[k] * self.vs)[:, None], 3, 1)
            recs.append(vx.boxes(int(m), sz, q0[k], p0[k], q1[k], p1[k], space=space,
                                 app_ms=app[k], van_ms=van[k]))
        return recs

    def model(self, name=''):
        """grid model with per-voxel appear (and vanish) times; lattice = element lattice"""
        app = np.zeros(self.mats.shape, np.uint16)
        app[tuple(self.idx.T)] = np.clip(self.app_ms, 0, 65534)
        van = None
        if self.depart is not None:
            van = np.full(self.mats.shape, 65535, np.uint16)
            van[tuple(self.idx.T)] = np.clip(self.van_ms, 1, 65534)
        return vx.Model(self.mats, app, van, name=name, org=np.round(self.lo / self.vs).astype(int))
