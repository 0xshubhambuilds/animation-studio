"""Build the padlock: housing (core + exploding covers), plug, pins, springs, cam, bolt, shackle, keys."""
import math
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

import lockgeo as G
from b3d import MM, link, mesh_from, empty, evaluated_copy, boolean, remove, cylinder, box, lathe, \
    sweep_circle, spring_object, new_mat, hex_lin


# ------------------------------------------------------------------ materials
def mat_metal(name, col, rough, aniso=0.0, bump=0.0, scale=900.0):
    m, nb = new_mat(name)
    out = nb.n('ShaderNodeOutputMaterial', (600, 0))
    b = nb.n('ShaderNodeBsdfPrincipled', (300, 0))
    b.inputs['Base Color'].default_value = col
    b.inputs['Metallic'].default_value = 1.0
    b.inputs['Roughness'].default_value = rough
    if aniso:
        b.inputs['Anisotropic'].default_value = aniso
    # micro roughness variation
    tc = nb.n('ShaderNodeTexCoord', (-700, 0))
    noise = nb.n('ShaderNodeTexNoise', (-500, 0))
    noise.inputs['Scale'].default_value = scale
    noise.inputs['Detail'].default_value = 1.0
    nb.l(tc.outputs['Object'], noise.inputs['Vector'])
    mr = nb.n('ShaderNodeMapRange', (-250, 100))
    mr.inputs['To Min'].default_value = rough * 0.75
    mr.inputs['To Max'].default_value = rough * 1.35
    nb.l(noise.outputs['Fac'], mr.inputs['Value'])
    nb.l(mr.outputs['Result'], b.inputs['Roughness'])
    if bump:
        bp = nb.n('ShaderNodeBump', (0, -250))
        bp.inputs['Strength'].default_value = bump
        bp.inputs['Distance'].default_value = 0.00002
        nb.l(noise.outputs['Fac'], bp.inputs['Height'])
        nb.l(bp.outputs['Normal'], b.inputs['Normal'])
    nb.l(b.outputs['BSDF'], out.inputs['Surface'])
    return m


def mat_glow_metal(name, col, rough, glow_col):
    """Metal with a keyframable emission strength (node 'glow')."""
    m = mat_metal(name, col, rough)
    nb_nodes = m.node_tree.nodes
    b = nb_nodes['Principled BSDF']
    b.inputs['Emission Color'].default_value = glow_col
    val = nb_nodes.new('ShaderNodeValue')
    val.name = 'glow'
    val.location = (0, 300)
    val.outputs[0].default_value = 0.0
    m.node_tree.links.new(val.outputs[0], b.inputs['Emission Strength'])
    return m


