"""Pose the CC0 Human Base Meshes realistic hand with numpy skinning (no Blender armature needed).

Rest mesh: right hand, fingers along -Z, palm faces +Y, thumb toward +X (metres in the asset; mm here).
A pose is a dict of joint rotations (degrees): for each finger 'mcp', 'pip', 'dip' flexion (+ curls toward
the palm), 'mcp_spread' (+ toward the thumb side), and for the thumb 'cmc_flex', 'cmc_abd', 'cmc_roll',
'mcp', 'ip'. Output: posed vertices (mm) in the hand's rest frame, plus a 4x4 per bone for attachments.
"""
import numpy as np

FINGERS = ['index', 'middle', 'ring', 'little']
# rough (MCP, tip) in the rest XZ plane (mm), read off the vertex plot
AXES = {
    'index': ((42, -103), (50, -187)),
    'middle': ((15, -106), (17, -203)),
    'ring': ((-12, -108), (-13, -193)),
    'little': ((-36, -103), (-57, -164)),
}
# phalanx length fractions of MCP->tip (P1, P2, P3+pad)
FRAC = {
    'index': (0.47, 0.27, 0.26),
    'middle': (0.46, 0.29, 0.25),
    'ring': (0.47, 0.29, 0.24),
    'little': (0.48, 0.27, 0.25),
}
THUMB = dict(cmc=(22.0, -34.0), mcp=(57.0, -69.0), ip=(75.0, -89.0), tip=(90.0, -110.0))


def rot(axis, deg):
    axis = np.asarray(axis, float)
    axis = axis / np.linalg.norm(axis)
    a = np.radians(deg)
    K = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


def about(p, R):
    """4x4 rotation R about point p."""
    M = np.eye(4)
    M[:3, :3] = R
    M[:3, 3] = p - R @ p
    return M


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


