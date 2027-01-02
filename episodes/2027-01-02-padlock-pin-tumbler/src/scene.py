"""Assemble the scene (lock, studio, camera), pose it from motion.state(t), bake keyframes, save .blend.

usage:
  python scene.py build                 -> WORK/scene.blend (lock + studio + camera + hands, baked)
  python scene.py stills T1 T2 ... [--res 540x960 --spp 32]   (builds in memory, poses, renders)
"""
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector, Matrix, Quaternion  # noqa: E402

import lockgeo as G  # noqa: E402
import motion as MO  # noqa: E402
from b3d import MM, new_mat, link, hex_lin  # noqa: E402
import build_lock as BL  # noqa: E402

WORK = os.environ.get('PADLOCK_WORK', '/projects/sandbox/.work/padlock')
BLEND = os.path.join(WORK, 'scene.blend')
LOCK_POS = Vector((0.0, 0.0, 0.0))        # lock_root world position (m)


# ------------------------------------------------------------------ studio
def setup_world():
    sc = bpy.context.scene
    w = bpy.data.worlds.new('studio')
    sc.world = w
    nt = w.node_tree
    nt.nodes.clear()
    N = nt.nodes.new
    L = nt.links.new
    out = N('ShaderNodeOutputWorld')
    out.location = (900, 0)
    lp = N('ShaderNodeLightPath')
    lp.location = (300, 300)
    tc = N('ShaderNodeTexCoord')
    tc.location = (-900, 0)
    sep = N('ShaderNodeSeparateXYZ')
    sep.location = (-700, 0)
    L(tc.outputs['Generated'], sep.inputs['Vector'])
    # reflection environment: soft top light, warm left strip, cool right strip, dark floor
    def band(axis_out, lo, hi, name):
        mr = N('ShaderNodeMapRange')
        mr.interpolation_type = 'SMOOTHSTEP'
        mr.inputs['From Min'].default_value = lo
        mr.inputs['From Max'].default_value = hi
        L(axis_out, mr.inputs['Value'])
        mr.label = name
        return mr
    top = band(sep.outputs['Z'], 0.35, 0.95, 'top')
    left = band(sep.outputs['X'], -0.55, -0.95, 'left')
    right = band(sep.outputs['X'], 0.6, 0.95, 'right')
    c_top = N('ShaderNodeMix')
    c_top.data_type = 'RGBA'
    c_top.inputs[6].default_value = (0.010, 0.011, 0.014, 1)
    c_top.inputs[7].default_value = (0.55, 0.52, 0.48, 1)
    L(top.outputs['Result'], c_top.inputs['Factor'])
    c_l = N('ShaderNodeMix')
    c_l.data_type = 'RGBA'
    c_l.blend_type = 'ADD'
    c_l.inputs[7].default_value = (0.42, 0.30, 0.18, 1)
    L(c_top.outputs[2], c_l.inputs[6])
    L(left.outputs['Result'], c_l.inputs['Factor'])
    c_r = N('ShaderNodeMix')
    c_r.data_type = 'RGBA'
    c_r.blend_type = 'ADD'
    c_r.inputs[7].default_value = (0.10, 0.16, 0.30, 1)
    L(c_l.outputs[2], c_r.inputs[6])
    L(right.outputs['Result'], c_r.inputs['Factor'])
    env = N('ShaderNodeBackground')
    env.location = (500, -100)
    env.inputs['Strength'].default_value = 0.55
    L(c_r.outputs[2], env.inputs['Color'])
    # camera sees a deep midnight gradient
    camg = band(sep.outputs['Z'], -0.2, 0.7, 'camgrad')
    c_cam = N('ShaderNodeMix')
    c_cam.data_type = 'RGBA'
    c_cam.inputs[6].default_value = (0.0045, 0.0060, 0.0105, 1)
    c_cam.inputs[7].default_value = (0.0015, 0.0020, 0.0040, 1)
    L(camg.outputs['Result'], c_cam.inputs['Factor'])
    bg = N('ShaderNodeBackground')
    bg.location = (500, 100)
    bg.inputs['Strength'].default_value = 1.0
    L(c_cam.outputs[2], bg.inputs['Color'])
    mix = N('ShaderNodeMixShader')
    mix.location = (700, 0)
    L(lp.outputs['Is Camera Ray'], mix.inputs['Fac'])
    L(env.outputs['Background'], mix.inputs[1])
    L(bg.outputs['Background'], mix.inputs[2])
    L(mix.outputs['Shader'], out.inputs['Surface'])


