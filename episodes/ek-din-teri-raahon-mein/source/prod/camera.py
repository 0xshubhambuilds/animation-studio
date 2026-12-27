"""Camera keyframes with C1 cubic-Hermite interpolation (finite-difference tangents, zero at holds)."""
import numpy as np

import vx


class Key:
    def __init__(self, t, pos, tgt, fov=35.0, ap=0.0, focus=None, roll=0.0, hold=False):
        self.t = float(t)
        self.pos = np.asarray(pos, float)
        self.tgt = np.asarray(tgt, float)
        self.fov = float(fov)
        self.ap = float(ap)
        self.focus = float(np.linalg.norm(self.tgt - self.pos)) if focus is None else float(focus)
        self.roll = float(roll)
        self.hold = hold


def _vec(k):
    return np.concatenate([k.pos, k.tgt, [k.fov, k.ap, k.focus, k.roll]])


class Path:
    def __init__(self, keys):
        self.keys = sorted(keys, key=lambda k: k.t)
        self.T = np.array([k.t for k in self.keys])
        self.V = np.array([_vec(k) for k in self.keys])
        n = len(self.keys)
        self.M = np.zeros_like(self.V)
        for i in range(n):
            if self.keys[i].hold or i == 0 or i == n - 1:
                continue
            dt0 = self.T[i] - self.T[i - 1]
            dt1 = self.T[i + 1] - self.T[i]
            s0 = (self.V[i] - self.V[i - 1]) / dt0
            s1 = (self.V[i + 1] - self.V[i]) / dt1
            # weighted average of slopes (non-uniform Catmull-Rom); clamp overshoot per component
            m = (s0 * dt1 + s1 * dt0) / (dt0 + dt1)
            same = np.sign(s0) == np.sign(s1)
            m = np.where(same, np.sign(m) * np.minimum(np.abs(m), 3 * np.minimum(np.abs(s0), np.abs(s1))), m * 0.5)
            self.M[i] = m

    def eval(self, t):
        T = self.T
        if t <= T[0]:
            return self.V[0]
        if t >= T[-1]:
            return self.V[-1]
        i = np.searchsorted(T, t) - 1
        h = T[i + 1] - T[i]
        u = (t - T[i]) / h
        h00 = 2 * u ** 3 - 3 * u ** 2 + 1
        h10 = u ** 3 - 2 * u ** 2 + u
        h01 = -2 * u ** 3 + 3 * u ** 2
        h11 = u ** 3 - u ** 2
        return h00 * self.V[i] + h10 * h * self.M[i] + h01 * self.V[i + 1] + h11 * h * self.M[i + 1]

    def pose(self, t):
        v = self.eval(t)
        pos, tgt = v[0:3], v[3:6]
        fov, ap, focus, roll = v[6], v[7], v[8], v[9]
        q = vx.look_at(pos, tgt)
        if abs(roll) > 1e-6:
            q = vx.q_mul(q, vx.q_axis((0, 0, 1), roll))
        return pos, q, fov, ap, focus
