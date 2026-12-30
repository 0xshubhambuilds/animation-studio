"""Place the cast in Sharma Home and give them their base poses (Meera standing, Kabir seated)."""
import math

import bpy
import numpy as np
from mathutils import Vector, Euler, Matrix, Quaternion

from . import sharma_home as SH


def place_cast(H):
    for kind in ('meera', 'kabir'):
        ch = H[kind]
        x, y = SH.POS[kind]
        arm = ch['arm']
        arm.location = (x, y, 0.0)
        arm.rotation_euler = (0, 0, math.radians(SH.FACING[kind]))
    bpy.context.view_layer.update()


def world_of(ch, local):
    return ch['arm'].matrix_world @ Vector(local)


def seat_kabir(ch, seat_z=0.47):
    """Lower the pelvis onto the chair and fold the legs; returns the drop used."""
    pb = ch['arm'].pose.bones
    J = ch['J']
    pel = J['pelvis'].z
    hip_h = 0.085 * ch['s']
    drop = pel - (seat_z + hip_h)
    pb['root'].location = (0, 0, -drop)          # root bone: local Z = world up
    for s in 'LR':
        pb[f'thigh.{s}'].rotation_euler = (math.radians(-84), 0, math.radians(4 if s == 'L' else -4))
        pb[f'shin.{s}'].rotation_euler = (math.radians(88), 0, 0)
        pb[f'foot.{s}'].rotation_euler = (math.radians(-8), 0, 0)
    pb['pelvis'].rotation_euler = (math.radians(-6), 0, 0)
    ch['base_rot'] = {'spine': (math.radians(4), 0, 0), 'chest': (math.radians(3), 0, 0)}
    ch['seated_drop'] = drop
    return drop


def stand_meera(ch):
    pb = ch['arm'].pose.bones
    ch['base_rot'] = {'spine': (math.radians(-3), 0, 0), 'chest': (math.radians(-1), 0, 0)}
    for s in 'LR':
        pb[f'thigh.{s}'].rotation_euler = (0, 0, 0)
