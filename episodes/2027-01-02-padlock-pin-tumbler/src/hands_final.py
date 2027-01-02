"""Final hands from WORK/hands.json (solved by handsolve.py): armature-posed CC0 hand baked per instance."""
import os
import json
import numpy as np
import bpy
from mathutils import Matrix

import hands2 as H2
import handpose as HP

WORK = os.environ.get('PADLOCK_WORK', '/projects/sandbox/.work/padlock')


def build(H, coll):
    sol = json.load(open(os.path.join(WORK, 'hands.json')))
    hand = H2.Hand('rig', coll)
    out = {}
    pr = bpy.data.objects.new('press_rig', None)
    coll.objects.link(pr)
    pr.parent = H['root']
    H['press_rig'] = pr
    for name, s in sol.items():
        pose = HP.pose_from(np.array(s['x']))
        hob, nob = hand.bake(pose, name, s['mirror'])
        M = H2.to_matrix(np.array(s['R']), np.array(s['t']))
        parent = {'root': H['root'], 'press': pr}.get(s['parent']) or H[s['parent']]
        for ob in (hob, nob):
            ob.parent = parent
            ob.matrix_parent_inverse = Matrix.Identity(4)
            ob.matrix_basis = M
        out[name] = (hob, nob)
    hand.hide_rig()
    H['hands'] = out
    return out