def area_light(name, loc, target, size, energy, color, size_y=None, spread=180):
    ld = bpy.data.lights.new(name, 'AREA')
    ld.energy = energy
    ld.color = color
    if size_y:
        ld.shape = 'RECTANGLE'
        ld.size = size
        ld.size_y = size_y
    else:
        ld.shape = 'DISK'
        ld.size = size
    ld.spread = math.radians(spread)
    ob = bpy.data.objects.new(name, ld)
    link(ob)
    ob.location = loc
    d = Vector(target) - Vector(loc)
    ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    return ob


def setup_lights():
    c = Vector((0, 0, 0.035))
    area_light('key', c + Vector((-0.30, -0.42, 0.34)), c, 0.34, 30.0, (1.0, 0.84, 0.68), size_y=0.22)
    area_light('rim', c + Vector((0.42, 0.40, 0.20)), c, 0.26, 38.0, (0.58, 0.72, 1.0), size_y=0.10)
    area_light('rim_l', c + Vector((-0.45, 0.35, 0.05)), c, 0.18, 14.0, (0.70, 0.80, 1.0), size_y=0.08)
    area_light('fill', c + Vector((0.28, -0.55, -0.22)), c, 0.55, 3.2, (0.95, 0.93, 0.92))
    area_light('top', c + Vector((0.02, 0.05, 0.55)), c, 0.40, 8.0, (1.0, 0.96, 0.90))
    # soft backdrop glow seen only by the camera (depth behind the subject)
    me = bpy.data.meshes.new('backdrop')
    r = 0.9
    n = 64
    verts = [(0, 0, 0)] + [(r * math.cos(2 * math.pi * k / n), 0, r * math.sin(2 * math.pi * k / n)) for k in range(n)]
    faces = [(0, 1 + k, 1 + (k + 1) % n) for k in range(n)]
    me.from_pydata(verts, [], faces)
    ob = bpy.data.objects.new('backdrop', me)
    link(ob)
    ob.location = (0.05, 0.75, 0.06)
    ob.visible_diffuse = False
    ob.visible_glossy = False
    ob.visible_transmission = False
    ob.visible_volume_scatter = False
    ob.visible_shadow = False
    m, nb = new_mat('backdrop')
    out = nb.n('ShaderNodeOutputMaterial', (600, 0))
    tc = nb.n('ShaderNodeTexCoord', (-600, 0))
    grad = nb.n('ShaderNodeTexGradient', (-400, 0), _gradient_type='SPHERICAL')
    mp = nb.n('ShaderNodeMapping', (-500, 0))
    mp.inputs['Scale'].default_value = (1 / r, 1 / r, 1 / r)
    nb.l(tc.outputs['Object'], mp.inputs['Vector'])
    nb.l(mp.outputs['Vector'], grad.inputs['Vector'])
    ramp = nb.n('ShaderNodeValToRGB', (-150, 0))
    ramp.color_ramp.elements[0].color = (0, 0, 0, 1)
    ramp.color_ramp.elements[1].color = (0.020, 0.030, 0.055, 1)
    ramp.color_ramp.elements[1].position = 0.9
    nb.l(grad.outputs['Fac'], ramp.inputs['Fac'])
    em = nb.n('ShaderNodeEmission', (300, 0))
    em.inputs['Strength'].default_value = 1.0
    nb.l(ramp.outputs['Color'], em.inputs['Color'])
    nb.l(em.outputs['Emission'], out.inputs['Surface'])
    me.materials.append(m)


