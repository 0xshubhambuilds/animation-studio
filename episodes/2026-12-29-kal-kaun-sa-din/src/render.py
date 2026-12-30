"""Build the episode scene once (Sharma Home + cast + baked animation) and render frames, resumably.

usage:
  python render.py build                      # build + bake -> WORK/scene.blend
  python render.py stills T1 T2 ... [--res 540x960 --spp 16]     # check stills at times (s) -> WORK/stills/
  python render.py frames A B [--res 1080x1920 --spp 16]          # frames A..B (1-based, inclusive) -> WORK/frames/
Frames already on disk are skipped, so a killed run resumes where it stopped.
"""
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402

import cues as CU  # noqa: E402
from b3d import scene as SC, staging as ST, shots as SH, sharma_home as HM  # noqa: E402

WORK = os.environ.get('KAL_WORK', '/projects/sandbox/.work/ep')
BLEND = os.path.join(WORK, 'scene.blend')


def render_settings(res=(1080, 1920), spp=16):
    sc = bpy.context.scene
    sc.render.engine = 'CYCLES'
    cy = sc.cycles
    cy.device = 'CPU'
    cy.samples = spp
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.05
    cy.adaptive_min_samples = max(4, spp // 2)
    cy.use_denoising = True
    cy.denoiser = 'OPENIMAGEDENOISE'
    cy.denoising_input_passes = 'RGB_ALBEDO_NORMAL'
    cy.denoising_prefilter = 'ACCURATE'
    cy.max_bounces = 4
    cy.diffuse_bounces = 2
    cy.glossy_bounces = 2
    cy.transmission_bounces = 3
    cy.transparent_max_bounces = 6
    cy.volume_bounces = 0
    cy.blur_glossy = 0.8
    cy.sample_clamp_indirect = 6.0
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.use_light_tree = False
    cy.seed = 11
    cy.use_animated_seed = True
    sc.cycles_curves.shape = 'RIBBONS'
    sc.render.use_persistent_data = True
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.fps = CU.FPS
    sc.frame_start, sc.frame_end = 1, CU.FRAMES
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGB'
    sc.render.image_settings.color_depth = '16'
    sc.render.image_settings.compression = 15
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.look = 'AgX - Medium High Contrast'
    sc.view_settings.exposure = 0.0
    sc.render.film_transparent = False
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = 0.5
    sc.render.motion_blur_position = 'START'   # shutter opens on the frame: no blur across cuts
    sc.render.threads_mode = 'AUTO'
    if os.environ.get('KAL_THREADS'):      # several render processes side by side (scene sync is partly serial)
        sc.render.threads_mode = 'FIXED'
        sc.render.threads = int(os.environ['KAL_THREADS'])


def build():
    tex = json.load(open(os.path.join(WORK, 'tex', 'textures.json')))
    t0 = time.time()
    H = SC.build_all(tex)
    ST.place_cast(H)
    ST.seat_kabir(H['kabir'])
    ST.stand_meera(H['meera'])
    sc = bpy.context.scene
    cam = bpy.data.objects.new('camera', bpy.data.cameras.new('camera'))
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam.data.sensor_fit = 'VERTICAL'
    cam.data.sensor_height = 36.0     # a full-frame body turned vertical (9:16 crop)
    cam.data.dof.use_dof = True
    cam.data.dof.aperture_blades = 7
    cam.data.dof.aperture_rotation = math.radians(12)
    cam.data.clip_start = 0.02
    cam.rotation_mode = 'QUATERNION'
    render_settings()
    print(f'scene built in {time.time() - t0:.1f}s')
    lips = SH.Lips(os.path.join(WORK, 'build', 'vo.wav'), os.path.join(WORK, 'build', 'words.json'))
    A = SH.Acting(H, lips)
    t1 = time.time()
    SH.bake(H, A)
    print(f'baked {CU.FRAMES} frames in {time.time() - t1:.1f}s')
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
    print('saved', BLEND)


def open_scene(res, spp):
    bpy.ops.wm.open_mainfile(filepath=BLEND)
    render_settings(res, spp)


def parse_opts(argv):
    res, spp = (1080, 1920), 16
    if '--res' in argv:
        w, h = argv[argv.index('--res') + 1].split('x')
        res = (int(w), int(h))
    if '--spp' in argv:
        spp = int(argv[argv.index('--spp') + 1])
    return res, spp


def stills(times, res, spp):
    open_scene(res, spp)
    sc = bpy.context.scene
    out = os.path.join(WORK, 'stills')
    os.makedirs(out, exist_ok=True)
    for t in times:
        f = int(round(t * CU.FPS)) + 1
        sc.frame_set(f)
        sc.render.filepath = os.path.join(out, f't{t:05.2f}_f{f:04d}.png')
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print(f'still t={t:5.2f} f={f:4d} {time.time() - t0:.1f}s')


def frames(a, b, res, spp, budget=None, outdir='frames', minsize=100000):
    open_scene(res, spp)
    sc = bpy.context.scene
    out = os.path.join(WORK, outdir)
    os.makedirs(out, exist_ok=True)
    t_start = time.time()
    done = 0
    for f in range(a, b + 1):
        path = os.path.join(out, f'f{f:04d}.png')
        if os.path.exists(path) and os.path.getsize(path) > minsize:
            continue
        if budget and time.time() - t_start > budget:
            print('budget reached; stopping before frame', f)
            break
        sc.frame_set(f)
        sc.render.filepath = path + '.tmp.png'
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        os.replace(path + '.tmp.png', path)
        done += 1
        print(f'frame {f:4d} shot {SH.shot_at((f - 1) / CU.FPS)} {time.time() - t0:5.1f}s', flush=True)
    print(f'rendered {done} frames in {time.time() - t_start:.0f}s')


if __name__ == '__main__':
    cmd = sys.argv[1]
    res, spp = parse_opts(sys.argv)
    if cmd == 'build':
        build()
    elif cmd == 'stills':
        ts = [float(x) for x in sys.argv[2:] if not x.startswith('--') and 'x' not in x and x.replace('.', '').isdigit()]
        stills(ts, res, spp)
    elif cmd == 'frames':
        a, b = int(sys.argv[2]), int(sys.argv[3])
        budget = float(sys.argv[sys.argv.index('--budget') + 1]) if '--budget' in sys.argv else None
        outdir = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else 'frames'
        if '--nomb' in sys.argv:
            _orig = render_settings

            def render_settings_nomb(res=(1080, 1920), spp=16):
                _orig(res, spp)
                bpy.context.scene.render.use_motion_blur = False
            globals()['render_settings'] = render_settings_nomb
        frames(a, b, res, spp, budget, outdir, minsize=1000 if outdir != 'frames' else 100000)