def mat_housing(name, brass, ghost_tint, glossy_tint, band_col=(1.0, 0.78, 0.5, 1), ghost_gloss=0.42,
                mode='sweep', inner=False, rim_strength=0.35, cheap=False):
    """Brass that sweeps into an x-ray ghost. Node 'reveal' (0 solid .. 1 ghost) is keyframed."""
    m, nb = new_mat(name)
    out = nb.n('ShaderNodeOutputMaterial', (1500, 0))
    tc = nb.n('ShaderNodeTexCoord', (-1400, 0))
    sep = nb.n('ShaderNodeSeparateXYZ', (-1200, 0))
    nb.l(tc.outputs['Object'], sep.inputs['Vector'])
    rev = nb.n('ShaderNodeValue', (-1400, -300))
    rev.name = 'reveal'
    rev.outputs[0].default_value = 0.0
    # front height (m): above the top at reveal 0, below the bottom at reveal 1
    top = (G.BODY_Z[1] + 3.0) * MM
    span = (G.BODY_Z[1] + 6.0) * MM
    mul = nb.n('ShaderNodeMath', (-1200, -300), _operation='MULTIPLY')
    mul.inputs[1].default_value = -span
    nb.l(rev.outputs[0], mul.inputs[0])
    front = nb.n('ShaderNodeMath', (-1000, -300), _operation='ADD')
    front.inputs[1].default_value = top
    nb.l(mul.outputs[0], front.inputs[0])
    lo = nb.n('ShaderNodeMath', (-800, -200), _operation='SUBTRACT')
    lo.inputs[1].default_value = 0.35 * MM
    nb.l(front.outputs[0], lo.inputs[0])
    hi = nb.n('ShaderNodeMath', (-800, -400), _operation='ADD')
    hi.inputs[1].default_value = 0.35 * MM
    nb.l(front.outputs[0], hi.inputs[0])
    mr = nb.n('ShaderNodeMapRange', (-600, -100), _interpolation_type='SMOOTHSTEP')
    nb.l(sep.outputs['Z'], mr.inputs['Value'])
    nb.l(lo.outputs[0], mr.inputs['From Min'])
    nb.l(hi.outputs[0], mr.inputs['From Max'])
    # glowing band at the front while the sweep runs
    d = nb.n('ShaderNodeMath', (-800, -650), _operation='SUBTRACT')
    nb.l(sep.outputs['Z'], d.inputs[0])
    nb.l(front.outputs[0], d.inputs[1])
    ad = nb.n('ShaderNodeMath', (-600, -650), _operation='ABSOLUTE')
    nb.l(d.outputs[0], ad.inputs[0])
    bandmr = nb.n('ShaderNodeMapRange', (-400, -650))
    bandmr.inputs['From Min'].default_value = 0.0
    bandmr.inputs['From Max'].default_value = 0.9 * MM
    bandmr.inputs['To Min'].default_value = 1.0
    bandmr.inputs['To Max'].default_value = 0.0
    nb.l(ad.outputs[0], bandmr.inputs['Value'])
    # fade band at the ends of the sweep: 4*r*(1-r)
    one_m = nb.n('ShaderNodeMath', (-1200, -900), _operation='SUBTRACT')
    one_m.inputs[0].default_value = 1.0
    nb.l(rev.outputs[0], one_m.inputs[1])
    rr = nb.n('ShaderNodeMath', (-1000, -900), _operation='MULTIPLY')
    nb.l(rev.outputs[0], rr.inputs[0])
    nb.l(one_m.outputs[0], rr.inputs[1])
    rr4 = nb.n('ShaderNodeMath', (-800, -900), _operation='MULTIPLY')
    rr4.inputs[1].default_value = 4.0 * 6.0
    nb.l(rr.outputs[0], rr4.inputs[0])
    bandk = nb.n('ShaderNodeMath', (-200, -700), _operation='MULTIPLY')
    nb.l(bandmr.outputs['Result'], bandk.inputs[0])
    nb.l(rr4.outputs[0], bandk.inputs[1])
    em = nb.n('ShaderNodeEmission', (600, -600))
    em.inputs['Color'].default_value = band_col
    nb.l(bandk.outputs[0], em.inputs['Strength'])

    # solid brass
    noise = nb.n('ShaderNodeTexNoise', (-600, 400))
    noise.inputs['Scale'].default_value = 160.0
    noise.inputs['Detail'].default_value = 1.0
    nb.l(tc.outputs['Object'], noise.inputs['Vector'])
    # brushed streaks: stretch the texture along Z
    mapping = nb.n('ShaderNodeMapping', (-800, 700))
    mapping.inputs['Scale'].default_value = (1.0, 1.0, 0.02)
    nb.l(tc.outputs['Object'], mapping.inputs['Vector'])
    brush = nb.n('ShaderNodeTexNoise', (-600, 700))
    brush.inputs['Scale'].default_value = 2600.0
    brush.inputs['Detail'].default_value = 1.0
    nb.l(mapping.outputs['Vector'], brush.inputs['Vector'])
    rmr = nb.n('ShaderNodeMapRange', (-300, 450))
    rmr.inputs['To Min'].default_value = 0.16
    rmr.inputs['To Max'].default_value = 0.24
    nb.l(noise.outputs['Fac'], rmr.inputs['Value'])
    cmix = nb.n('ShaderNodeMix', (-300, 700), _data_type='RGBA', _blend_type='MULTIPLY')
    cmix.inputs['Factor'].default_value = 0.10
    cmix.inputs[6].default_value = brass
    nb.l(brush.outputs['Color'], cmix.inputs[7])
    brass_b = nb.n('ShaderNodeBsdfPrincipled', (100, 500))
    brass_b.inputs['Metallic'].default_value = 1.0
    brass_b.inputs['Anisotropic'].default_value = 0.45
    nb.l(cmix.outputs[2], brass_b.inputs['Base Color'])
    nb.l(rmr.outputs['Result'], brass_b.inputs['Roughness'])
    bump = nb.n('ShaderNodeBump', (-100, 200))
    bump.inputs['Strength'].default_value = 0.08
    bump.inputs['Distance'].default_value = 0.00001
    nb.l(brush.outputs['Fac'], bump.inputs['Height'])
    nb.l(bump.outputs['Normal'], brass_b.inputs['Normal'])

    # ghost: mostly transparent, glossy at grazing angles
    lw = nb.n('ShaderNodeLayerWeight', (-200, 0))
    lw.inputs['Blend'].default_value = 0.35
    gpow = nb.n('ShaderNodeMath', (0, 0), _operation='POWER')
    gpow.inputs[1].default_value = 1.6
    nb.l(lw.outputs['Facing'], gpow.inputs[0])
    gmul = nb.n('ShaderNodeMath', (150, 0), _operation='MULTIPLY_ADD')
    gmul.inputs[1].default_value = ghost_gloss
    gmul.inputs[2].default_value = 0.03
    nb.l(gpow.outputs[0], gmul.inputs[0])
    lpath = nb.n('ShaderNodeLightPath', (0, 250))
    gcam = nb.n('ShaderNodeMath', (300, 100), _operation='MULTIPLY')
    nb.l(gmul.outputs[0], gcam.inputs[0])
    nb.l(lpath.outputs['Is Camera Ray'], gcam.inputs[1])
    tr = nb.n('ShaderNodeBsdfTransparent', (150, -200))
    tr.inputs['Color'].default_value = ghost_tint
    gl = nb.n('ShaderNodeBsdfGlossy', (150, -350))
    gl.inputs['Color'].default_value = glossy_tint
    gl.inputs['Roughness'].default_value = 0.07
    ghost = nb.n('ShaderNodeMixShader', (400, -150))
    nb.l(gcam.outputs[0], ghost.inputs['Fac'])
    nb.l(tr.outputs['BSDF'], ghost.inputs[1])
    nb.l(gl.outputs['BSDF'], ghost.inputs[2])

    mix = nb.n('ShaderNodeMixShader', (900, 100))
    nb.l(mr.outputs['Result'], mix.inputs['Fac'])
    nb.l(brass_b.outputs['BSDF'], mix.inputs[1])
    nb.l(ghost.outputs['Shader'], mix.inputs[2])
    add = nb.n('ShaderNodeAddShader', (1200, 0))
    nb.l(mix.outputs['Shader'], add.inputs[0])
    nb.l(em.outputs['Emission'], add.inputs[1])
    if inner or cheap:
        rim = nb.n('ShaderNodeEmission', (150, -500))
        rim.inputs['Color'].default_value = glossy_tint
        rim.inputs['Strength'].default_value = rim_strength
        nb.remove_links = None
        ghost2 = nb.n('ShaderNodeMixShader', (400, -350))
        nb.l(gcam.outputs[0], ghost2.inputs['Fac'])
        nb.l(tr.outputs['BSDF'], ghost2.inputs[1])
        nb.l(rim.outputs['Emission'], ghost2.inputs[2])
        nb.l(ghost2.outputs['Shader'], mix.inputs[2])
        ghost = ghost2
    if mode == 'sweep':
        nb.l(add.outputs['Shader'], out.inputs['Surface'])
    elif mode == 'solid':
        nb.l(brass_b.outputs['BSDF'], out.inputs['Surface'])
    else:
        nb.l(ghost.outputs['Shader'], out.inputs['Surface'])
    return m


