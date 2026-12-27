"""Rigid-part skeleton rig: parts are voxel models on a shared rest lattice; FK rotates them about rest pivots."""
import numpy as np

import vx


def qnorm(q):
    q = np.asarray(q, float)
    return q / np.linalg.norm(q)


def q_euler(rx=0.0, ry=0.0, rz=0.0):
    """rotation: X then Y then Z applied in that order to a vector (intrinsic Z*Y*X)."""
    qx = vx.q_axis((1, 0, 0), rx)
    qy = vx.q_axis((0, 1, 0), ry)
    qz = vx.q_axis((0, 0, 1), rz)
    return vx.q_mul(qz, vx.q_mul(qy, qx))


class Xform:
    """rigid transform p' = R p + T"""

    def __init__(self, q=None, t=None):
        self.q = vx.QID.copy() if q is None else qnorm(q)
        self.t = np.zeros(3) if t is None else np.asarray(t, float)

    def __mul__(self, o):
        return Xform(vx.q_mul(self.q, o.q), vx.q_rot(self.q, o.t) + self.t)

    def apply(self, p):
        return vx.q_rot(self.q, p) + self.t

    @staticmethod
    def about(pivot, q):
        pivot = np.asarray(pivot, float)
        return Xform(q, pivot - vx.q_rot(q, pivot))


class Joint:
    def __init__(self, name, parent, pivot):
        self.name = name
        self.parent = parent
        self.pivot = np.asarray(pivot, float)


class Rig:
    def __init__(self, vs):
        self.vs = vs
        self.joints = {}
        self.order = []
        self.parts = []  # (name, joint, model_index_placeholder, lo, mats)

    def joint(self, name, parent, pivot):
        self.joints[name] = Joint(name, parent, pivot)
        self.order.append(name)

    def fk(self, pose, root=None):
        """pose: dict joint -> local quaternion (rotation about its rest pivot, in parent's posed frame).
        root: Xform applied to the whole character (world placement). Returns joint -> Xform (rest->world)."""
        G = {}
        for n in self.order:
            j = self.joints[n]
            q = pose.get(n, vx.QID)
            loc = Xform.about(j.pivot, q)
            if j.parent is None:
                G[n] = (root if root is not None else Xform()) * loc
            else:
                G[n] = G[j.parent] * loc
        return G

    def part_xf(self, G, part):
        """instance transform (q, t, s) for a part given FK result"""
        name, jn, lo = part['name'], part['joint'], part['lo']
        g = G[jn]
        return (g.q, g.apply(lo), self.vs)


def two_bone_ik(hip, target, l1, l2, pole):
    """returns knee position for a 2-bone chain hip->knee->ankle reaching target, bending toward pole"""
    hip = np.asarray(hip, float)
    target = np.asarray(target, float)
    d = target - hip
    L = np.linalg.norm(d)
    L = np.clip(L, abs(l1 - l2) + 1e-4, l1 + l2 - 1e-4)
    dn = d / np.linalg.norm(d)
    a = (l1 * l1 - l2 * l2 + L * L) / (2 * L)
    h = np.sqrt(max(l1 * l1 - a * a, 0))
    p = np.asarray(pole, float) - hip
    p = p - dn * p.dot(dn)
    p = p / (np.linalg.norm(p) + 1e-9)
    return hip + dn * a + p * h


def q_between(a, b):
    """shortest rotation taking direction a to direction b"""
    a = np.asarray(a, float) / np.linalg.norm(a)
    b = np.asarray(b, float) / np.linalg.norm(b)
    c = np.cross(a, b)
    d = a.dot(b)
    if d < -0.999999:
        ax = np.cross(a, [1, 0, 0])
        if np.linalg.norm(ax) < 1e-6:
            ax = np.cross(a, [0, 1, 0])
        return vx.q_axis(ax, np.pi)
    q = np.array([c[0], c[1], c[2], 1 + d])
    return q / np.linalg.norm(q)


def q_inv(q):
    return np.array([-q[0], -q[1], -q[2], q[3]])
