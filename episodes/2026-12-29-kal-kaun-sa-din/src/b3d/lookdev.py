"""Look-development renders of the cast: portraits + face tests (blink, jaw, smile, brow) under warm key light.

usage: python -m b3d.lookdev OUT_DIR [meera|kabir|both] [--quick]
"""
import math
import os
import sys
import time

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from b3d import common as K, characters as CH, wardrobe as WR  # noqa: E402


def setup_scene(samples=24):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    sc.cycles.samples = samples
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.03
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    sc.cycles.max_bounces = 6
    sc.cycles.diffuse_bounces = 2
    sc.cycles.glossy_bounces = 2
    sc.cycles.transmission_bounces = 4
    sc.cycles.transparent_max_bounces = 8
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.look = 'AgX - Medium High Contrast'
    sc.cycles_curves.shape = 'RIBBONS'
    w = bpy.data.worlds.new('w')
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.36, 0.30, 0.25, 1)
    w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.35
    key = bpy.data.objects.new('key', bpy.data.lights.new('key', 'AREA'))
    key.data.energy = 260
    key.data.size = 0.9
    key.data.color = (1.0, 0.80, 0.58)
    sc.collection.objects.link(key)
    key.location = (-1.6, -1.3, 2.1)
    key.rotation_euler = (Vector((0.2, 0, 1.45)) - key.location).to_track_quat('-Z', 'Y').to_euler()
    fill = bpy.data.objects.new('fill', bpy.data.lights.new('fill', 'AREA'))
    fill.data.energy = 60
    fill.data.size = 1.5
    fill.data.color = (0.75, 0.85, 1.0)
    sc.collection.objects.link(fill)
    fill.location = (1.8, -1.2, 1.5)
    fill.rotation_euler = (Vector((0, 0, 1.4)) - fill.location).to_track_quat('-Z', 'Y').to_euler()
    rim = bpy.data.objects.new('rim', bpy.data.lights.new('rim', 'AREA'))
    rim.data.energy = 120
    rim.data.size = 0.6
    rim.data.color = (1.0, 0.85, 0.65)
    sc.collection.objects.link(rim)
    rim.location = (0.6, 1.4, 2.0)
    rim.rotation_euler = (Vector((0, 0, 1.45)) - rim.location).to_track_quat('-Z', 'Y').to_euler()
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    sc.collection.objects.link(cam)
    sc.camera = cam
    return sc, cam


def shoot(sc, cam, path, loc, target, lens, w=720, h=960, fstop=None, focus=None):
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = lens
    cam.data.dof.use_dof = fstop is not None
    if fstop:
        cam.data.dof.aperture_fstop = fstop
        cam.data.dof.focus_distance = focus or (Vector(target) - Vector(loc)).length
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.filepath = path
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print(f'  {os.path.basename(path)} {time.time() - t:.1f}s')


from b3d.face import set_face  # noqa: E402


def main():
    out = sys.argv[1]
    which = sys.argv[2] if len(sys.argv) > 2 else 'both'
    quick = '--quick' in sys.argv
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc, cam = setup_scene(16 if quick else 32)
    coll = K.collection('cast')
    t = time.time()
    chars = {}
    for kind, x in (('meera', -0.45), ('kabir', 0.45)):
        if which in (kind, 'both'):
            ch = CH.build(kind, coll)
            WR.dress(ch, coll)
            ch['arm'].location.x = x
            chars[kind] = ch
            print(f'built {kind} in {time.time() - t:.1f}s')
    bpy.context.view_layer.update()
    for kind, ch in chars.items():
        e = (ch['eye_c']['L'] + ch['eye_c']['R']) / 2
        x = ch['arm'].location.x
        head = Vector((x + e[0], e[1], e[2] - 0.02))
        ch['gaze'].location = head + Vector((0, -1.2, 0.05))
        # pose arms down a bit from the A-pose
        pb = ch['arm'].pose.bones
        for s, sg in (('L', 1), ('R', -1)):
            pb[f'upper_arm.{s}'].rotation_mode = 'XYZ'
            pb[f'upper_arm.{s}'].rotation_euler = (0, 0, sg * math.radians(-22))
        set_face(ch)
        shoot(sc, cam, f'{out}/{kind}_portrait.png', head + Vector((0.10, -0.62, 0.02)), head, 85, 720, 900, 2.8)
        shoot(sc, cam, f'{out}/{kind}_body.png', Vector((x + 0.5, -3.0, 1.2)), Vector((x, 0, 0.9)), 50, 600, 900)
        if not quick:
            set_face(ch, blink=1.0)
            shoot(sc, cam, f'{out}/{kind}_blink.png', head + Vector((0.0, -0.55, 0.02)), head, 85, 600, 600)
            set_face(ch, jaw=0.7, smile=0.3)
            shoot(sc, cam, f'{out}/{kind}_talk.png', head + Vector((0.0, -0.55, 0.0)), head, 85, 600, 600)
            set_face(ch, smile=0.6, brow_l=1.0, dimple=1.0 if kind == 'kabir' else 0)
            shoot(sc, cam, f'{out}/{kind}_brow.png', head + Vector((-0.15, -0.52, 0.02)), head, 85, 600, 600)
            set_face(ch)
    print(f'total {time.time() - t:.1f}s')


if __name__ == '__main__':
    main()
