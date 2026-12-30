"""Small helpers shared by the Blender build: materials, node wiring, maths, mesh utilities."""
import math
import os

import bpy
import mathutils
import numpy as np

V = mathutils.Vector
HERE = os.path.dirname(os.path.abspath(__file__))
EP = os.path.dirname(os.path.dirname(HERE))
WORK = os.environ.get('KAL_WORK', '/projects/sandbox/.work/ep')
HBM = os.environ.get('HBM_BLEND', '/projects/sandbox/.work/assets/hbm/human_base_meshes_bundle_v1.4.0/'
                     'human_base_meshes_bundle.blend')


def hex2lin(h, a=1.0):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return (*lin, a)


def smoothstep(e0, e1, x):
    t = np.clip((np.asarray(x, dtype=float) - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def ss(e0, e1, x):
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0))) if e1 != e0 else float(x >= e1)
    return t * t * (3 - 2 * t)


def ease(t):  # cubic in-out
    t = min(1.0, max(0.0, t))
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def lerp(a, b, t):
    return a + (b - a) * t


def link(obj, coll=None):
    (coll or bpy.context.scene.collection).objects.link(obj)
    return obj


def collection(name, parent=None):
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    p = parent or bpy.context.scene.collection
    if c.name not in [x.name for x in p.children]:
        p.children.link(c)
    return c