def mat_plastic(name, col, rough=0.4):
    m, nb = new_mat(name)
    out = nb.n('ShaderNodeOutputMaterial', (600, 0))
    b = nb.n('ShaderNodeBsdfPrincipled', (300, 0))
    b.inputs['Base Color'].default_value = col
    b.inputs['Roughness'].default_value = rough
    b.inputs['Coat Weight'].default_value = 0.2
    b.inputs['Coat Roughness'].default_value = 0.2
    b.inputs['Subsurface Weight'].default_value = 0.05
    b.inputs['Subsurface Radius'].default_value = (1.0, 0.25, 0.2)
    b.inputs['Subsurface Scale'].default_value = 0.0008
    tc = nb.n('ShaderNodeTexCoord', (-500, 0))
    noise = nb.n('ShaderNodeTexNoise', (-300, -100))
    noise.inputs['Scale'].default_value = 4000.0
    nb.l(tc.outputs['Object'], noise.inputs['Vector'])
    bp = nb.n('ShaderNodeBump', (0, -200))
    bp.inputs['Strength'].default_value = 0.05
    bp.inputs['Distance'].default_value = 0.00001
    nb.l(noise.outputs['Fac'], bp.inputs['Height'])
    nb.l(bp.outputs['Normal'], b.inputs['Normal'])
    nb.l(b.outputs['BSDF'], out.inputs['Surface'])
    return m