class HandRig:
    def __init__(self, verts_mm):
        self.V = np.asarray(verts_mm, float)
        V = self.V
        self.chains = {}
        for f in FINGERS:
            a, b = (np.array(x, float) for x in AXES[f])
            L = np.linalg.norm(b - a)
            u = (b - a) / L
            fr = FRAC[f]
            ts = [0.0, fr[0], fr[0] + fr[1], 1.0]
            joints = []
            for t in ts:
                p2 = a + u * L * t
                # centroid of the finger cross-section there (gives depth y)
                rel = V[:, [0, 2]] - p2
                along = rel @ u
                perp = rel @ np.array([-u[1], u[0]])
                sel = (np.abs(along) < 2.5) & (np.abs(perp) < 9.0)
                if t == 0.0:
                    sel = (np.abs(along) < 3.0) & (np.abs(perp) < 11.0)
                y = V[sel, 1].mean() if sel.sum() > 3 else 0.0
                if t == 1.0:
                    y = V[sel, 1].mean() if sel.sum() > 3 else y
                joints.append(np.array([p2[0], y, p2[1]]))
            self.chains[f] = joints
        tj = [np.array(THUMB[k]) for k in ('cmc', 'mcp', 'ip', 'tip')]
        tjs = []
        for p2 in tj:
            d = np.linalg.norm(V[:, [0, 2]] - p2, axis=1)
            sel = d < 8.0
            y = V[sel, 1].mean() if sel.sum() > 3 else 0.0
            tjs.append(np.array([p2[0], y, p2[1]]))
        self.chains['thumb'] = tjs
        self._weights()

    # -------------------------------------------------------------- weights
    def _seg_param(self, a, b):
        ab = b - a
        L2 = ab @ ab
        t = ((self.V - a) @ ab) / L2
        tc = np.clip(t, 0, 1)
        d = np.linalg.norm(self.V - (a + tc[:, None] * ab), axis=1)
        return t, d

    def _weights(self):
        V = self.V
        n = len(V)
        W = {}
        # finger membership: near the finger's line, beyond the MCP (with a blend band)
        for f in FINGERS:
            J = self.chains[f]
            a, tip = J[0], J[3]
            t, d = self._seg_param(a, tip)
            L = np.linalg.norm(tip - a)
            # distance to this finger's axis vs neighbours decides ownership
            W[f + '_d'] = d
            W[f + '_t'] = t * L   # mm along from MCP
        # assign each vertex to its closest finger axis (only when below/near the knuckle line)
        D = np.stack([W[f + '_d'] for f in FINGERS], 1)
        own = np.argmin(D, 1)
        self.w = {}
        for k, f in enumerate(FINGERS):
            J = self.chains[f]
            s = W[f + '_t']
            L1 = np.linalg.norm(J[1] - J[0])
            L2 = np.linalg.norm(J[2] - J[1])
            mine = (own == k).astype(float)
            # soften ownership between fingers near the webs
            d_me = D[:, k]
            d_other = np.min(np.delete(D, k, 1), 1)
            share = smoothstep(-2.0, 2.0, d_other - d_me)
            mine = np.where(s > 14.0, (own == k).astype(float), share)
            into = smoothstep(-9.0, 7.0, s) * mine          # knuckle blend (palm <-> P1)
            b12 = smoothstep(L1 - 3.5, L1 + 3.5, s)
            b23 = smoothstep(L1 + L2 - 3.0, L1 + L2 + 3.0, s)
            self.w[f + '1'] = into * (1 - b12)
            self.w[f + '2'] = into * b12 * (1 - b23)
            self.w[f + '3'] = into * b23
        # thumb: metacarpal region grows from the thenar; proximal and distal by segments
        T = self.chains['thumb']
        t0, d0 = self._seg_param(T[0], T[1])
        t1, d1 = self._seg_param(T[1], T[2])
        t2, d2 = self._seg_param(T[2], T[3])
        L0 = np.linalg.norm(T[1] - T[0])
        s = np.where(t1 > 0, L0 + np.clip(t1, 0, 1) * np.linalg.norm(T[2] - T[1]), t0 * L0)
        s = np.where(t2 > 0, L0 + np.linalg.norm(T[2] - T[1]) + np.clip(t2, 0, 1.3) * np.linalg.norm(T[3] - T[2]), s)
        dmin = np.minimum(np.minimum(d0, d1), d2)
        # vertices on the thumb side of the palm (x large relative to the index MCP) and close to the thumb axis
        near = np.maximum(smoothstep(24.0, 12.0, d0) * smoothstep(-0.15, 0.35, t0), smoothstep(13.0, 9.0, np.minimum(d1, d2)))
        # keep the index finger out of the thumb
        near = near * (1 - np.clip(sum(self.w[f + k] for f in FINGERS for k in '123'), 0, 1))
        L1t = L0 + np.linalg.norm(T[2] - T[1])
        inT = smoothstep(0.0, 22.0, s) * near               # CMC blend deep in the thenar
        bm = smoothstep(L0 - 4.0, L0 + 4.0, s)
        bi = smoothstep(L1t - 3.0, L1t + 3.0, s)
        self.w['thumb0'] = inT * (1 - bm)
        self.w['thumb1'] = inT * bm * (1 - bi)
        self.w['thumb2'] = inT * bi
        tot = sum(self.w.values())
        over = tot > 1.0
        for k in self.w:
            self.w[k] = np.where(over, self.w[k] / np.maximum(tot, 1e-9), self.w[k])
        self.w['palm'] = 1.0 - sum(v for k, v in self.w.items())
        self.w['palm'] = np.clip(self.w['palm'], 0, 1)

    # -------------------------------------------------------------- pose
    def palm_normal(self):
        return np.array([0.0, 1.0, 0.0])

    def bone_mats(self, pose):
        M = {'palm': np.eye(4)}
        n = self.palm_normal()
        for f in FINGERS:
            J = self.chains[f]
            p = pose.get(f, {})
            d0 = J[1] - J[0]
            d0 /= np.linalg.norm(d0)
            flex_axis = np.cross(d0, n)        # sign fixed below so + curls toward the palm (+Y)
            # test sign
            test = rot(flex_axis, 10) @ d0
            if test[1] < d0[1]:
                flex_axis = -flex_axis
            spread_axis = n
            R1 = rot(flex_axis, p.get('mcp', 0)) @ rot(spread_axis, p.get('spread', 0))
            M1 = about(J[0], R1)
            R2 = rot(flex_axis, p.get('pip', 0))
            M2 = M1 @ about(J[1], R2)
            R3 = rot(flex_axis, p.get('dip', 0))
            M3 = M2 @ about(J[2], R3)
            M[f + '1'], M[f + '2'], M[f + '3'] = M1, M2, M3
        T = self.chains['thumb']
        p = pose.get('thumb', {})
        d0 = (T[1] - T[0]) / np.linalg.norm(T[1] - T[0])
        ax_flex = np.cross(d0, n)
        if (rot(ax_flex, 10) @ d0)[1] < d0[1]:
            ax_flex = -ax_flex
        ax_abd = n
        R0 = rot(d0, p.get('roll', 0)) @ rot(ax_abd, p.get('abd', 0)) @ rot(ax_flex, p.get('flex', 0))
        M0 = about(T[0], R0)
        d1 = (T[2] - T[1]) / np.linalg.norm(T[2] - T[1])
        ax1 = np.cross(d1, n)
        if (rot(ax1, 10) @ d1)[1] < d1[1]:
            ax1 = -ax1
        M1 = M0 @ about(T[1], rot(ax1, p.get('mcp', 0)))
        d2 = (T[3] - T[2]) / np.linalg.norm(T[3] - T[2])
        ax2 = np.cross(d2, n)
        if (rot(ax2, 10) @ d2)[1] < d2[1]:
            ax2 = -ax2
        M2 = M1 @ about(T[2], rot(ax2, p.get('ip', 0)))
        M['thumb0'], M['thumb1'], M['thumb2'] = M0, M1, M2
        return M

    def pose(self, pose):
        M = self.bone_mats(pose)
        Vh = np.c_[self.V, np.ones(len(self.V))]
        out = np.zeros((len(self.V), 3))
        for k, w in self.w.items():
            out += w[:, None] * (Vh @ M[k].T)[:, :3]
        return out, M

    def tip(self, finger, M, pad=True):
        """Posed fingertip pad point (mm)."""
        if finger == 'thumb':
            T = self.chains['thumb']
            p = T[2] + 0.72 * (T[3] - T[2])
            return (M['thumb2'] @ np.r_[p, 1])[:3]
        J = self.chains[finger]
        p = J[2] + 0.62 * (J[3] - J[2])
        return (M[finger + '3'] @ np.r_[p, 1])[:3]
