"""Sharma Home (bible/set.md): warm middle-class Ghaziabad apartment, late-afternoon sun from the left.

World layout (m): floor z=0, camera side -Y, back (kitchen) wall y=+1.60, window wall x=-1.70.
Honey dining table centred at TABLE; Meera stands left-front of it, Kabir sits right-back.
"""
import math
import random

import bmesh
import bpy
import numpy as np
from mathutils import Vector, Matrix, Euler

from . import common as K

TABLE = dict(c=(0.0, 0.42), w=1.30, d=0.82, h=0.762)
ROOM = dict(x0=-1.70, x1=2.05, y0=-3.0, y1=2.35, h=2.85)
POS = {
    'meera': (-0.32, 1.00), 'kabir': (0.38, 1.10),
    'calendar': (-0.30, 0.56), 'phone': (-0.55, 0.40), 'cup': (-0.62, 0.64), 'bowls': (-0.16, 0.70),
    'saucer': (0.33, 0.66), 'sponge': (-0.42, 0.74), 'rack': (1.66, 1.86), 'sink': (1.73, 0.95),
    'fridge': (-1.25, 1.95),
}
FACING = {'meera': 38.0, 'kabir': -40.0}   # degrees about Z; + turns the front (-Y) toward +X


# ------------------------------------------------------------------------------------------ materials
def mat_wall():
    m = K.principled('wall_cream', K.hex2lin('#EEDDBC'), rough=0.88, spec=0.2)
    K.color_variation(m, scale=1.6, amount=0.05)
    K.noise_bump(m, scale=160, strength=0.05)
    return m


def mat_tiles():
    m = bpy.data.materials.new('terracotta_tiles')
    m.use_nodes = True
    nb = K.NB(m.node_tree)
    b = K.bsdf(m)
    tc = nb.n('ShaderNodeTexCoord')
    br = nb.n('ShaderNodeTexBrick', Scale=1.0, **{'Mortar Size': 0.012, 'Mortar Smooth': 0.3, 'Bias': 0.0,
                                                  'Brick Width': 0.45, 'Row Height': 0.45},
              _offset=0.0, _squash_frequency=1)
    br.inputs['Color1'].default_value = K.hex2lin('#B8613A')
    br.inputs['Color2'].default_value = K.hex2lin('#A4512F')
    br.inputs['Mortar'].default_value = K.hex2lin('#8F6B55')
    nb.l(tc, 'Object', br, 'Vector')
    nz = nb.n('ShaderNodeTexNoise', Scale=3.5, Detail=4.0)
    nb.l(tc, 'Object', nz, 'Vector')
    var = nb.mix(nz.outputs['Fac'], (0.85, 0.85, 0.85, 1), (1.12, 1.08, 1.05, 1), 'MULTIPLY')
    col = nb.n('ShaderNodeMix', _data_type='RGBA', _blend_type='MULTIPLY')
    col.inputs['Factor'].default_value = 0.9
    nb.l(br, 'Color', col, 6)
    nb.L.new(var, col.inputs[7])
    nb.l(col, 2, b, 'Base Color')
    rough = nb.n('ShaderNodeMapRange', **{'To Min': 0.55, 'To Max': 0.25})
    nb.l(br, 'Fac', rough, 'Value')
    nb.l(rough, 'Result', b, 'Roughness')
    bump = nb.n('ShaderNodeBump', Strength=0.35, Distance=0.002)
    nb.l(br, 'Fac', bump, 'Height')
    nb.l(bump, 'Normal', b, 'Normal')
    b.inputs['Coat Weight'].default_value = 0.25
    b.inputs['Coat Roughness'].default_value = 0.15
    return m