# ------------------------------------------------------------------ geometry
def rounded_rect(x0, x1, y0, y1, r, n=10):
    pts = []
    cs = [(x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)]
    for cx, cy, a0 in cs:
        for k in range(n + 1):
            a = math.radians(a0 + 90 * k / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def prism(name, pts, z0, z1, bevel=0.0, coll=None):
    """Extrude a 2D outline (mm) from z0 to z1, optional bevel on the top/bottom rims."""
    bm = bmesh.new()
    vb = [bm.verts.new((x * MM, y * MM, z0 * MM)) for x, y in pts]
    vt = [bm.verts.new((x * MM, y * MM, z1 * MM)) for x, y in pts]
    n = len(pts)
    bm.faces.new(list(reversed(vb)))
    bm.faces.new(vt)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((vb[i], vb[j], vt[j], vt[i]))
    bm.normal_update()
    if bevel > 0:
        rims = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-9]
        bmesh.ops.bevel(bm, geom=rims, offset=bevel * MM, segments=4, profile=0.5, affect='EDGES',
                        clamp_overlap=True)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    link(ob, coll)
    for p in me.polygons:
        p.use_smooth = True
    me.set_sharp_from_angle(angle=math.radians(40)) if hasattr(me, 'set_sharp_from_angle') else None
    return ob


def rrect_inside(x, y, x0, x1, y0, y1, r):
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    hx, hy = (x1 - x0) / 2 - r, (y1 - y0) / 2 - r
    qx, qy = abs(x - cx) - hx, abs(y - cy) - hy
    out = math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - r
    return -out


def tag_inner_faces(ob, test):
    """material index 1 for faces whose centroid passes test(x_mm, y_mm, z_mm) (internal faces)."""
    me = ob.data
    n = 0
    for p in me.polygons:
        c = p.center / MM
        if test(c.x, c.y, c.z):
            p.material_index = 1
            n += 1
    return n


def housing_inner(x, y, z):
    d = rrect_inside(x, y, G.BODY_X[0], G.BODY_X[1], G.BODY_Y[0], G.BODY_Y[1], G.BODY_CORNER_R)
    d = min(d, z - G.BODY_Z[0], G.BODY_Z[1] - z)
    return d > 0.55


def plug_inner(x, y, z):
    r = math.hypot(x, y)
    outer = abs(r - G.R_PLUG) < 0.12 or abs(r - 7.2) < 0.12 or z < 0.05 or z > 26.95 or (0.1 < z < 0.95 and r > 6.2)
    return not outer


def smooth_by_angle(ob, deg=35):
    me = ob.data
    for p in me.polygons:
        p.use_smooth = True
    if hasattr(me, 'set_sharp_from_angle'):
        me.set_sharp_from_angle(angle=math.radians(deg))


def build_housing(coll, m_house, m_house_in):
    body = prism('body', rounded_rect(G.BODY_X[0], G.BODY_X[1], G.BODY_Y[0], G.BODY_Y[1], G.BODY_CORNER_R, 10),
                 G.BODY_Z[0], G.BODY_Z[1], bevel=G.BODY_BEVEL, coll=coll)
    cutters = []
    # plug bore + lip counterbore + cam recess
    cutters.append(cylinder('c_plug', 6.42, -1.0, 27.15, n=72))
    cutters.append(cylinder('c_lip', 7.28, -1.0, 0.95, n=72))
    cutters.append(cylinder('c_cam', 5.75, 26.9, 29.75, n=64))
    for z in G.PIN_Z:
        cutters.append(cylinder('c_pin', G.BORE_R, 6.0, 22.6, n=32, axis='X', center=(0, 0, z)))
    cutters.append(cylinder('c_heel', 3.15, 6.0, 42.0, n=48, center=(-G.LEG_X, 0, 0)))
    cutters.append(cylinder('c_toe', 3.15, 28.8, 42.0, n=48, center=(G.LEG_X, 0, 0)))
    cutters.append(box('c_bolt', -8.6, 12.3, -2.25, 2.25, 29.65, 33.2))
    cutters.append(box('c_tab', -2.6, 1.9, -4.0, 1.2, 28.3, 29.9))
    for c in cutters:
        boolean(body, c, 'DIFFERENCE')
        remove(c)
    # split off the exploding covers (the left block, where the hand grips, stays whole)
    front = body.copy()
    front.data = body.data.copy()
    front.name = 'cover_front'
    link(front, coll)
    back = body.copy()
    back.data = body.data.copy()
    back.name = 'cover_back'
    link(back, coll)
    yf = G.BODY_Y[0] + G.COVER_T
    yb = G.BODY_Y[1] - G.COVER_T
    bf = box('k_front', G.SPLIT_X, 30, -30, yf, -5, 50)
    bb = box('k_back', G.SPLIT_X, 30, yb, 30, -5, 50)
    boolean(front, bf, 'INTERSECT')
    boolean(back, bb, 'INTERSECT')
    boolean(body, bf, 'DIFFERENCE')
    boolean(body, bb, 'DIFFERENCE')
    remove(bf)
    remove(bb)
    body.name = 'housing'
    for ob in (body, front, back):
        smooth_by_angle(ob, 35)
        ob.data.materials.append(m_house)
        ob.data.materials.append(m_house_in)
        print(ob.name, 'inner faces', tag_inner_faces(ob, housing_inner), 'of', len(ob.data.polygons))
    return body, front, back