def make_camera():
    sc = bpy.context.scene
    cd = bpy.data.cameras.new('cam')
    cd.sensor_fit = 'VERTICAL'
    cd.sensor_height = MO.SENSOR_H
    cd.sensor_width = MO.SENSOR_H * 9 / 16
    cd.lens = MO.FOCAL
    cd.clip_start = 0.005
    cd.clip_end = 5.0
    cd.dof.use_dof = True
    cd.dof.aperture_blades = 7
    cd.dof.aperture_rotation = math.radians(10)
    cam = bpy.data.objects.new('cam', cd)
    link(cam)
    sc.camera = cam
    cam.rotation_mode = 'QUATERNION'
    return cam


def cam_pose(c):
    """c = (tx, ty, tz, az, el, frame_h) in mm/deg -> (location m, quaternion, distance m, fstop)."""
    tx, ty, tz, az, el, fh = c
    fov = 2 * math.atan(MO.SENSOR_H / 2 / MO.FOCAL)
    d = fh / (2 * math.tan(fov / 2))
    a, e = math.radians(az), math.radians(el)
    dirv = Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))
    tgt = LOCK_POS + Vector((tx, ty, tz)) * MM
    loc = tgt + dirv * d * MM
    q = (tgt - loc).to_track_quat('-Z', 'Y')
    # depth of field: keep ~12-24 mm sharp depending on magnification
    m = MO.SENSOR_H / fh
    fstop = float(np.clip(9.0 + 26.0 * (m - 0.3) / 0.45, 9.0, 32.0))
    return loc, q, d * MM, fstop


# ------------------------------------------------------------------ posing
def set_slot(ob, i, mat):
    if ob.data.materials[i] is not mat:
        ob.data.materials[i] = mat


def apply_state(H, M, cam, s):
    root = H['root']
    sx, sz, srz = s['sway']
    root.location = LOCK_POS + Vector((sx * MM, 0, sz * MM))
    root.rotation_euler = (0, math.radians(srz * 0.3), math.radians(srz))
    H['plug'].rotation_euler = (0, 0, math.radians(s['plug_rot']))
    for i in range(5):
        H['key_pins'][i].location = (s['key_pin'][i] * MM, 0, G.PIN_Z[i] * MM)
        H['drivers'][i].location = (s['driver'][i] * MM, 0, G.PIN_Z[i] * MM)
        sp = H['springs'][i]
        w = (s['spring'][i] - sp['lmin']) / (sp['lmax'] - sp['lmin'])
        sp.data.shape_keys.key_blocks['len'].value = float(np.clip(w, 0, 1))
    off = s['bolt_nose'] - G.BOLT_NOSE_LOCKED
    H['bolt'].location = (off * MM, 0, 0)
    ls = H['latch_spring']
    L = (G.TAB_RIGHT_REST - 1.2 + off) - (-8.0)
    ls.data.shape_keys.key_blocks['len'].value = float(np.clip((L - ls['lmin']) / (ls['lmax'] - ls['lmin']), 0, 1))
    yaw = math.radians(s.get('shackle_yaw', 0.0))
    px = -G.LEG_X * MM
    H['shackle'].rotation_euler = (0, 0, yaw)
    H['shackle'].location = (px - px * math.cos(yaw), -px * math.sin(yaw), s['shackle'] * MM)
    hs = H['heel_spring']
    L = G.HEEL_BOTTOM_LOCKED + s['shackle'] - 6.5
    hs.data.shape_keys.key_blocks['len'].value = float(np.clip((L - hs['lmin']) / (hs['lmax'] - hs['lmin']), 0, 1))
    ex = s['explode']
    H['cover_front'].location = (0, -ex * MM, 0)
    H['cover_back'].location = (0, ex * MM, 0)
    for k, tipk in (('key_red', 'red_tip'), ('key_brass', 'brass_tip')):
        ob = H[k]
        tip = s[tipk]
        ob.location = (0, 0, (tip - G.TIP_S) * MM)
        ob.rotation_euler = (0, 0, math.radians(s['plug_rot'] + (s.get('key_wiggle', 0.0) if k == 'key_red' else 0.0))
                             if tip > -1.0 else 0.0)
        hide = tip < -58.0
        ob.hide_render = hide
        for ch in ob.children:
            ch.hide_render = hide
    rv = s['reveal']
    mode = 'solid' if rv <= 1e-4 else ('ghost' if rv >= 1 - 1e-4 else 'sweep')
    sfx = '' if mode == 'sweep' else '_' + mode
    for k in ('house', 'plug', 'house_in', 'plug_in'):
        for v in ('', '_solid', '_ghost'):
            M[k + v].node_tree.nodes['reveal'].outputs[0].default_value = rv
    for k in ('housing', 'cover_front', 'cover_back'):
        set_slot(H[k], 0, M['house' + sfx])
        set_slot(H[k], 1, M['house_in' + sfx])
    set_slot(H['plug'], 0, M['plug' + sfx])
    set_slot(H['plug'], 1, M['plug_in' + sfx])
    M['driver_block'].node_tree.nodes['glow'].outputs[0].default_value = 2.2 * s['block_glow']
    ghost = s['reveal'] > 0.02
    for k in ('housing', 'cover_front', 'cover_back', 'plug'):
        H[k].visible_shadow = not ghost
    loc, q, dist, fstop = cam_pose(s['cam'])
    cam.location = loc
    cam.rotation_quaternion = q
    cam.data.dof.focus_distance = dist
    cam.data.dof.aperture_fstop = fstop