def new_mesh_obj(name, verts, faces, coll=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.validate()
    if smooth:
        me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    link(ob, coll)
    return ob


def add_subsurf(ob, view=1, render=2):
    m = ob.modifiers.new('subsurf', 'SUBSURF')
    m.levels, m.render_levels = view, render
    m.quality = 3
    return m


# ------------------------------------------------------------------ node helpers
class NB:
    """Tiny node-tree builder: nb = NB(mat); n = nb.n('ShaderNodeTexNoise', Scale=4); nb.l(n, 'Fac', bsdf, 'Roughness')"""

    def __init__(self, tree):
        self.t = tree
        self.N = tree.nodes
        self.L = tree.links

    def n(self, kind, **inputs):
        node = self.N.new(kind)
        for k, v in inputs.items():
            if k.startswith('_'):
                setattr(node, k[1:], v)
            else:
                node.inputs[k].default_value = v
        return node

    def l(self, a, out, b, inp):
        o = a.outputs[out] if isinstance(out, (str, int)) else out
        i = b.inputs[inp] if isinstance(inp, (str, int)) else inp
        self.L.new(o, i)
        return b

    def math(self, op, a=None, b=None, clamp=False):
        m = self.n('ShaderNodeMath', _operation=op, _use_clamp=clamp)
        for idx, x in enumerate((a, b)):
            if x is None:
                continue
            if isinstance(x, (int, float)):
                m.inputs[idx].default_value = x
            else:
                self.L.new(x, m.inputs[idx])
        return m.outputs[0]

    def mix(self, fac, c1, c2, blend='MIX'):
        m = self.n('ShaderNodeMix', _data_type='RGBA', _blend_type=blend)
        for sock, val in ((m.inputs['Factor'], fac), (m.inputs[6], c1), (m.inputs[7], c2)):
            if isinstance(val, (int, float)):
                sock.default_value = val
            elif isinstance(val, tuple):
                sock.default_value = val
            else:
                self.L.new(val, sock)
        return m.outputs[2]


def principled(name, color, rough=0.5, metal=0.0, spec=0.5, sheen=0.0, sheen_tint=None, coat=0.0, sss=0.0,
               sss_radius=(1.0, 0.4, 0.25), sss_scale=0.005, aniso=0.0, transmission=0.0, ior=1.45, alpha=1.0,
               emission=None, emission_strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = color if len(color) == 4 else (*color, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    b.inputs['Specular IOR Level'].default_value = spec
    b.inputs['IOR'].default_value = ior
    if sheen:
        b.inputs['Sheen Weight'].default_value = sheen
        if sheen_tint is not None:
            b.inputs['Sheen Tint'].default_value = sheen_tint if len(sheen_tint) == 4 else (*sheen_tint, 1)
    if coat:
        b.inputs['Coat Weight'].default_value = coat
    if sss:
        b.inputs['Subsurface Weight'].default_value = sss
        b.inputs['Subsurface Radius'].default_value = sss_radius
        b.inputs['Subsurface Scale'].default_value = sss_scale
        b.subsurface_method = 'RANDOM_WALK_SKIN'
    if aniso:
        b.inputs['Anisotropic'].default_value = aniso
    if transmission:
        b.inputs['Transmission Weight'].default_value = transmission
    if alpha < 1:
        b.inputs['Alpha'].default_value = alpha
    if emission is not None:
        b.inputs['Emission Color'].default_value = emission if len(emission) == 4 else (*emission, 1)
        b.inputs['Emission Strength'].default_value = emission_strength
    return m


def bsdf(m):
    return m.node_tree.nodes['Principled BSDF']


def add_bump(m, height_socket, strength=0.2, distance=0.002):
    nb = NB(m.node_tree)
    bump = nb.n('ShaderNodeBump', Strength=strength, Distance=distance)
    nb.L.new(height_socket, bump.inputs['Height'])
    b = bsdf(m)
    if b.inputs['Normal'].is_linked:
        prev = b.inputs['Normal'].links[0].from_socket
        nb.L.new(prev, bump.inputs['Normal'])
    nb.L.new(bump.outputs['Normal'], b.inputs['Normal'])
    return bump


def noise_bump(m, scale=40.0, strength=0.1, detail=4.0, coords='Object', distance=0.002):
    nb = NB(m.node_tree)
    tc = nb.n('ShaderNodeTexCoord')
    nz = nb.n('ShaderNodeTexNoise', Scale=scale, Detail=detail)
    nb.l(tc, coords, nz, 'Vector')
    return add_bump(m, nz.outputs['Fac'], strength, distance)


def color_variation(m, scale=6.0, amount=0.12, coords='Object'):
    """Multiply the base colour by a soft large-scale noise so no surface is flat."""
    nb = NB(m.node_tree)
    b = bsdf(m)
    base = tuple(b.inputs['Base Color'].default_value)
    tc = nb.n('ShaderNodeTexCoord')
    nz = nb.n('ShaderNodeTexNoise', Scale=scale, Detail=3.0)
    nb.l(tc, coords, nz, 'Vector')
    ramp = nb.n('ShaderNodeMapRange', **{'From Min': 0.3, 'From Max': 0.7, 'To Min': 1 - amount, 'To Max': 1 + amount * 0.6})
    nb.l(nz, 'Fac', ramp, 'Value')
    mul = nb.n('ShaderNodeMix', _data_type='RGBA', _blend_type='MULTIPLY')
    mul.inputs['Factor'].default_value = 1.0
    if b.inputs['Base Color'].is_linked:
        nb.L.new(b.inputs['Base Color'].links[0].from_socket, mul.inputs[6])
    else:
        mul.inputs[6].default_value = base
    nb.l(ramp, 'Result', mul, 7)
    nb.l(mul, 2, b, 'Base Color')
    return m


def image_material(name, path, rough=0.5, emission=0.0, alpha=False, interp='Cubic', extension='CLIP', uv=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nb = NB(m.node_tree)
    b = bsdf(m)
    img = bpy.data.images.load(path, check_existing=True)
    tex = nb.n('ShaderNodeTexImage', _interpolation=interp, _extension=extension)
    tex.image = img
    if uv:
        uvn = nb.n('ShaderNodeUVMap', _uv_map=uv)
        nb.l(uvn, 'UV', tex, 'Vector')
    nb.l(tex, 'Color', b, 'Base Color')
    b.inputs['Roughness'].default_value = rough
    if emission:
        nb.l(tex, 'Color', b, 'Emission Color')
        b.inputs['Emission Strength'].default_value = emission
    if alpha:
        nb.l(tex, 'Alpha', b, 'Alpha')
    return m, tex


def set_material(ob, m, slot=0):
    me = ob.data
    while len(me.materials) <= slot:
        me.materials.append(None)
    me.materials[slot] = m


def look_rot(direction, up='Z'):
    return V(direction).to_track_quat('-Z', 'Y').to_euler()


def bvh_from_obj(ob, depsgraph=None):
    from mathutils.bvhtree import BVHTree
    dg = depsgraph or bpy.context.evaluated_depsgraph_get()
    return BVHTree.FromObject(ob, dg)


def mesh_np(me):
    co = np.empty(len(me.vertices) * 3, np.float64)
    me.vertices.foreach_get('co', co)
    return co.reshape(-1, 3)


def mesh_set_np(me, co):
    me.vertices.foreach_set('co', np.asarray(co, np.float64).ravel())
    me.update()


def vertex_normals(me):
    n = np.empty(len(me.vertices) * 3, np.float64)
    me.vertices.foreach_get('normal', n)
    return n.reshape(-1, 3)


def lathe(name, profile, segments=48, coll=None, cap_bottom=True, cap_top=False, smooth=True):
    """Revolve a (r, z) profile around Z. Returns the object."""
    verts, faces = [], []
    n = len(profile)
    for s in range(segments):
        a = 2 * math.pi * s / segments
        for r, z in profile:
            verts.append((r * math.cos(a), r * math.sin(a), z))
    for s in range(segments):
        s2 = (s + 1) % segments
        for k in range(n - 1):
            faces.append((s * n + k, s2 * n + k, s2 * n + k + 1, s * n + k + 1))
    if cap_bottom and profile[0][0] > 1e-6:
        c = len(verts)
        verts.append((0, 0, profile[0][1]))
        for s in range(segments):
            s2 = (s + 1) % segments
            faces.append((c, s2 * n, s * n))
    if cap_top and profile[-1][0] > 1e-6:
        c = len(verts)
        verts.append((0, 0, profile[-1][1]))
        for s in range(segments):
            s2 = (s + 1) % segments
            faces.append((c, s * n + n - 1, s2 * n + n - 1))
    return new_mesh_obj(name, verts, faces, coll, smooth)


def box(name, size, loc=(0, 0, 0), coll=None, bevel=0.0, segments=2):
    sx, sy, sz = (s / 2 for s in size)
    verts = [(-sx, -sy, -sz), (sx, -sy, -sz), (sx, sy, -sz), (-sx, sy, -sz),
             (-sx, -sy, sz), (sx, -sy, sz), (sx, sy, sz), (-sx, sy, sz)]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    ob = new_mesh_obj(name, verts, faces, coll, smooth=False)
    ob.location = loc
    if bevel > 0:
        b = ob.modifiers.new('bevel', 'BEVEL')
        b.width = bevel
        b.segments = segments
        b.limit_method = 'NONE'
        b.harden_normals = False
        ob.data.shade_smooth()
        wn = ob.modifiers.new('wn', 'WEIGHTED_NORMAL')
        wn.keep_sharp = True
    return ob


def cylinder(name, r, h, loc=(0, 0, 0), segments=32, coll=None, bevel=0.0):
    ob = lathe(name, [(r, 0), (r, h)], segments, coll, cap_bottom=True, cap_top=True, smooth=True)
    ob.location = loc
    if bevel:
        b = ob.modifiers.new('bevel', 'BEVEL')
        b.width = bevel
        b.segments = 2
        b.limit_method = 'ANGLE'
    return ob


def torus(name, R, r, loc=(0, 0, 0), major=48, minor=12, coll=None):
    verts, faces = [], []
    for i in range(major):
        a = 2 * math.pi * i / major
        for j in range(minor):
            b = 2 * math.pi * j / minor
            verts.append(((R + r * math.cos(b)) * math.cos(a), (R + r * math.cos(b)) * math.sin(a), r * math.sin(b)))
    for i in range(major):
        for j in range(minor):
            i2, j2 = (i + 1) % major, (j + 1) % minor
            faces.append((i * minor + j, i2 * minor + j, i2 * minor + j2, i * minor + j2))
    ob = new_mesh_obj(name, verts, faces, coll)
    ob.location = loc
    return ob
