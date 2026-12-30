"""Assemble the episode scene: Sharma Home + Meera + Kabir (dressed), IK arm controls, cameras."""
import json
import math
import os

import bpy
import numpy as np
from mathutils import Vector, Matrix, Quaternion

from . import common as K, characters as CH, wardrobe as WR, sharma_home as SH

FINGERS = ('thumb', 'index', 'middle', 'ring', 'pinky')


def add_ik(ch, coll):
    """IK on both arms (world-space hand targets that also drive the hand's rotation) + elbow poles."""
    arm = ch['arm']
    kind = ch['kind']
    ctl = {}
    bpy.context.view_layer.update()
    for s, sg in (('L', 1), ('R', -1)):
        tgt = bpy.data.objects.new(f'{kind}_hand.{s}', None)
        tgt.empty_display_size = 0.05
        coll.objects.link(tgt)
        pole = bpy.data.objects.new(f'{kind}_pole.{s}', None)
        coll.objects.link(pole)
        pb = arm.pose.bones
        hand_m = arm.matrix_world @ pb[f'hand.{s}'].matrix
        tgt.matrix_world = hand_m
        tgt.rotation_mode = 'QUATERNION'
        el = arm.matrix_world @ pb[f'forearm.{s}'].head
        pole.location = el + Vector((sg * 0.25, 0.35, -0.05))
        c = pb[f'forearm.{s}'].constraints.new('IK')
        c.target = tgt
        c.pole_target = pole
        c.pole_angle = math.radians(-90)
        c.chain_count = 2
        c.use_tail = True
        c.use_stretch = False
        cr = pb[f'hand.{s}'].constraints.new('COPY_ROTATION')
        cr.target = tgt
        cr.target_space = 'WORLD'
        cr.owner_space = 'WORLD'
        ctl[f'hand.{s}'] = tgt
        ctl[f'pole.{s}'] = pole
    for b in arm.pose.bones:
        b.rotation_mode = 'XYZ'
    ch['ctl'] = ctl
    return ctl


def hand_frame(finger_dir, dorsal_dir, side):
    """World rotation (quaternion) for a hand bone: Y = finger direction, Z = back of the hand."""
    y = Vector(finger_dir).normalized()
    z = Vector(dorsal_dir)
    z = (z - y * z.dot(y)).normalized()
    x = y.cross(z)
    m = Matrix((x, y, z)).transposed()
    return m.to_quaternion()


def build_all(tex, with_set=True, with_cast=True):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    H = {}
    if with_set:
        set_coll = K.collection('sharma_home')
        H['set'] = SH.build(set_coll, tex)
    if with_cast:
        cast = K.collection('cast')
        for kind in ('meera', 'kabir'):
            ch = CH.build(kind, cast)
            ch['wardrobe'] = WR.dress(ch, cast)
            add_ik(ch, cast)
            H[kind] = ch
    return H