def render_settings(res=(1080, 1920), spp=64):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    cy = sc.cycles
    cy.device = 'CPU'
    cy.samples = spp
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.05
    cy.adaptive_min_samples = max(8, spp // 4)
    cy.use_denoising = True
    cy.denoiser = 'OPENIMAGEDENOISE'
    cy.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
    cy.denoising_prefilter = 'FAST'
    cy.max_bounces = 8
    cy.diffuse_bounces = 2
    cy.glossy_bounces = 2
    cy.transmission_bounces = 4
    cy.transparent_max_bounces = 16
    cy.use_light_tree = False
    cy.volume_bounces = 0
    cy.blur_glossy = 0.6
    cy.sample_clamp_indirect = 8.0
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.seed = 7
    cy.use_animated_seed = False
    sc.render.use_persistent_data = True
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.fps = MO.FPS
    sc.frame_start, sc.frame_end = 1, MO.FRAMES
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGB'
    sc.render.image_settings.color_depth = '8'
    sc.render.image_settings.compression = 15
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.look = 'AgX - Punchy'
    sc.view_settings.exposure = 0.0
    sc.render.film_transparent = False
    sc.render.use_motion_blur = False


def build_scene(with_hands=True):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = 'METRIC'
    H, M = BL.build_all(sc.collection)
    setup_world()
    setup_lights()
    cam = make_camera()
    if with_hands:
        import hands_final as HF
        HF.build(H, sc.collection)
    render_settings()
    return H, M, cam


def parse_opts(argv):
    res, spp = (540, 960), 32
    if '--res' in argv:
        w, h = argv[argv.index('--res') + 1].split('x')
        res = (int(w), int(h))
    if '--spp' in argv:
        spp = int(argv[argv.index('--spp') + 1])
    return res, spp


def stills(times, res, spp, tag='look', hands=True):
    H, M, cam = build_scene(with_hands=hands)
    render_settings(res, spp)
    sc = bpy.context.scene
    sc.render.use_motion_blur = False
    out = os.path.join(WORK, 'stills')
    os.makedirs(out, exist_ok=True)
    for t in times:
        s = MO.state(t)
        apply_state(H, M, cam, s)
        if hands:
            import build_hands as BH
            BH.apply_hands(H, s)
        bpy.context.view_layer.update()
        sc.render.filepath = os.path.join(out, f'{tag}_t{t:05.2f}.png')
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print(f'still t={t:5.2f} {time.time() - t0:.1f}s', flush=True)


if __name__ == '__main__':
    cmd = sys.argv[1]
    res, spp = parse_opts(sys.argv)
    if cmd == 'stills':
        ts = []
        for x in sys.argv[2:]:
            if x.startswith('--'):
                break
            ts.append(float(x))
        tag = sys.argv[sys.argv.index('--tag') + 1] if '--tag' in sys.argv else 'look'
        stills(ts, res, spp, tag, hands='--nohands' not in sys.argv)
