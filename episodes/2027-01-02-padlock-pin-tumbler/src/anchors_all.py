import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import bpy
import motion as MO, scene as S, build_hands as BH
from render import anchors
H, M, cam = S.build_scene(with_hands=True)
S.render_settings((1080, 1920), 12)
out = {}
for f in range(MO.FRAMES):
    s = MO.state(f / MO.FPS)
    S.apply_state(H, M, cam, s)
    BH.apply_hands(H, s)
    bpy.context.view_layer.update()
    out[f] = anchors(H, cam, s)
json.dump(out, open(os.path.join(S.WORK, 'anchors_all.json'), 'w'))
print('anchors for', len(out), 'frames')
