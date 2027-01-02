"""Armature-rigged hand: bone-heat weights, dual-quaternion skinning, nails parented to distal bones.

Rest frame (mm, asset space): right hand, fingers along -Z, palm faces +Y (dorsal -Y), thumb toward +X.
Pose: {bone: (flex_deg, spread_deg)}; flexion curls toward the palm.
"""
import math
import bpy
import numpy as np
from mathutils import Vector, Matrix

from b3d import MM, mesh_from
import build_hands as BH
from handrig import FINGERS

PALM_N = Vector((0.0, 1.0, 0.0))


def _v(p):
    return Vector((float(p[0]), float(p[1]), float(p[2]))) * MM


def build_rig(name, coll):
    R = BH.rig()
    V, F = BH.base_mesh()
    me_ob = mesh_from(name + '_mesh', V * MM, F, smooth=True, coll=coll)
    arm_d = bpy.data.armatures.new(name + '_arm')
    arm = bpy.data.objects.new(name + '_arm', arm_d)
    coll.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    with bpy.context.temp_override(active_object=arm, object=arm, selected_objects=[arm],
                                   selected_editable_objects=[arm]):
        bpy.ops.object.mode_set(mode='EDIT')
    eb = arm_d.edit_bones
    fore = eb.new('forearm')
    fore.head = _v((2, -4, 78))
    fore.tail = _v((8, 0, 0))
    palm = eb.new('palm')
    palm.head = fore.tail
    palm.tail = _v(R.chains['middle'][0])
    palm.parent = fore
    palm.use_connect = True
    dors = Vector((0, -1, 0))
    for f in FINGERS:
        J = R.chains[f]
        base = Vector(((J[0][0] * 0.55 + 8 * 0.45), 0.0, -30.0)) * MM
        meta = eb.new(f + '0')
        meta.head = base
        meta.tail = _v(J[0])
        meta.parent = palm
        prev = meta
        for k in range(3):
            b = eb.new(f + str(k + 1))
            b.head = _v(J[k])
            b.tail = _v(J[k + 1])
            b.parent = prev
            b.use_connect = True
            b.align_roll(dors)
            prev = b
        meta.align_roll(dors)
    T = R.chains['thumb']
    prev = palm
    for k in range(3):
        b = eb.new('thumb' + str(k))
        b.head = _v(T[k])
        b.tail = _v(T[k + 1])
        b.parent = prev
        b.use_connect = k > 0
        # thumb nail faces roughly -Y/+X in rest; flexion axis ~ perpendicular to the thumb and palm normal
        b.align_roll(Vector((0.35, -1.0, 0.0)))
        prev = b
    with bpy.context.temp_override(active_object=arm, object=arm, selected_objects=[arm],
                                   selected_editable_objects=[arm]):
        bpy.ops.object.mode_set(mode='OBJECT')
    fore_b = arm_d.bones['forearm']
    # bone heat weights
    for ob in bpy.context.view_layer.objects:
        ob.select_set(False)
    me_ob.select_set(True)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    with bpy.context.temp_override(active_object=arm, object=arm, selected_objects=[me_ob, arm],
                                   selected_editable_objects=[me_ob, arm]):
        bpy.ops.object.parent_set(type='ARMATURE_AUTO')
    mod = me_ob.modifiers[-1]
    mod.use_deform_preserve_volume = True
    # nails: built in rest frame, parented to distal bones
    Mid = BH.rig().bone_mats({})
    nails = []
    for f in FINGERS + ['thumb']:
        pv, pf = BH.nail_mesh(R, Mid, f, False)
        nob = mesh_from(f'{name}_nail_{f}', pv * MM, pf, smooth=True, coll=coll)
        bone = 'thumb2' if f == 'thumb' else f + '3'
        mw = nob.matrix_world.copy()
        nob.parent = arm
        nob.parent_type = 'BONE'
        nob.parent_bone = bone
        bpy.context.view_layer.update()
        nob.matrix_world = mw
        nails.append(nob)
    return arm, me_ob, nails


def set_pose(arm, pose):
    """pose: {bone: (flex, spread[, twist])} degrees."""
    for pb in arm.pose.bones:
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler = (0, 0, 0)
    for bname, val in pose.items():
        if bname not in arm.pose.bones:
            continue
        pb = arm.pose.bones[bname]
        flex = val[0] if len(val) > 0 else 0
        spread = val[1] if len(val) > 1 else 0
        twist = val[2] if len(val) > 2 else 0
        pb.rotation_euler = (math.radians(flex), math.radians(twist), math.radians(spread))
    bpy.context.view_layer.update()


def bake(arm, me_ob, nails, name, coll, mirror=False):
    """Freeze the posed hand into static meshes (mm->m already). Returns (hand_ob, nails_ob)."""
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(me_ob.evaluated_get(dg))
    me.transform(me_ob.matrix_world)
    hob = bpy.data.objects.new(name, me)
    coll.objects.link(hob)
    nv, nf = [], []
    off = 0
    for n in nails:
        m2 = bpy.data.meshes.new_from_object(n.evaluated_get(dg))
        m2.transform(n.matrix_world)
        v = np.array([x.co[:] for x in m2.vertices])
        nv.append(v)
        nf += [tuple(i + off for i in p.vertices) for p in m2.polygons]
        off += len(v)
        bpy.data.meshes.remove(m2)
    nob = mesh_from(name + '_nails', np.vstack(nv), nf, smooth=True, coll=coll)
    if mirror:
        for ob in (hob, nob):
            ob.data.transform(Matrix.Scale(-1, 4, (1, 0, 0)))
            ob.data.flip_normals()
    for p in hob.data.polygons:
        p.use_smooth = True
    return hob, nob


def pad_world(hob, region_center_mm, toward):
    """Surface vertex of the baked hand near a point (mm) furthest along 'toward'."""
    V = np.array([v.co[:] for v in hob.data.vertices]) / MM
    d = np.linalg.norm(V - np.asarray(region_center_mm), axis=1)
    sel = np.where(d < 6.0)[0]
    if len(sel) == 0:
        sel = np.argsort(d)[:30]
    k = sel[np.argmax(V[sel] @ np.asarray(toward))]
    return V[k]