def keyway_outline(c=0.08):
    return [(-4.6 - c, -1.0 - c), (-2.6 + c, -1.0 - c), (-2.6 + c, -0.55 - c), (-1.4 - c, -0.55 - c),
            (-1.4 - c, -1.0 - c), (3.55, -1.0 - c), (3.55, 1.0 + c), (1.2 + c, 1.0 + c), (1.2 + c, 0.55 + c),
            (0.2 - c, 0.55 + c), (0.2 - c, 1.0 + c), (-4.6 - c, 1.0 + c)]


def build_plug(coll, m_plug, m_plug_in):
    prof = [(0.0, 0.0), (0.0, 7.0), (0.15, 7.2), (0.9, 7.2), (0.9, G.R_PLUG), (26.8, G.R_PLUG), (27.0, 6.15),
            (27.0, 0.0)]
    plug = lathe('plug', prof, n=96, axis='Z', coll=coll)
    kw = prism('c_keyway', keyway_outline(), -1.0, G.KEYWAY_END, coll=coll)
    boolean(plug, kw, 'DIFFERENCE')
    remove(kw)
    for z in G.PIN_Z:
        c = cylinder('c_ph', G.BORE_R, -0.2, 6.7, n=32, axis='X', center=(0, 0, z))
        boolean(plug, c, 'DIFFERENCE')
        remove(c)
    smooth_by_angle(plug, 35)
    plug.data.materials.append(m_plug)
    plug.data.materials.append(m_plug_in)
    print('plug inner faces', tag_inner_faces(plug, plug_inner), 'of', len(plug.data.polygons))
    return plug


def key_pin_mesh(name, L, coll):
    prof = [(0.0, 0.0), (0.12, 0.55), (0.35, 0.95), (0.65, 1.25), (0.95, 1.42), (1.15, G.PIN_R),
            (L - 0.18, G.PIN_R), (L, G.PIN_R - 0.18), (L, 0.0)]
    return lathe(name, prof, n=40, axis='X', coll=coll)


def driver_pin_mesh(name, coll):
    L = G.DRIVER_L
    prof = [(0.0, 0.0), (0.0, G.PIN_R - 0.2), (0.2, G.PIN_R), (L - 0.2, G.PIN_R), (L, G.PIN_R - 0.2), (L, 0.0)]
    return lathe(name, prof, n=40, axis='X', coll=coll)


def key_silhouette(cuts):
    s_samples = np.arange(G.TIP_S, -1e-9, -0.04)
    e = G.blade_edge(s_samples, cuts)
    pts = [(-6.0, -6.0), (-0.35, -6.0), (0.0, -5.65), (0.0, G.BLADE_BOT), (24.2, G.BLADE_BOT), (G.TIP_S, -2.6)]
    bit = list(zip(s_samples, e))
    # drop collinear points
    keep = [bit[0]]
    for k in range(1, len(bit) - 1):
        a, b, c = np.array(keep[-1]), np.array(bit[k]), np.array(bit[k + 1])
        if abs(np.cross(b - a, c - a)) > 1e-5:
            keep.append(bit[k])
    keep.append(bit[-1])
    pts += [tuple(p) for p in keep]
    pts += [(-0.5, 4.4), (-6.0, 4.4)]
    return pts


def build_key_blade(name, cuts, coll, m_blade):
    pts = key_silhouette(cuts)       # (s, u)
    bm = bmesh.new()
    vf = [bm.verts.new((u * MM, -1.0 * MM, s * MM)) for s, u in pts]
    vb = [bm.verts.new((u * MM, 1.0 * MM, s * MM)) for s, u in pts]
    n = len(pts)
    f1 = bm.faces.new(vf)
    f2 = bm.faces.new(list(reversed(vb)))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((vf[j], vf[i], vb[i], vb[j]))
    bm.normal_update()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.triangulate(bm, faces=[f1, f2], quad_method='BEAUTY', ngon_method='EAR_CLIP')
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    link(ob, coll)
    # warding grooves along the blade
    g1 = box('g1', -2.6, -1.4, -1.5, -0.55, -0.2, 27.0)
    g2 = box('g2', 0.2, 1.2, 0.55, 1.5, -0.2, 27.0)
    boolean(ob, g1, 'DIFFERENCE')
    boolean(ob, g2, 'DIFFERENCE')
    remove(g1)
    remove(g2)
    bev = ob.modifiers.new('bev', 'BEVEL')
    bev.width = 0.1 * MM
    bev.segments = 2
    bev.limit_method = 'ANGLE'
    bev.angle_limit = math.radians(50)
    bev.harden_normals = False
    evaluated_copy(ob)
    smooth_by_angle(ob, 40)
    ob.data.materials.append(m_blade)
    return ob


