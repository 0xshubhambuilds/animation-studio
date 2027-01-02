"""Small bpy helpers: mesh building from numpy, booleans, lathe, sweeps, node materials."""
import math
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

MM = 0.001


def link(ob, coll=None):
    (coll or bpy.context.scene.collection).objects.link(ob)
    return ob


def mesh_from(name, verts, faces, smooth=True, coll=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in verts], [], [tuple(int(i) for i in f) for f in faces])
    me.validate(clean_customdata=False)
    me.update()
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    return link(ob, coll)


def empty(name, parent=None, loc=(0, 0, 0), coll=None):
    ob = bpy.data.objects.new(name, None)
    ob.empty_display_size = 0.005
    link(ob, coll)
    if parent is not None:
        ob.parent = parent
    ob.location = loc
    return ob


def evaluated_copy(ob, name=None):
    """Bake an object's modifiers into a new mesh datablock on the same object."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev)
    old = ob.data
    ob.modifiers.clear()
    ob.data = me
    if name:
        me.name = name
    if old.users == 0:
        bpy.data.meshes.remove(old)
    return ob


def boolean(ob, cutter, op='DIFFERENCE'):
    m = ob.modifiers.new('bool', 'BOOLEAN')
    m.operation = op
    m.solver = 'EXACT'
    m.object = cutter
    evaluated_copy(ob)
    return ob


def remove(ob):
    me = ob.data if ob.type == 'MESH' else None
    bpy.data.objects.remove(ob, do_unlink=True)
    if me is not None and me.users == 0:
        bpy.data.meshes.remove(me)


def cylinder(name, r, z0, z1, n=48, axis='Z', center=(0, 0, 0), cap=True, coll=None):
    """Cylinder along axis from z0 to z1 (mm), centered at center (mm on the other axes). Returns object (m)."""
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    c, s = np.cos(a) * r, np.sin(a) * r
    verts, faces = [], []
    for z in (z0, z1):
        for i in range(n):
            verts.append((c[i], s[i], z))
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, n + j, n + i))
    if cap:
        faces.append(tuple(range(n - 1, -1, -1)))
        faces.append(tuple(range(n, 2 * n)))
    v = np.array(verts)
    if axis == 'X':
        v = v[:, [2, 0, 1]]
    elif axis == 'Y':
        v = v[:, [1, 2, 0]]
    v = (v + np.array(center)) * MM
    return mesh_from(name, v, faces, smooth=True, coll=coll)


def box(name, x0, x1, y0, y1, z0, z1, coll=None):
    v = np.array([(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]) * MM
    f = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return mesh_from(name, v, f, smooth=False, coll=coll)


def lathe(name, prof, n=48, axis='X', coll=None, origin=(0, 0, 0)):
    """Revolve profile [(a, r), ...] (a along axis, r radius, mm) around axis. Closed ends if r==0 at ends."""
    prof = np.asarray(prof, float)
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    verts, faces = [], []
    m = len(prof)
    for k in range(m):
        a, r = prof[k]
        for i in range(n):
            verts.append((a, r * math.cos(ang[i]), r * math.sin(ang[i])))
    for k in range(m - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
    # caps
    if prof[0, 1] > 1e-6:
        faces.append(tuple(range(n - 1, -1, -1)))
    if prof[-1, 1] > 1e-6:
        faces.append(tuple(range((m - 1) * n, m * n)))
    v = np.array(verts)
    if axis == 'Z':
        v = v[:, [1, 2, 0]]
    elif axis == 'Y':
        v = v[:, [2, 0, 1]]
    v = (v + np.array(origin)) * MM
    ob = mesh_from(name, v, faces, smooth=True, coll=coll)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    bm.to_mesh(ob.data)
    bm.free()
    return ob


def sweep_circle(name, path, r, n=24, coll=None, closed_ends=True):
    """Tube of radius r (mm) along polyline path (mm, (k,3)). Parallel-transport frames."""
    P = np.asarray(path, float)
    T = np.gradient(P, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    # initial normal
    a = np.array([0, 1.0, 0]) if abs(T[0][1]) < 0.9 else np.array([1.0, 0, 0])
    N = [np.cross(T[0], a)]
    N[0] /= np.linalg.norm(N[0])
    for k in range(1, len(P)):
        v = N[-1] - np.dot(N[-1], T[k]) * T[k]
        N.append(v / np.linalg.norm(v))
    N = np.array(N)
    B = np.cross(T, N)
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    verts = []
    for k in range(len(P)):
        for i in range(n):
            verts.append(P[k] + r * (math.cos(ang[i]) * N[k] + math.sin(ang[i]) * B[k]))
    faces = []
    for k in range(len(P) - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
    if closed_ends:
        faces.append(tuple(range(n - 1, -1, -1)))
        faces.append(tuple(range((len(P) - 1) * n, len(P) * n)))
    return mesh_from(name, np.array(verts) * MM, faces, smooth=True, coll=coll)


def helix_spring(name, coil_r, wire_r, turns, length, n_seg=18, per_turn=40, axis_sign=-1, dead=1.0):
    """Spring along X (from origin toward axis_sign*X), returns (verts_mm (k,3), faces).

    'dead' coils at each end are closed (pitch = wire diameter)."""
    total = turns + 2 * dead
    npts = int(total * per_turn) + 1
    th = np.linspace(0, total * 2 * np.pi, npts)
    u = th / (2 * np.pi)
    closed = 2 * wire_r
    active_len = max(length - 2 * dead * closed - 2 * wire_r, 0.05)
    pitch = active_len / turns
    x = np.where(u < dead, u * closed,
                 np.where(u < dead + turns, dead * closed + (u - dead) * pitch,
                          dead * closed + turns * pitch + (u - dead - turns) * closed))
    x = x + wire_r
    cy, cz = coil_r * np.cos(th), coil_r * np.sin(th)
    ang = np.linspace(0, 2 * np.pi, n_seg, endpoint=False)
    verts = []
    for k in range(npts):
        rad = np.array([0, math.cos(th[k]), math.sin(th[k])])
        for a in ang:
            # cross-section in the plane spanned by the radial direction and the axis (keeps it round under shape keys)
            p = np.array([axis_sign * (x[k] + wire_r * math.sin(a)), cy[k], cz[k]]) + rad * wire_r * math.cos(a)
            verts.append(p)
    faces = []
    for k in range(npts - 1):
        for i in range(n_seg):
            j = (i + 1) % n_seg
            faces.append((k * n_seg + i, k * n_seg + j, (k + 1) * n_seg + j, (k + 1) * n_seg + i))
    faces.append(tuple(range(n_seg - 1, -1, -1)))
    faces.append(tuple(range((npts - 1) * n_seg, npts * n_seg)))
    return np.array(verts), faces


def spring_object(name, coil_r, wire_r, turns, lmin, lmax, coll=None, axis_sign=-1):
    v0, f = helix_spring(name, coil_r, wire_r, turns, lmin, axis_sign=axis_sign)
    v1, _ = helix_spring(name, coil_r, wire_r, turns, lmax, axis_sign=axis_sign)
    ob = mesh_from(name, v0 * MM, f, smooth=True, coll=coll)
    ob.shape_key_add(name='min', from_mix=False)
    k = ob.shape_key_add(name='len', from_mix=False)
    k.data.foreach_set('co', (v1 * MM).ravel())
    k.slider_min, k.slider_max = 0.0, 1.0
    ob['lmin'], ob['lmax'] = lmin, lmax
    return ob


# ------------------------------------------------------------------ materials
class NB:
    """Node-building helper."""

    def __init__(self, mat):
        self.mat = mat
        self.nt = mat.node_tree
        self.nt.nodes.clear()

    def n(self, typ, loc=(0, 0), **kw):
        node = self.nt.nodes.new(typ)
        node.location = loc
        for k, v in kw.items():
            if k.startswith('_'):
                setattr(node, k[1:], v)
            else:
                node.inputs[k].default_value = v
        return node

    def l(self, a, b):
        self.nt.links.new(a, b)
        return b


def new_mat(name):
    m = bpy.data.materials.new(name)
    return m, NB(m)


def hex_lin(h):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple((x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4) for x in c) + (1.0,)