def mat_wood(name='honey_wood', c1='#C98C42', c2='#9C6226', scale=2.2, coat=0.45, rough=0.35):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nb = K.NB(m.node_tree)
    b = K.bsdf(m)
    tc = nb.n('ShaderNodeTexCoord')
    mp = nb.n('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (1.0, 7.0, 1.0)
    nb.l(tc, 'Object', mp, 'Vector')
    nz = nb.n('ShaderNodeTexNoise', Scale=scale, Detail=8.0, Distortion=1.8)
    nb.l(mp, 'Vector', nz, 'Vector')
    wv = nb.n('ShaderNodeTexWave', _wave_type='RINGS', Scale=1.2 * scale, Distortion=7.0, Detail=4.0)
    nb.l(mp, 'Vector', wv, 'Vector')
    f = nb.math('ADD', nb.math('MULTIPLY', wv.outputs['Fac'], 0.6), nb.math('MULTIPLY', nz.outputs['Fac'], 0.5))
    ramp = nb.mix(f, K.hex2lin(c2), K.hex2lin(c1))
    nb.L.new(ramp, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = rough
    b.inputs['Coat Weight'].default_value = coat
    b.inputs['Coat Roughness'].default_value = 0.08
    bump = nb.n('ShaderNodeBump', Strength=0.06, Distance=0.001)
    nb.L.new(f, bump.inputs['Height'])
    nb.l(bump, 'Normal', b, 'Normal')
    return m


def mat_steel(name='steel', rough=0.22, aniso=0.6):
    m = K.principled(name, (0.78, 0.78, 0.80, 1), rough=rough, metal=1.0, aniso=aniso)
    K.noise_bump(m, scale=900, strength=0.03)
    return m


# ------------------------------------------------------------------------------------------ helpers
def place(ob, loc, rot=(0, 0, 0)):
    ob.location = loc
    ob.rotation_euler = rot
    return ob


def plank_box(name, size, loc, mat, coll, bevel=0.004):
    ob = K.box(name, size, loc, coll, bevel=bevel, segments=2)
    K.set_material(ob, mat)
    return ob


# ------------------------------------------------------------------------------------------ build
def build(coll, tex):
    """tex: dict of texture image paths (calendar faces, phone screen sequence, outside view)."""
    M = {}
    M['wall'] = mat_wall()
    M['tiles'] = mat_tiles()
    M['wood'] = mat_wood()
    M['wood_dark'] = mat_wood('chair_wood', '#B97A35', '#8A5520', 2.6, 0.35, 0.4)
    M['steel'] = mat_steel()
    M['steel_dull'] = mat_steel('steel_dull', 0.35, 0.4)
    M['sage'] = K.principled('sage_cabinet', K.hex2lin('#93A882'), rough=0.55, spec=0.35, coat=0.15)
    K.noise_bump(M['sage'], scale=220, strength=0.03)
    M['counter'] = K.principled('granite', K.hex2lin('#3B3733'), rough=0.25, spec=0.5)
    K.color_variation(M['counter'], scale=60, amount=0.35)
    M['ceiling'] = K.principled('ceiling', K.hex2lin('#F4EEE2'), rough=0.9)
    M['grille'] = K.principled('grille_black', K.hex2lin('#1E1F21'), rough=0.45, metal=0.6)
    M['fridge'] = K.principled('fridge_white', K.hex2lin('#E3E1DC'), rough=0.3, spec=0.5, coat=0.4)
    M['ivory'] = K.principled('ivory_ceramic', K.hex2lin('#F2EBDA'), rough=0.12, spec=0.5, coat=0.6)
    M['green_rim'] = K.principled('cup_green_rim', K.hex2lin('#2E8B57'), rough=0.15, coat=0.6)
    M['chai'] = K.principled('chai', K.hex2lin('#8C5A35'), rough=0.08, spec=0.5)
    M['mint'] = K.principled('phone_mint', K.hex2lin('#9FE2C3'), rough=0.45, spec=0.35)
    M['cal_cream'] = K.principled('calendar_cream', K.hex2lin('#F3E7CF'), rough=0.7)
    M['biscuit'] = K.principled('biscuit', K.hex2lin('#D9A15A'), rough=0.75)
    K.noise_bump(M['biscuit'], scale=180, strength=0.25)
    M['sponge_y'] = K.principled('sponge_yellow', K.hex2lin('#F1D23B'), rough=0.9, sss=0.2, sss_radius=(1, 0.9, 0.3), sss_scale=0.003)
    K.noise_bump(M['sponge_y'], scale=420, strength=0.45)
    M['sponge_g'] = K.principled('sponge_green', K.hex2lin('#4FA33A'), rough=0.95)
    K.noise_bump(M['sponge_g'], scale=800, strength=0.6)
    M['dal'] = K.principled('dal_stain', K.hex2lin('#D6A12E'), rough=0.6)
    M['leaf'] = K.principled('money_plant_leaf', K.hex2lin('#4E8F38'), rough=0.38, spec=0.4, sss=0.15, sss_radius=(0.4, 1, 0.3), sss_scale=0.002)
    M['pot'] = K.principled('pot_terracotta', K.hex2lin('#A85A35'), rough=0.85)
    for k in M:
        M[k].use_fake_user = False

    rx0, rx1, ry0, ry1, rh = ROOM['x0'], ROOM['x1'], ROOM['y0'], ROOM['y1'], ROOM['h']
    # floor, ceiling, walls (window opening in the left wall)
    floor = K.box('floor', (rx1 - rx0 + 0.4, ry1 - ry0 + 0.4, 0.02), ((rx0 + rx1) / 2, (ry0 + ry1) / 2, -0.01), coll)
    K.set_material(floor, M['tiles'])
    ceil = K.box('ceiling', (rx1 - rx0 + 0.4, ry1 - ry0 + 0.4, 0.02), ((rx0 + rx1) / 2, (ry0 + ry1) / 2, rh + 0.01), coll)
    K.set_material(ceil, M['ceiling'])
    back = K.box('wall_back', (rx1 - rx0 + 0.4, 0.08, rh), ((rx0 + rx1) / 2, ry1 + 0.04, rh / 2), coll)
    K.set_material(back, M['wall'])
    right = K.box('wall_right', (0.08, ry1 - ry0 + 0.4, rh), (rx1 + 0.04, (ry0 + ry1) / 2, rh / 2), coll)
    K.set_material(right, M['wall'])
    front = K.box('wall_front', (rx1 - rx0 + 0.4, 0.08, rh), ((rx0 + rx1) / 2, ry0 - 0.04, rh / 2), coll)
    K.set_material(front, M['wall'])
    win = dict(y0=-0.10, y1=1.25, z0=0.92, z1=2.18)
    # left wall in pieces around the window
    lx = rx0 - 0.04
    for nm, sy, cy, sz, cz in (
            ('wall_left_a', win['y0'] - ry0 + 0.2, (ry0 - 0.2 + win['y0']) / 2, rh, rh / 2),
            ('wall_left_b', ry1 + 0.2 - win['y1'], (win['y1'] + ry1 + 0.2) / 2, rh, rh / 2),
            ('wall_left_c', win['y1'] - win['y0'], (win['y0'] + win['y1']) / 2, win['z0'], win['z0'] / 2),
            ('wall_left_d', win['y1'] - win['y0'], (win['y0'] + win['y1']) / 2, rh - win['z1'], (win['z1'] + rh) / 2)):
        w = K.box(nm, (0.16, sy, sz), (lx - 0.04, cy, cz), coll)
        K.set_material(w, M['wall'])
    # skirting + sill
    sk = K.box('skirting_back', (rx1 - rx0, 0.012, 0.09), ((rx0 + rx1) / 2, ry1 - 0.006, 0.045), coll, bevel=0.003)
    K.set_material(sk, M['wood_dark'])
    sill = K.box('window_sill', (0.20, win['y1'] - win['y0'] + 0.10, 0.035), (rx0 + 0.06, (win['y0'] + win['y1']) / 2, win['z0'] - 0.017), coll, bevel=0.005)
    K.set_material(sill, K.principled('sill_stone', K.hex2lin('#CFC5B3'), rough=0.4))
    build_window(coll, M, win, tex)
    build_kitchen(coll, M)
    build_fridge(coll, M)
    build_sink_rack(coll, M)
    t = build_table(coll, M)
    chairs = build_chairs(coll, M)
    props = build_props(coll, M, tex)
    lights = build_lights(coll, win)
    return dict(M=M, table=t, chairs=chairs, props=props, lights=lights, win=win)


def build_window(coll, M, win, tex):
    x = ROOM['x0']
    y0, y1, z0, z1 = win['y0'], win['y1'], win['z0'], win['z1']
    frame_m = K.principled('window_frame', K.hex2lin('#E8E2D6'), rough=0.5)
    # frame
    for nm, size, loc in (('wf_top', (0.12, y1 - y0 + 0.08, 0.06), (x + 0.0, (y0 + y1) / 2, z1 + 0.03)),
                          ('wf_bot', (0.12, y1 - y0 + 0.08, 0.05), (x + 0.0, (y0 + y1) / 2, z0 + 0.0)),
                          ('wf_l', (0.12, 0.05, z1 - z0), (x, y0, (z0 + z1) / 2)),
                          ('wf_r', (0.12, 0.05, z1 - z0), (x, y1, (z0 + z1) / 2)),
                          ('wf_mid', (0.10, 0.035, z1 - z0), (x, (y0 + y1) / 2, (z0 + z1) / 2))):
        ob = K.box(nm, size, loc, coll, bevel=0.006)
        K.set_material(ob, frame_m)
    # decorative grille (bars + a lozenge pattern)
    ny = 9
    for i in range(1, ny):
        yy = y0 + (y1 - y0) * i / ny
        ob = K.cylinder(f'grille_v{i}', 0.0075, z1 - z0, (x + 0.03, yy, z0), 12, coll)
        K.set_material(ob, M['grille'])
    for j in range(1, 4):
        zz = z0 + (z1 - z0) * j / 4
        ob = K.box(f'grille_h{j}', (0.012, y1 - y0, 0.018), (x + 0.03, (y0 + y1) / 2, zz), coll, bevel=0.002)
        K.set_material(ob, M['grille'])
    for i in range(ny):
        for j in range(4):
            yc = y0 + (y1 - y0) * (i + 0.5) / ny
            zc = z0 + (z1 - z0) * (j + 0.5) / 4
            ob = K.torus(f'grille_o{i}_{j}', 0.035, 0.0045, (x + 0.03, yc, zc), 24, 8, coll)
            ob.rotation_euler = (0, math.radians(90), 0)
            ob.scale = (1, 0.8, 1.25)
            K.set_material(ob, M['grille'])
    # glass panes (open: the left pane swung in) and outside view (emissive backdrop)
    out_m, _ = K.image_material('outside_view', tex['outside'], rough=1.0, emission=3.2)
    K.bsdf(out_m).inputs['Base Color'].default_value = (0, 0, 0, 1)
    bd = K.new_mesh_obj('outside_backdrop', [(x - 1.6, -2.2, 0.2), (x - 1.6, 3.4, 0.2), (x - 1.6, 3.4, 3.6), (x - 1.6, -2.2, 3.6)],
                        [(0, 1, 2, 3)], coll, smooth=False)
    uv = bd.data.uv_layers.new(name='UVMap')
    for li, (u, v) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[li].uv = (u, v)
    K.set_material(bd, out_m)
    bd.visible_shadow = False
    # curtains: two cotton panels with folds, pulled to the sides, light ochre stripes on cream
    cur_m = bpy.data.materials.new('curtain_cotton')
    cur_m.use_nodes = True
    nb = K.NB(cur_m.node_tree)
    b = K.bsdf(cur_m)
    tc = nb.n('ShaderNodeTexCoord')
    wv = nb.n('ShaderNodeTexWave', _wave_type='BANDS', _bands_direction='Z', Scale=9.0, Distortion=0.0)
    nb.l(tc, 'Object', wv, 'Vector')
    stripe = nb.math('GREATER_THAN', wv.outputs['Fac'], 0.82)
    col = nb.mix(stripe, K.hex2lin('#F3E6CC'), K.hex2lin('#D99A45'))
    nb.L.new(col, b.inputs['Base Color'])
    b.inputs['Roughness'].default_value = 0.9
    b.inputs['Sheen Weight'].default_value = 0.4
    b.inputs['Subsurface Weight'].default_value = 0.0
    b.inputs['Transmission Weight'].default_value = 0.25
    for side, ya, yb in (('a', y0 - 0.18, y0 + 0.16), ('b', y1 - 0.16, y1 + 0.20)):
        verts, faces = [], []
        nu, nv = 28, 16
        for j in range(nv):
            z = z1 + 0.12 - (z1 - z0 + 0.35) * j / (nv - 1)
            for i in range(nu):
                u = i / (nu - 1)
                yy = ya + (yb - ya) * u
                xx = x + 0.12 + 0.028 * math.sin(u * math.pi * 9) * (0.6 + 0.4 * j / nv)
                verts.append((xx, yy, z))
        for j in range(nv - 1):
            for i in range(nu - 1):
                faces.append((j * nu + i, j * nu + i + 1, (j + 1) * nu + i + 1, (j + 1) * nu + i))
        ob = K.new_mesh_obj(f'curtain_{side}', verts, faces, coll)
        sol = ob.modifiers.new('sol', 'SOLIDIFY')
        sol.thickness = 0.003
        K.add_subsurf(ob, 1, 1)
        K.set_material(ob, cur_m)
    rod = K.cylinder('curtain_rod', 0.012, y1 - y0 + 0.6, (x + 0.12, y0 - 0.3, z1 + 0.14), 16, coll)
    rod.rotation_euler = (math.radians(-90), 0, 0)
    K.set_material(rod, M['steel_dull'])
    # money plant in a terracotta pot on the sill, vines trailing
    pot = K.lathe('money_plant_pot', [(0.05, 0.0), (0.075, 0.02), (0.085, 0.13), (0.092, 0.14), (0.088, 0.15)], 32, coll)
    place(pot, (x + 0.075, y0 + 0.12, z0))
    K.set_material(pot, M['pot'])
    soil = K.cylinder('soil', 0.08, 0.005, (x + 0.075, y0 + 0.12, z0 + 0.125), 24, coll)
    K.set_material(soil, K.principled('soil', K.hex2lin('#3A2A1E'), rough=1.0))
    leaves = money_plant(coll, M, Vector((x + 0.075, y0 + 0.12, z0 + 0.13)))
    return leaves


def leaf_mesh():
    """Heart-shaped pothos leaf, ~6 cm, slightly cupped, tip along +Y."""
    verts, faces = [], []
    nu, nv = 9, 10
    for j in range(nv):
        v = j / (nv - 1)
        half = 0.032 * math.sin(math.pi * min(1, v * 1.08)) ** 0.8 * (1.0 + 0.35 * (1 - v) ** 3)
        y = -0.008 + 0.066 * v
        for i in range(nu):
            u = i / (nu - 1) * 2 - 1
            x = half * u
            z = 0.006 * (1 - u * u) - 0.004 * v
            verts.append((x, y, z))
    for j in range(nv - 1):
        for i in range(nu - 1):
            faces.append((j * nu + i, j * nu + i + 1, (j + 1) * nu + i + 1, (j + 1) * nu + i))
    me = bpy.data.meshes.new('pothos_leaf')
    me.from_pydata(verts, [], faces)
    me.shade_smooth()
    return me


def money_plant(coll, M, base):
    rnd = random.Random(11)
    leaf = leaf_mesh()
    vine_m = K.principled('vine', K.hex2lin('#5D8A3A'), rough=0.6)
    obs = []
    for v in range(6):
        ang = rnd.uniform(0, 2 * math.pi)
        pts = []
        p = Vector(base) + Vector((math.cos(ang) * 0.03, math.sin(ang) * 0.03, 0))
        d = Vector((0.4 * math.cos(ang) + 0.6, math.sin(ang) * 0.6, 0.5)).normalized()
        for k in range(14):
            pts.append(p.copy())
            d = (d + Vector((0, 0, -0.25 if k > 3 else 0.05)) + Vector((rnd.uniform(-.2, .2), rnd.uniform(-.2, .2), 0))).normalized()
            p = p + d * 0.045
            if p.z < base.z - 0.40:
                break
        cd = bpy.data.curves.new(f'vine{v}', 'CURVE')
        cd.dimensions = '3D'
        cd.bevel_depth = 0.0025
        sp = cd.splines.new('NURBS')
        sp.points.add(len(pts) - 1)
        for i, q in enumerate(pts):
            sp.points[i].co = (q.x, q.y, q.z, 1)
        sp.use_endpoint_u = True
        ob = bpy.data.objects.new(f'vine{v}', cd)
        coll.objects.link(ob)
        cd.materials.append(vine_m)
        for k, q in enumerate(pts[1:], 1):
            lf = bpy.data.objects.new(f'leaf{v}_{k}', leaf)
            coll.objects.link(lf)
            lf.location = q
            lf.rotation_euler = (rnd.uniform(-0.9, 0.6), rnd.uniform(-0.6, 0.6), rnd.uniform(0, 6.28))
            sc = rnd.uniform(0.7, 1.15) * (0.7 + 0.3 * k / len(pts))
            lf.scale = (sc, sc, sc)
            K.set_material(lf, M['leaf'])
            obs.append(lf)
    return obs


def build_kitchen(coll, M):
    y = ROOM['y1']
    x0, x1 = -0.85, 1.05
    # lower cabinets + counter
    base = K.box('cab_base', (x1 - x0, 0.58, 0.84), ((x0 + x1) / 2, y - 0.30, 0.42), coll, bevel=0.006)
    K.set_material(base, M['sage'])
    n = 4
    for i in range(n):
        xx = x0 + (x1 - x0) * (i + 0.5) / n
        door = K.box(f'cab_door{i}', ((x1 - x0) / n - 0.02, 0.02, 0.66), (xx, y - 0.595, 0.43), coll, bevel=0.008)
        K.set_material(door, M['sage'])
        h = K.box(f'cab_handle{i}', (0.012, 0.025, 0.12), (xx + 0.17 * (1 if i % 2 else -1), y - 0.615, 0.62), coll, bevel=0.004)
        K.set_material(h, M['steel'])
    top = K.box('counter', (x1 - x0 + 0.04, 0.62, 0.035), ((x0 + x1) / 2, y - 0.31, 0.86), coll, bevel=0.004)
    K.set_material(top, M['counter'])
    # tiled backsplash (light cream tiles)
    bs = K.box('backsplash', (x1 - x0, 0.01, 0.62), ((x0 + x1) / 2, y - 0.006, 1.19), coll)
    tm = mat_tiles()
    tm.name = 'backsplash_tiles'
    nodes = tm.node_tree.nodes
    br = [n_ for n_ in nodes if n_.type == 'TEX_BRICK'][0]
    br.inputs['Color1'].default_value = K.hex2lin('#E9E1D0')
    br.inputs['Color2'].default_value = K.hex2lin('#DCD2BE')
    br.inputs['Mortar'].default_value = K.hex2lin('#BDB2A0')
    br.inputs['Brick Width'].default_value = 0.15
    br.inputs['Row Height'].default_value = 0.075
    K.set_material(bs, tm)
    # wall cabinets
    up = K.box('cab_wall', (x1 - x0, 0.34, 0.62), ((x0 + x1) / 2, y - 0.17, 1.92), coll, bevel=0.006)
    K.set_material(up, M['sage'])
    for i in range(n):
        xx = x0 + (x1 - x0) * (i + 0.5) / n
        door = K.box(f'cabw_door{i}', ((x1 - x0) / n - 0.02, 0.02, 0.58), (xx, y - 0.345, 1.92), coll, bevel=0.008)
        K.set_material(door, M['sage'])
        h = K.box(f'cabw_handle{i}', (0.012, 0.025, 0.10), (xx + 0.17 * (1 if i % 2 else -1), y - 0.365, 1.70), coll, bevel=0.004)
        K.set_material(h, M['steel'])
    # steel utensils: a hanging rail with ladles + a row of steel dabbas (containers) and a pressure cooker
    rail = K.cylinder('utensil_rail', 0.008, 0.9, (0.0, y - 0.03, 1.45), 12, coll)
    rail.rotation_euler = (0, math.radians(90), 0)
    rail.location = (-0.45, y - 0.03, 1.45)
    K.set_material(rail, M['steel'])
    for i in range(7):
        xx = -0.40 + i * 0.13
        L = 0.24 + 0.05 * (i % 3)
        h = K.cylinder(f'ladle_h{i}', 0.004, L, (xx, y - 0.035, 1.45 - L), 8, coll)
        K.set_material(h, M['steel'])
        bowl = K.lathe(f'ladle_b{i}', [(0.0, 0.0), (0.028, 0.006), (0.034, 0.02), (0.033, 0.022)], 20, coll)
        place(bowl, (xx, y - 0.05, 1.45 - L - 0.02), (math.radians(95), 0, 0))
        K.set_material(bowl, M['steel'])
    for i in range(5):
        xx = -0.75 + i * 0.13
        hgt = 0.14 + 0.04 * (i % 2)
        d = K.lathe(f'dabba{i}', [(0.0, 0.0), (0.05, 0.0), (0.052, 0.004), (0.052, hgt), (0.048, hgt + 0.006), (0.0, hgt + 0.01)], 32, coll)
        place(d, (xx, y - 0.22, 0.8775))
        K.set_material(d, M['steel'])
    pc = K.lathe('pressure_cooker', [(0.0, 0.0), (0.10, 0.0), (0.11, 0.01), (0.11, 0.16), (0.10, 0.17), (0.0, 0.175)], 40, coll)
    place(pc, (0.55, y - 0.30, 0.8775))
    K.set_material(pc, M['steel_dull'])
    st = K.box('stove', (0.62, 0.42, 0.08), (0.62, y - 0.30, 0.92), coll, bevel=0.01)
    K.set_material(st, K.principled('stove_black', K.hex2lin('#26262A'), rough=0.3, coat=0.5))
    place(pc, (0.48, y - 0.30, 0.96))


def build_fridge(coll, M):
    x, y = POS['fridge']
    f = K.box('fridge', (0.62, 0.64, 1.72), (x, y, 0.86), coll, bevel=0.03, segments=4)
    K.set_material(f, M['fridge'])
    door_line = K.box('fridge_gap', (0.60, 0.004, 0.006), (x, y - 0.322, 1.18), coll)
    K.set_material(door_line, K.principled('gap', (0.05, 0.05, 0.05, 1), rough=0.6))
    h = K.box('fridge_handle', (0.025, 0.03, 0.42), (x + 0.26, y - 0.335, 1.42), coll, bevel=0.008)
    K.set_material(h, M['steel'])
    # fruit magnets on the door: mango, banana, apple, orange, grapes, strawberry, watermelon slice
    rnd = random.Random(3)
    fruits = [('#F6B02E', (0.035, 0.018, 0.026)), ('#F3D34A', (0.045, 0.012, 0.014)), ('#D43B2D', (0.024, 0.018, 0.024)),
              ('#F28A1B', (0.024, 0.016, 0.024)), ('#7A3D8F', (0.022, 0.014, 0.03)), ('#E2384B', (0.02, 0.014, 0.024)),
              ('#55A847', (0.03, 0.012, 0.022))]
    for i, (col, sz) in enumerate(fruits):
        mg = bpy.data.objects.new(f'magnet{i}', _ellipsoid(f'magnet{i}', sz))
        coll.objects.link(mg)
        mg.location = (x - 0.18 + (i % 4) * 0.11 + rnd.uniform(-0.02, 0.02), y - 0.325 - sz[1] * 0.5, 1.30 + (i // 4) * 0.13 + rnd.uniform(-0.02, 0.02))
        mg.rotation_euler = (0, rnd.uniform(-0.6, 0.6), 0)
        K.set_material(mg, K.principled(f'magnet_m{i}', K.hex2lin(col), rough=0.3, coat=0.5))
        if i == 0:
            leaf = bpy.data.objects.new('magnet_leaf', _ellipsoid('ml', (0.012, 0.006, 0.006)))
            coll.objects.link(leaf)
            leaf.location = mg.location + Vector((0.02, -0.006, 0.022))
            K.set_material(leaf, M['leaf'])


def _ellipsoid(name, size):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    return me


def build_sink_rack(coll, M):
    x, y = POS['sink']
    # right counter along the right wall
    cx = ROOM['x1'] - 0.32
    base = K.box('cab_right', (0.60, 1.80, 0.84), (cx, 1.15, 0.42), coll, bevel=0.006)
    K.set_material(base, M['sage'])
    top = K.box('counter_right', (0.64, 1.84, 0.035), (cx, 1.15, 0.86), coll, bevel=0.004)
    K.set_material(top, M['counter'])
    for i in range(3):
        door = K.box(f'cabr_door{i}', (0.02, 0.56, 0.66), (cx - 0.305, 0.55 + i * 0.59, 0.43), coll, bevel=0.008)
        K.set_material(door, M['sage'])
    # steel sink basin (cut look: a recessed box) + tap
    sy0 = POS['sink'][1]
    sink = K.box('sink_basin', (0.42, 0.52, 0.02), (cx, sy0, 0.879), coll, bevel=0.01)
    K.set_material(sink, M['steel'])
    tap = K.cylinder('tap', 0.012, 0.25, (cx + 0.18, sy0, 0.88), 16, coll)
    K.set_material(tap, M['steel'])
    spout = K.cylinder('tap_spout', 0.010, 0.16, (cx + 0.18, sy0, 1.12), 16, coll)
    spout.rotation_euler = (0, math.radians(-90), 0)
    K.set_material(spout, M['steel'])
    # drying rack with washed steel plates, glasses and katoris
    rx, ry = POS['rack']
    rx = cx - 0.04
    rk = K.box('rack_base', (0.36, 0.44, 0.012), (rx, ry, 0.885), coll, bevel=0.003)
    K.set_material(rk, M['steel'])
    for i in range(9):
        yy = ry - 0.20 + i * 0.05
        for xx in (rx - 0.16, rx + 0.16):
            w = K.cylinder(f'rack_wire{i}_{xx:.2f}', 0.003, 0.20, (xx, yy, 0.885), 8, coll)
            K.set_material(w, M['steel'])
    for i in range(5):
        p = K.lathe(f'rack_plate{i}', [(0.0, 0.0), (0.10, 0.004), (0.13, 0.018), (0.132, 0.02)], 40, coll)
        place(p, (rx - 0.03, ry - 0.16 + i * 0.07, 1.02), (math.radians(80), 0, math.radians(90)))
        K.set_material(p, M['steel'])
    for i in range(3):
        g = K.lathe(f'rack_glass{i}', [(0.0, 0.0), (0.032, 0.0), (0.038, 0.11), (0.036, 0.112)], 32, coll, cap_bottom=True)
        place(g, (rx + 0.11, ry - 0.12 + i * 0.09, 0.98), (math.radians(180), 0, 0))
        K.set_material(g, M['steel'])
    for i in range(3):
        k = K.lathe(f'rack_katori{i}', [(0.0, 0.0), (0.04, 0.002), (0.055, 0.03), (0.056, 0.035)], 32, coll)
        place(k, (rx + 0.08, ry + 0.16 - i * 0.004, 0.90 + i * 0.03), (math.radians(180), 0, 0))
        K.set_material(k, M['steel'])


def build_table(coll, M):
    cx, cy = TABLE['c']
    w, d, h = TABLE['w'], TABLE['d'], TABLE['h']
    top = K.box('table_top', (w, d, 0.038), (cx, cy, h - 0.019), coll, bevel=0.008, segments=3)
    K.set_material(top, M['wood'])
    apron = K.box('table_apron', (w - 0.12, d - 0.12, 0.09), (cx, cy, h - 0.085), coll, bevel=0.004)
    K.set_material(apron, M['wood'])
    for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        leg = K.lathe(f'table_leg{i}', [(0.028, 0.0), (0.024, 0.08), (0.03, 0.5), (0.034, 0.62), (0.036, h - 0.04)], 20, coll, cap_bottom=True, cap_top=True)
        place(leg, (cx + sx * (w / 2 - 0.08), cy + sy * (d / 2 - 0.08), 0))
        K.set_material(leg, M['wood'])
    return top


def build_chairs(coll, M):
    cx, cy = TABLE['c']
    out = {}
    for nm, (x, y, rz) in {'kabir': (POS['kabir'][0] + 0.02, POS['kabir'][1] + 0.06, math.radians(180 + FACING['kabir']))}.items():
        seat = K.box(f'chair_{nm}_seat', (0.44, 0.42, 0.04), (0, 0, 0.45), coll, bevel=0.01)
        back = K.box(f'chair_{nm}_back', (0.42, 0.03, 0.42), (0, -0.20, 0.72), coll, bevel=0.01)
        rail = K.box(f'chair_{nm}_rail', (0.40, 0.035, 0.07), (0, -0.20, 0.90), coll, bevel=0.01)
        parts = [seat, back, rail]
        for i, (sx, sy) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
            leg = K.box(f'chair_{nm}_leg{i}', (0.035, 0.035, 0.45 if sy > 0 else 0.92), (sx * 0.19, sy * 0.18, (0.45 if sy > 0 else 0.92) / 2), coll, bevel=0.006)
            parts.append(leg)
        root = bpy.data.objects.new(f'chair_{nm}', None)
        coll.objects.link(root)
        for p in parts:
            p.parent = root
            K.set_material(p, M['wood_dark'])
        root.location = (x, y, 0)
        root.rotation_euler = (0, 0, rz)
        out[nm] = root
    return out


def build_props(coll, M, tex):
    P = {}
    z = TABLE['h']
    # --- phone (mint case, screen = image sequence)
    px, py = POS['phone']
    body = K.box('phone_case', (0.078, 0.162, 0.010), (0, 0, 0.005), coll, bevel=0.009, segments=4)
    K.set_material(body, M['mint'])
    scr_m, scr_tex = K.image_material('phone_screen', tex['phone_first'], rough=0.08, emission=1.6, interp='Linear')
    img = scr_tex.image
    img.source = 'SEQUENCE'
    scr_tex.image_user.frame_duration = 840
    scr_tex.image_user.frame_start = 1
    scr_tex.image_user.frame_offset = 0
    scr_tex.image_user.use_auto_refresh = True
    K.bsdf(scr_m).inputs['Coat Weight'].default_value = 1.0
    K.bsdf(scr_m).inputs['Coat Roughness'].default_value = 0.03
    scr = K.new_mesh_obj('phone_screen', [(-0.034, -0.074, 0.0106), (0.034, -0.074, 0.0106), (0.034, 0.074, 0.0106), (-0.034, 0.074, 0.0106)],
                         [(0, 1, 2, 3)], coll, smooth=False)
    uv = scr.data.uv_layers.new(name='UVMap')
    for li, (u, v) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[li].uv = (u, v)
    K.set_material(scr, scr_m)
    phone = bpy.data.objects.new('phone', None)
    coll.objects.link(phone)
    body.parent = phone
    scr.parent = phone
    phone.location = (px, py, z)
    phone.rotation_euler = (0, 0, math.radians(-18))
    P['phone'] = phone
    P['phone_screen_tex'] = scr_tex
    # --- desk calendar: cream A-frame stand; a steel rail on top; १५ आज card fixed on the front face;
    #     the १४ (blue) and १६ (orange) cards are flip tabs: up = hidden (cream back), down = date shown
    cx, cy = POS['calendar']
    cal = bpy.data.objects.new('calendar', None)
    coll.objects.link(cal)
    cal.location = (cx, cy, z)
    cal.rotation_euler = (0, 0, math.radians(-10))
    th = math.atan2(0.042, 0.20)
    CAL_TILT = th
    for nm, sg in (('front', -1), ('back', 1)):
        pan = K.box(f'cal_stand_{nm}', (0.31, 0.006, 0.204), (0, sg * 0.021, 0.100), coll, bevel=0.002)
        pan.rotation_euler = (sg * th, 0, 0)
        pan.parent = cal
        K.set_material(pan, M['cal_cream'])
    rail = K.cylinder('cal_rail', 0.0032, 0.31, (-0.155, 0.0, 0.203), 12, coll)
    rail.rotation_euler = (0, math.radians(90), 0)
    rail.parent = cal
    K.set_material(rail, M['steel'])
    for xr in (-0.13, -0.045, 0.045, 0.13):
        ring = K.torus(f'cal_ring{xr:+.2f}', 0.0062, 0.0011, (xr, 0, 0.203), 24, 8, coll)
        ring.rotation_euler = (0, math.radians(90), 0)
        ring.parent = cal
        K.set_material(ring, M['steel'])
    cards = {}
    for key, xoff, w in (('14', -0.101, 0.092), ('15', 0.0, 0.104), ('16', 0.101, 0.092)):
        hinge = bpy.data.objects.new(f'cal_hinge_{key}', None)
        coll.objects.link(hinge)
        hinge.parent = cal
        hinge.location = (xoff, 0.0, 0.203)
        hinge.rotation_euler = (-th, 0, 0)
        hgt = 0.170 if key == '15' else 0.146
        verts = [(-w / 2, 0, -hgt), (w / 2, 0, -hgt), (w / 2, 0, 0), (-w / 2, 0, 0)]
        card = K.new_mesh_obj(f'cal_card_{key}', verts, [(0, 1, 2, 3)], coll, smooth=False)
        uv = card.data.uv_layers.new(name='UVMap')
        for li, (u, v) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv.data[li].uv = (u, v)
        sol = card.modifiers.new('sol', 'SOLIDIFY')
        sol.thickness = 0.0012
        sol.offset = -1.0
        front_m, _ = K.image_material(f'cal_face_{key}', tex[f'cal_{key}'], rough=0.55, interp='Linear')
        card.data.materials.append(front_m)
        card.data.materials.append(M['cal_cream'])
        sol.material_offset = 1
        sol.material_offset_rim = 1
        card.parent = hinge
        card.location = (0, -(0.0045 if key == '15' else 0.0062), 0)
        cards[key] = hinge
        hinge['front'] = -th
    P['calendar'] = cal
    P['cal_cards'] = cards
    P['cal_tilt'] = th
    # --- chai cup (ivory, green rim) with chai, on the table near Meera
    ux, uy = POS['cup']
    cup = K.lathe('chai_cup', [(0.0, 0.0), (0.024, 0.0), (0.027, 0.004), (0.033, 0.06), (0.036, 0.075), (0.0335, 0.076),
                               (0.031, 0.072), (0.026, 0.008), (0.0, 0.007)], 40, coll, cap_bottom=True)
    K.set_material(cup, M['ivory'])
    rim = K.torus('chai_cup_rim', 0.0348, 0.0021, (0, 0, 0.0755), 48, 10, coll)
    K.set_material(rim, M['green_rim'])
    rim.parent = cup
    handle = K.torus('chai_cup_handle', 0.016, 0.0045, (0.040, 0, 0.042), 32, 10, coll)
    handle.rotation_euler = (math.radians(90), 0, 0)
    handle.scale = (0.85, 1.0, 1.15)
    handle.parent = cup
    K.set_material(handle, M['ivory'])
    chai = K.cylinder('chai_liquid', 0.0315, 0.001, (0, 0, 0.060), 40, coll)
    chai.parent = cup
    K.set_material(chai, M['chai'])
    place(cup, (ux, uy, z), (0, 0, math.radians(200)))
    P['cup'] = cup
    # --- steel bowls (katori) with dal residue, a small stack Meera slides
    bx, by = POS['bowls']
    bowls = bpy.data.objects.new('bowls', None)
    coll.objects.link(bowls)
    bowls.location = (bx, by, z)
    for i, (dx, dy, dz) in enumerate(((0, 0, 0), (0.115, 0.02, 0), (0.05, 0.0, 0.032))):
        k = K.lathe(f'bowl{i}', [(0.0, 0.0), (0.03, 0.0), (0.036, 0.004), (0.052, 0.034), (0.054, 0.040), (0.051, 0.040),
                                 (0.049, 0.035), (0.033, 0.006), (0.0, 0.005)], 40, coll, cap_bottom=True)
        k.parent = bowls
        k.location = (dx, dy, dz)
        K.set_material(k, M['steel'])
        stain = K.lathe(f'bowl{i}_dal', [(0.0, 0.006), (0.030, 0.008), (0.042, 0.02), (0.046, 0.027)], 32, coll, cap_bottom=False)
        stain.parent = k
        stain.scale = (1.0, 0.95, 1.0)
        dm = K.principled(f'dal{i}', K.hex2lin('#C9932A'), rough=0.55, alpha=1.0)
        K.color_variation(dm, scale=60.0, amount=0.4)
        K.set_material(stain, dm)
        spoon = None
    P['bowls'] = bowls
    # --- biscuit saucer near Kabir
    sx, sy = POS['saucer']
    sau = K.lathe('saucer', [(0.0, 0.0), (0.045, 0.0), (0.05, 0.004), (0.075, 0.014), (0.078, 0.016), (0.0, 0.006)], 48, coll)
    K.set_material(sau, M['ivory'])
    place(sau, (sx, sy, z))
    rnd = random.Random(5)
    bis = []
    for i in range(5):
        b = K.cylinder(f'biscuit{i}', 0.026, 0.006, (rnd.uniform(-0.025, 0.025), rnd.uniform(-0.025, 0.025), 0.008 + i * 0.0045), 32, coll, bevel=0.002)
        b.rotation_euler = (rnd.uniform(-0.12, 0.12), rnd.uniform(-0.12, 0.12), rnd.uniform(0, 6.28))
        b.parent = sau
        K.set_material(b, M['biscuit'])
        bis.append(b)
    P['saucer'] = sau
    P['biscuits'] = bis
    # --- yellow-green sponge (scrub layer on top), next to the bowls
    gx, gy = POS['sponge']
    sp = bpy.data.objects.new('sponge', None)
    coll.objects.link(sp)
    sp.location = (gx, gy, z)
    sy_ = K.box('sponge_foam', (0.095, 0.064, 0.026), (0, 0, 0.013), coll, bevel=0.008, segments=3)
    sg_ = K.box('sponge_scrub', (0.095, 0.064, 0.008), (0, 0, 0.030), coll, bevel=0.003, segments=2)
    for o, m in ((sy_, M['sponge_y']), (sg_, M['sponge_g'])):
        o.parent = sp
        K.set_material(o, m)
    P['sponge'] = sp
    return P


def build_lights(coll, win):
    """Late-afternoon sun through the left window + sky fill from the window + soft interior bounce."""
    sc = bpy.context.scene
    L = {}
    sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN'))
    coll.objects.link(sun)
    sun.data.energy = 6.5
    sun.data.angle = math.radians(1.6)
    sun.data.color = (1.0, 0.72, 0.45)
    # from the left (-X), low and slightly from the back: lights the faces turned toward the window
    d = Vector((1.0, 0.28, -0.42)).normalized()
    sun.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    L['sun'] = sun
    sky = bpy.data.objects.new('window_sky', bpy.data.lights.new('window_sky', 'AREA'))
    coll.objects.link(sky)
    sky.data.shape = 'RECTANGLE'
    sky.data.size = win['y1'] - win['y0']
    sky.data.size_y = win['z1'] - win['z0']
    sky.data.energy = 140
    sky.data.color = (1.0, 0.86, 0.68)
    sky.location = (ROOM['x0'] + 0.05, (win['y0'] + win['y1']) / 2, (win['z0'] + win['z1']) / 2)
    sky.rotation_euler = (0, math.radians(90), 0)
    sky.data.spread = math.radians(110)
    L['sky'] = sky
    bounce = bpy.data.objects.new('bounce', bpy.data.lights.new('bounce', 'AREA'))
    coll.objects.link(bounce)
    bounce.data.size = 2.0
    bounce.data.energy = 55
    bounce.data.color = (1.0, 0.84, 0.66)
    bounce.location = (0.6, -1.6, 2.6)
    bounce.rotation_euler = (Vector((0.0, 0.5, 1.0)) - bounce.location).to_track_quat('-Z', 'Y').to_euler()
    L['bounce'] = bounce
    kitchen = bpy.data.objects.new('kitchen_tube', bpy.data.lights.new('kitchen_tube', 'AREA'))
    coll.objects.link(kitchen)
    kitchen.data.shape = 'RECTANGLE'
    kitchen.data.size, kitchen.data.size_y = 1.2, 0.08
    kitchen.data.energy = 18
    kitchen.data.color = (1.0, 0.93, 0.82)
    kitchen.location = (0.1, ROOM['y1'] - 0.40, 1.58)
    kitchen.rotation_euler = (0, 0, 0)
    L['kitchen'] = kitchen
    w = bpy.data.worlds.new('world')
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.55, 0.42, 0.30, 1)
    w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.08
    return L