def outline_smooth(pts, n=6):
    """Chaikin smoothing of a closed outline."""
    P = np.asarray(pts, float)
    for _ in range(n):
        Q = []
        for i in range(len(P)):
            a, b = P[i], P[(i + 1) % len(P)]
            Q.append(0.75 * a + 0.25 * b)
            Q.append(0.25 * a + 0.75 * b)
        P = np.array(Q)
    return [tuple(p) for p in P]


def build_red_head(coll, m_red):
    # (u, s): head hangs below the neck; centred on u=-0.8
    c = -0.8
    raw = [(c - 6.5, -5.2), (c + 6.5, -5.2), (c + 8.5, -8.0), (c + 12.0, -14.0), (c + 12.6, -22.0),
           (c + 10.5, -28.5), (c + 5.0, -31.2), (c - 5.0, -31.2), (c - 10.5, -28.5), (c - 12.6, -22.0),
           (c - 12.0, -14.0), (c - 8.5, -8.0)]
    pts = outline_smooth(raw, 5)
    # build in (x=u, y=s) plane then rotate so s -> Z and thickness -> Y
    ob = prism('red_head', pts, -2.3, 2.3, bevel=1.5, coll=coll)
    hole = cylinder('hole', 2.5, -5, 5, n=48, center=(c, -25.8, 0))
    boolean(ob, hole, 'DIFFERENCE')
    remove(hole)
    # grip ribs on both faces near the top
    me = ob.data
    R = Matrix.Rotation(math.radians(90), 4, 'X')   # (x, y, z) -> (x, -z, y): s(y)->Z, thickness(z)->-Y
    me.transform(R)
    smooth_by_angle(ob, 30)
    me.materials.append(m_red)
    return ob


def build_brass_bow(coll, m_brass):
    c = -0.8
    raw = [(c - 5.2, -5.0), (c + 5.2, -5.0), (c + 7.5, -8.5), (c + 11.6, -13.0), (c + 12.4, -19.5),
           (c + 10.8, -25.8), (c + 5.6, -29.6), (c - 5.6, -29.6), (c - 10.8, -25.8), (c - 12.4, -19.5),
           (c - 11.6, -13.0), (c - 7.5, -8.5)]
    pts = outline_smooth(raw, 5)
    ob = prism('brass_bow', pts, -1.0, 1.0, bevel=0.35, coll=coll)
    hole = cylinder('hole', 2.8, -5, 5, n=48, center=(c, -23.6, 0))
    boolean(ob, hole, 'DIFFERENCE')
    remove(hole)
    # a shallow decorative groove ring
    me = ob.data
    me.transform(Matrix.Rotation(math.radians(90), 4, 'X'))
    smooth_by_angle(ob, 30)
    me.materials.append(m_brass)
    return ob


def build_shackle(coll, m_chrome):
    r = G.SHACKLE_R
    path = []
    for z in np.linspace(G.HEEL_BOTTOM_LOCKED + 1.0, G.ARC_CENTER_LOCKED, 30):
        path.append((-G.LEG_X, 0, z))
    for a in np.linspace(math.pi, 0, 72)[1:]:
        path.append((G.LEG_X * math.cos(a), 0, G.ARC_CENTER_LOCKED + G.LEG_X * math.sin(a)))
    for z in np.linspace(G.ARC_CENTER_LOCKED, G.TOE_BOTTOM_LOCKED + 1.2, 24)[1:]:
        path.append((G.LEG_X, 0, z))
    tube = sweep_circle('shackle', path, r, n=40, coll=coll, closed_ends=False)
    # rounded end caps (lathe) joined
    toe_cap = lathe('toe_cap', [(0.0, r), (0.5, r - 0.05), (0.85, r - 0.25), (1.1, r - 0.8), (1.2, 0.0)], n=40,
                    axis='Z', coll=coll)
    toe_cap.data.transform(Matrix.Rotation(math.pi, 4, 'X'))
    toe_cap.data.transform(Matrix.Translation((G.LEG_X * MM, 0, (G.TOE_BOTTOM_LOCKED + 1.2) * MM)))
    heel_cap = lathe('heel_cap', [(0.0, r), (0.6, r - 0.05), (0.9, r - 0.5), (1.0, 0.0)], n=40, axis='Z',
                     coll=coll)
    heel_cap.data.transform(Matrix.Rotation(math.pi, 4, 'X'))
    heel_cap.data.transform(Matrix.Translation((-G.LEG_X * MM, 0, (G.HEEL_BOTTOM_LOCKED + 1.0) * MM)))
    for cap in (toe_cap, heel_cap):
        m = tube.modifiers.new('u', 'BOOLEAN')
        m.operation = 'UNION'
        m.solver = 'EXACT'
        m.object = cap
        evaluated_copy(tube)
        remove(cap)
    # latch notch on the toe's inner side
    notch = cylinder('notch', 1.55, -6, 6, n=40, axis='Y',
                     center=(G.TOE_SURFACE_X + G.NOTCH_DEPTH - 1.55, 0, G.TOE_BOTTOM_LOCKED + 2.0))
    boolean(tube, notch, 'DIFFERENCE')
    remove(notch)
    smooth_by_angle(tube, 40)
    tube.data.materials.append(m_chrome)
    return tube


def build_bolt(coll, m_steel):
    # side profile in (x, z) with the nose bevel, extruded in y
    x0 = G.TAB_RIGHT_REST - 1.2
    prof = [(x0, 29.8), (G.BOLT_NOSE_LOCKED, 29.8), (G.BOLT_NOSE_LOCKED, 31.4), (10.2, 33.0), (x0, 33.0)]
    ob = prism('bolt', prof, -2.0, 2.0, bevel=0.15, coll=coll)
    ob.data.transform(Matrix.Rotation(math.radians(90), 4, 'X'))   # (x, y=z_prof, z=thick) -> Z up
    # Matrix.Rotation(+90, X): (x, y, z) -> (x, -z, y): profile y(=Z) goes to Z, thickness to -Y
    tab = box('tab', x0, G.TAB_RIGHT_REST, -3.8, 1.0, 28.6, 29.85, coll=coll)
    m = ob.modifiers.new('u', 'BOOLEAN')
    m.operation = 'UNION'
    m.solver = 'EXACT'
    m.object = tab
    evaluated_copy(ob)
    remove(tab)
    smooth_by_angle(ob, 35)
    ob.data.materials.append(m_steel)
    return ob


def build_cam(coll, m_brass):
    disc = lathe('cam', [(27.0, 0.0), (27.0, 5.3), (27.15, 5.5), (28.05, 5.5), (28.2, 5.3), (28.2, 0.0)], n=64,
                 axis='Z', coll=coll)
    # lathe puts 'a' along Z: profile (a=z, r)
    lobe = cylinder('lobe', G.LOBE_R, 28.1, 29.6, n=32, center=(G.LOBE_RADIUS, 0, 0), coll=coll)
    m = disc.modifiers.new('u', 'BOOLEAN')
    m.operation = 'UNION'
    m.solver = 'EXACT'
    m.object = lobe
    evaluated_copy(disc)
    remove(lobe)
    smooth_by_angle(disc, 35)
    disc.data.materials.append(m_brass)
    return disc


def build_all(coll):
    M = {}
    hb, pb = hex_lin('#D9AE62')[:3] + (1,), hex_lin('#E3B86E')[:3] + (1,)
    for mode in ('sweep', 'solid', 'ghost'):
        sfx = '' if mode == 'sweep' else '_' + mode
        M['house' + sfx] = mat_housing('housing' + sfx, hb, (0.93, 0.945, 0.97, 1), (1.0, 0.86, 0.62, 1), mode=mode,
                                       ghost_gloss=0.30)
        M['plug' + sfx] = mat_housing('plug' + sfx, pb, (0.97, 0.93, 0.85, 1), (1.0, 0.80, 0.52, 1),
                                      band_col=(1.0, 0.72, 0.42, 1), ghost_gloss=0.55, mode=mode, cheap=True,
                                      rim_strength=0.28)
    for mode in ('sweep', 'solid', 'ghost'):
        sfx = '' if mode == 'sweep' else '_' + mode
        M['house_in' + sfx] = mat_housing('housing_in' + sfx, hb, (0.95, 0.96, 0.98, 1), (1.0, 0.80, 0.52, 1),
                                          ghost_gloss=0.5, inner=True, rim_strength=0.22, mode=mode)
        M['plug_in' + sfx] = mat_housing('plug_in' + sfx, pb, (0.97, 0.94, 0.88, 1), (1.0, 0.74, 0.42, 1),
                                         ghost_gloss=0.5, inner=True, rim_strength=0.24, band_col=(1.0, 0.72, 0.42, 1),
                                         mode=mode)
    M['brass'] = mat_metal('brass_solid', hex_lin('#E6BE78'), 0.22, bump=0.05)
    M['keypin'] = mat_metal('key_pin_brass', hex_lin('#F0C46A'), 0.2)
    M['steel'] = mat_metal('steel', hex_lin('#B9BCC2'), 0.2)
    M['chrome'] = mat_metal('chrome', hex_lin('#D5D8DE'), 0.07)
    M['nickel'] = mat_metal('nickel', hex_lin('#BDB9B0'), 0.2, scale=300.0)
    M['keybrass'] = mat_metal('key_brass', hex_lin('#E2BC74'), 0.2, scale=300.0)
    M['red'] = mat_plastic('red_plastic', (0.30, 0.004, 0.006, 1), 0.5)
    M['driver_block'] = mat_glow_metal('driver_block', hex_lin('#B9BCC2'), 0.2, (1.0, 0.035, 0.02, 1))

    H = {}
    root = empty('lock_root', coll=coll)
    H['root'] = root
    housing, front, back = build_housing(coll, M['house'], M['house_in'])
    for ob in (housing, front, back):
        ob.parent = root
    H['housing'], H['cover_front'], H['cover_back'] = housing, front, back
    plug = build_plug(coll, M['plug'], M['plug_in'])
    plug.parent = root
    H['plug'] = plug
    cam = build_cam(coll, M['brass'])
    cam.parent = plug
    H['cam'] = cam
    H['key_pins'], H['drivers'], H['springs'], H['seals'] = [], [], [], []
    for i, z in enumerate(G.PIN_Z):
        kp = key_pin_mesh(f'key_pin_{i}', float(G.KEY_PIN_L[i]), coll)
        kp.data.materials.append(M['keypin'])
        kp.parent = plug
        kp.location = (G.U_REST * MM, 0, z * MM)
        H['key_pins'].append(kp)
        dp = driver_pin_mesh(f'driver_{i}', coll)
        dp.data.materials.append(M['driver_block'] if i == G.BLOCK_PIN else M['steel'])
        dp.parent = root
        H['drivers'].append(dp)
        sp = spring_object(f'spring_{i}', 1.12, 0.17, 7, 3.6, 11.5, coll=coll, axis_sign=-1)
        sp.data.materials.append(M['steel'])
        sp.parent = root
        sp.location = (G.CAP_X * MM, 0, z * MM)
        H['springs'].append(sp)
        se = cylinder(f'seal_{i}', G.BORE_R - 0.01, G.SEAL_X[0], G.SEAL_X[1] - 0.02, n=32, axis='X',
                      center=(0, 0, z), coll=coll)
        se.data.materials.append(M['brass'])
        se.parent = root
        H['seals'].append(se)
    bolt = build_bolt(coll, M['steel'])
    bolt.parent = root
    H['bolt'] = bolt
    ls = spring_object('latch_spring', 1.25, 0.22, 6, 4.5, 9.0, coll=coll, axis_sign=1)
    ls.data.materials.append(M['steel'])
    ls.parent = root
    ls.location = (-8.0 * MM, 0, 31.4 * MM)
    H['latch_spring'] = ls
    sh = build_shackle(coll, M['chrome'])
    sh.parent = root
    H['shackle'] = sh
    hs = spring_object('heel_spring', 2.55, 0.34, 7, 6.5, 21.0, coll=coll, axis_sign=1)
    hs.data.materials.append(M['steel'])
    hs.parent = root
    hs.location = (-G.LEG_X * MM, 0, 6.5 * MM)
    hs.rotation_euler = (0, -math.pi / 2, 0)     # local +X -> +Z
    H['heel_spring'] = hs
    # keys (origin at the shoulder, s along +Z, u along +X)
    red_blade = build_key_blade('key_red', G.WRONG_CUTS, coll, M['nickel'])
    red_head = build_red_head(coll, M['red'])
    red_head.parent = red_blade
    red_blade.parent = root
    H['key_red'], H['red_head'] = red_blade, red_head
    br_blade = build_key_blade('key_brass', G.CORRECT_CUTS, coll, M['keybrass'])
    br_bow = build_brass_bow(coll, M['keybrass'])
    br_bow.parent = br_blade
    br_blade.parent = root
    H['key_brass'], H['brass_bow'] = br_blade, br_bow
    return H, M
