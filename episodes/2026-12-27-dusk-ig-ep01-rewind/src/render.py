"""Frame compositor and chunked renderer.

  python src/render.py stills T1 T2 ...        full-quality PNG stills at global times (s)
  python src/render.py contact                 one still per beat -> build/contact/contact-sheet-keyframes.jpg
  python src/render.py bench F0 F1 [samples]   time a frame range at full quality (no files kept)
  python src/render.py chunks K0 K1            render chunks K0..K1 (150 frames each) to lossless FFV1, verify each

Every frame: the shot (temporal samples averaged over a 180-degree shutter, never across a cut) -> rewind look ->
curtain -> proscenium -> practical lights -> captions -> end card -> grade (vignette, canvas, grain)."""
import hashlib
import json
import math
import os
import pathlib
import subprocess
import sys
import time
from multiprocessing import Pool

import cairocffi as cairo
import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import shots as SH  # noqa: E402
from core import (ARCH_APEX, ARCH_CX, ARCH_SPRING, ARCH_X0, ARCH_X1, BUILD, CAP_Y, FPS, H, PAL, SAFE, STAGE_LIP, W,  # noqa
                  arch_path, back_out, clamp, ease_in_out, ease_out, flicker, keys, lerp, lin_grad, load_png,
                  rad_grad, rgba, rnd, rrect, smooth, text_sprite, text_width, vnoise, ellipse)

FFMPEG = '/projects/sandbox/.bin/ffmpeg'
FFPROBE = '/projects/sandbox/.bin/ffprobe'
TL = SH.TL
NF = TL['frames']
CHUNK = 150
SAMPLES = int(os.environ.get('SAMPLES', '6'))         # temporal samples per frame (motion blur)
SHUTTER = 0.5                                          # fraction of a frame interval (180 degrees)
END = TL['end_card']
OUT = BUILD / 'chunks'


def render_version():
    """Hash of everything a frame depends on: the code, the timeline, the painted assets' index and sample count."""
    h = hashlib.sha256()
    src = pathlib.Path(__file__).parent
    for f in sorted(src.glob('*.py')):
        if f.name not in ('audio.py', 'bench.py', 'qa.py', 'deliver.py', 'tts.py', 'assemble.py'):
            h.update(f.read_bytes())
    h.update((BUILD / 'timeline.json').read_bytes())
    h.update((SH.ASSETS / 'index.json').read_bytes())
    h.update(str(SAMPLES).encode())
    return h.hexdigest()[:16]


# ------------------------------------------------------------------------------------------------ numpy <-> cairo
def surf_rgb(surf):
    surf.flush()
    a = np.ndarray((H, surf.get_stride() // 4, 4), np.uint8, buffer=surf.get_data())[:, :W]
    return a[..., [2, 1, 0]].astype(np.float32)


def rgb_surf(rgb):
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    buf = np.ndarray((H, s.get_stride() // 4, 4), np.uint8, buffer=s.get_data())
    q = np.clip(rgb + 0.5, 0, 255).astype(np.uint8)
    buf[:, :W, 0] = q[..., 2]
    buf[:, :W, 1] = q[..., 1]
    buf[:, :W, 2] = q[..., 0]
    buf[:, :W, 3] = 255
    s.mark_dirty()
    return s


# ------------------------------------------------------------------------------------------------ static layers
_static = {}


def static():
    if _static:
        return _static
    rng = np.random.default_rng(1234)
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    # vignette centred on the opening
    d = np.sqrt(((x - 540) / 620) ** 2 + ((y - 900) / 1050) ** 2)
    _static['vig'] = (1 - 0.42 * np.clip(d - 0.55, 0, 1) ** 1.4)[..., None].astype(np.float32)
    # canvas weave (the painted cloth the whole show sits on), very faint
    import cv2
    per = 4.4
    jit = cv2.resize(rng.standard_normal((H // 40 + 2, W // 40 + 2)).astype(np.float32), (W, H)) * 0.8
    a = np.sin(2 * math.pi * (x + jit) / per)
    b = np.sin(2 * math.pi * (y - jit) / per)
    weave = 0.5 * (a * (b > 0) + b * (b <= 0)) + 0.3 * rng.standard_normal((H, W)).astype(np.float32)
    weave = cv2.GaussianBlur(weave, (0, 0), 0.6)
    _static['weave'] = (weave / weave.std()).astype(np.float32)[..., None]
    # grain bank
    bank = []
    for k in range(24):
        g = rng.standard_normal((H // 2, W // 2)).astype(np.float32)
        g = cv2.resize(g, (W, H), interpolation=cv2.INTER_LINEAR)
        bank.append((g / g.std()).astype(np.float32))
    _static['grain'] = bank
    _static['pros'] = load_png(SH.ASSETS / 'proscenium.png')
    _static['curtain'] = load_png(SH.ASSETS / 'curtain.png')
    return _static


# ------------------------------------------------------------------------------------------------ the stage
def draw_stage(T, shot):
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    c = cairo.Context(s)
    c.set_source_rgb(0.05, 0.015, 0.02)
    c.paint()
    shot['fn'](c, T - shot['t0'], T)
    return s


def rewind_amount(T):
    a = 0.0
    for (r0, r1) in SH.REWINDS:
        if r0 - 0.12 <= T <= r1 + 0.18:
            a = max(a, smooth(clamp((T - (r0 - 0.12)) / 0.12)) * (1 - smooth(clamp((T - r1) / 0.18))))
    return a


def rewind_window(T):
    for (r0, r1) in SH.REWINDS:
        if r0 - 0.12 <= T <= r1 + 0.18:
            return r0, r1
    return None


def stage_rgb(f, samples):
    T = f / FPS
    shot = SH.shot_at(T)
    rw = rewind_amount(T)
    shutter = SHUTTER * (1 + 3.0 * rw)                     # the rewind smears: echoes of the frames it undoes
    n = samples if rw < 0.01 else max(samples, 8)
    acc = None
    lo, hi = shot['t0'], shot['t1'] - 1e-4
    for i in range(n):
        Ti = T + ((i + 0.5) / n - 0.5) * shutter / FPS
        Ti = min(max(Ti, lo), hi)
        rgb = surf_rgb(draw_stage(Ti, shot))
        acc = rgb if acc is None else acc + rgb
    return acc / n, shot, rw


def rewind_look(rgb, T, rw):
    """Brass grade + a ghost dial turning backwards + a ripple from the centre."""
    if rw <= 0.0:
        return rgb
    lum = rgb[..., 0] * 0.3 + rgb[..., 1] * 0.59 + rgb[..., 2] * 0.11
    lo = np.array([40, 12, 14], np.float32)
    hi = np.array([255, 226, 160], np.float32)
    u = np.clip(lum / 255.0, 0, 1)[..., None] ** 0.9
    gold = lo + (hi - lo) * u
    rgb = rgb * (1 - 0.42 * rw) + gold * 0.42 * rw
    s = rgb_surf(rgb)
    c = cairo.Context(s)
    win = rewind_window(T)
    r0 = win[0] if win else T
    el = T - r0
    c.save()
    c.translate(SH.SC[0], SH.SC[1])
    c.rotate(-el * 5.5)
    c.set_operator(cairo.OPERATOR_ADD)
    for k in range(60):
        a = k / 60 * 2 * math.pi
        r_in = 400 if k % 5 else 376
        c.move_to(math.cos(a) * r_in, math.sin(a) * r_in)
        c.line_to(math.cos(a) * 420, math.sin(a) * 420)
    c.set_line_width(5)
    c.set_source_rgba(1.0, 0.8, 0.45, 0.33 * rw)
    c.stroke()
    c.set_line_width(3)
    c.arc(0, 0, 432, 0, 2 * math.pi)
    c.stroke()
    for k, nm in enumerate(SH.ROMAN):
        spr, tw, th, base, pad = _roman(nm)
        a = k / 12 * 2 * math.pi - math.pi / 2
        c.save()
        c.translate(math.cos(a) * 470, math.sin(a) * 470)
        c.rotate(a + math.pi / 2)
        c.set_source_surface(spr, -tw / 2, -th / 2)
        c.paint_with_alpha(0.42 * rw)
        c.restore()
    c.restore()
    # the ripple
    rr = 80 + el * 1500
    if rr < 1400:
        c.save()
        c.set_operator(cairo.OPERATOR_ADD)
        g = rad_grad(SH.SC[0], SH.SC[1], max(rr - 60, 0), rr + 60, [(0, (1, 0.8, 0.45, 0)), (0.5, (1, 0.85, 0.55, 0.28 * rw)),
                                                                     (1, (1, 0.8, 0.45, 0))])
        c.set_source(g)
        c.arc(SH.SC[0], SH.SC[1], rr + 60, 0, 2 * math.pi)
        c.fill()
        c.restore()
    return surf_rgb(s)


_rom = {}


def _roman(nm):
    if nm not in _rom:
        _rom[nm] = text_sprite(nm, 'caps', 64, 700, fill=(255, 214, 140))
    return _rom[nm]


# ------------------------------------------------------------------------------------------------ the curtain
def curtain_top(T):
    closed = STAGE_LIP - 1400 + 44
    up = closed - 1480
    if T < 0.35:
        return closed
    if T < 2.3:
        return lerp(closed, up, ease_in_out((T - 0.35) / 1.95))
    if 44.45 <= T < 45.62:
        u = clamp((T - 44.45) / 0.85)
        return lerp(up, closed, ease_out(u, 2) if u < 1 else 1)
    if 45.62 <= T < 46.9:
        return lerp(closed, up, ease_in_out((T - 45.62) / 1.28))
    if T >= END:
        u = clamp((T - END) / 0.95)
        return lerp(up, closed, back_out(u, 0.6))
    return up


def draw_curtain(c, T):
    y = curtain_top(T)
    if y <= -1400 + 140:
        return
    st = static()
    c.save()
    arch_path(c, 0)
    c.clip()
    sway = 4 * math.sin(T * 1.3)
    c.set_source_surface(st['curtain'], ARCH_X0 - 2 + sway * 0.3, y)
    c.paint()
    # a soft shadow at its hem onto the stage
    c.set_source(lin_grad(0, y + 1400, 0, y + 1480, [(0, (0, 0, 0, 0.45)), (1, (0, 0, 0, 0))]))
    c.rectangle(ARCH_X0, y + 1400, ARCH_X1 - ARCH_X0, 80)
    c.fill()
    # the title on the house curtain at the very start
    if T < 2.6:
        title_on_curtain(c, y, T)
    c.restore()


_title = {}


def title_on_curtain(c, y, T):
    if not _title:
        _title['ep'] = text_sprite('DUSK  ·  EPISODE 1', 'caps', 38, 700, fill=(232, 194, 106), tracking=6)
        _title['main'] = text_sprite('REWIND', 'caps', 132, 800, fill=(240, 205, 120), stroke=(60, 20, 10),
                                     stroke_w=3, shadow=6, tracking=8)
        _title['tag'] = text_sprite('You Can Rewind 10 Seconds.', 'serif_it', 50, 600, fill=(244, 234, 214),
                                    stroke=(28, 6, 10), stroke_w=2, shadow=3)
        _title['tag2'] = text_sprite('Every Use Ages You 1 Year.', 'serif_it', 50, 600, fill=(236, 196, 104),
                                     stroke=(28, 6, 10), stroke_w=2, shadow=3)
    off = y - (STAGE_LIP - 1400 + 44)
    for key, cy in (('ep', 620), ('main', 770), ('tag', 930), ('tag2', 1000)):
        spr, tw, th, base, pad = _title[key]
        c.set_source_surface(spr, 540 - tw / 2, cy + off - th / 2)
        c.paint()


# ------------------------------------------------------------------------------------------------ captions
_words = {}


def word_sprite(w, gold):
    key = (w, gold)
    if key not in _words:
        fill = (236, 196, 104) if gold else (244, 234, 214)
        _words[key] = text_sprite(w, 'serif', 70, 700, fill=fill, stroke=(28, 6, 10), stroke_w=5, shadow=5)
    return _words[key]


CAP_CX = 513                                        # a touch left of centre: clear of the like/comment column
SPACE = 20


def caption_layout(group):
    ws = [x['w'] for x in group['words']]
    widths = [text_width(w, 'serif', 70, 700) for w in ws]
    total = sum(widths) + SPACE * (len(ws) - 1)
    x = CAP_CX - total / 2
    xs = []
    for wd in widths:
        xs.append(x)
        x += wd + SPACE
    return xs, widths, total


def draw_captions(c, T, log=None):
    if T >= END - 0.05:
        return
    grp = None
    for g in TL['captions']:
        if g['s'] <= T < g['e']:
            grp = g
            break
    if grp is None:
        return
    xs, widths, total = caption_layout(grp)
    # a soft scrim under the line
    a_in = smooth(clamp((T - grp['s']) / 0.08)) * (1 - smooth(clamp((T - (grp['e'] - 0.08)) / 0.08)))
    c.save()
    c.set_source(rad_grad(CAP_CX, CAP_Y, 40, total * 0.62 + 80, [(0, (0.06, 0.01, 0.02, 0.5 * a_in)),
                                                                   (1, (0.06, 0.01, 0.02, 0))]))
    c.scale(1, 1)
    ellipse(c, CAP_CX, CAP_Y, total * 0.62 + 80, 90)
    c.fill()
    c.restore()
    for i, wd in enumerate(grp['words']):
        if T < wd['s'] - 0.04:
            continue                                  # word by word: nothing before it is spoken
        active = wd['s'] - 0.04 <= T < max(wd['e'], wd['s'] + 0.18) + 0.06
        spr, tw, th, base, pad = word_sprite(wd['w'], active)
        pop = 1.0 + 0.07 * (1 - smooth(clamp((T - wd['s'] + 0.04) / 0.14)))
        alpha = smooth(clamp((T - wd['s'] + 0.04) / 0.07)) * a_in
        x = xs[i] - pad
        y = CAP_Y - base
        c.save()
        cx, cy = xs[i] + widths[i] / 2, CAP_Y - 24
        c.translate(cx, cy)
        c.scale(pop, pop)
        c.translate(-cx, -cy)
        c.set_source_surface(spr, x, y)
        c.paint_with_alpha(alpha)
        c.restore()
        if log is not None:
            log.append((x + pad, y + pad, x + pad + widths[i], y + th - pad))


# ------------------------------------------------------------------------------------------------ end card
_card = {}


def card_sprites():
    if _card:
        return _card
    ivory, gold, ink = (244, 234, 214), (236, 196, 104), (28, 6, 10)
    _card['head'] = text_sprite('BEA, CHOOSE.', 'caps', 64, 800, fill=gold, stroke=ink, stroke_w=3, shadow=5, tracking=4)
    _card['ep'] = text_sprite('DUSK  ·  EPISODE 1  ·  REWIND', 'caps', 30, 700, fill=(214, 176, 100), tracking=5)
    _card['A'] = text_sprite('A', 'caps', 92, 800, fill=(40, 14, 12))
    _card['B'] = text_sprite('B', 'caps', 92, 800, fill=(40, 14, 12))
    _card['a1'] = text_sprite('— SAVE HER SISTER,', 'caps', 46, 800, fill=ivory, stroke=ink, stroke_w=3, shadow=4)
    _card['a2'] = text_sprite('WAKE AT 84.', 'caps', 46, 800, fill=ivory, stroke=ink, stroke_w=3, shadow=4)
    _card['b1'] = text_sprite('— BREAK THE WATCH.', 'caps', 46, 800, fill=ivory, stroke=ink, stroke_w=3, shadow=4)
    _card['q'] = text_sprite('What would you do?', 'serif_it', 58, 600, fill=ivory, stroke=ink, stroke_w=3, shadow=4)
    _card['c'] = text_sprite('Comment  A  or  B', 'serif', 60, 800, fill=gold, stroke=ink, stroke_w=4, shadow=5)
    return _card


def plaque(c, x, y, w, h, alpha):
    c.save()
    c.push_group()
    c.set_source(lin_grad(x, y, x, y + h, [(0, (0.16, 0.04, 0.06, 0.92)), (1, (0.09, 0.02, 0.03, 0.92))]))
    rrect(c, x, y, w, h, 26)
    c.fill()
    c.set_source(lin_grad(x, y, x + w, y + h, [(0, PAL['brass_hi']), (0.5, PAL['brass']), (1, PAL['brass_dk'])]))
    c.set_line_width(5)
    rrect(c, x + 6, y + 6, w - 12, h - 12, 22)
    c.stroke()
    c.pop_group_to_source()
    c.paint_with_alpha(alpha)
    c.restore()


def medallion(c, x, y, r, letter, alpha, pulse=0.0):
    c.save()
    c.push_group()
    c.set_source(rad_grad(x - r * 0.3, y - r * 0.3, r * 0.1, r * 1.05,
                          [(0, PAL['brass_glint']), (0.45, PAL['brass_hi']), (0.85, PAL['brass']), (1, PAL['brass_dk'])]))
    ellipse(c, x, y, r * (1 + pulse), r * (1 + pulse))
    c.fill()
    spr, tw, th, base, pad = card_sprites()[letter]
    c.set_source_surface(spr, x - tw / 2, y - th / 2 + 4)
    c.paint()
    c.pop_group_to_source()
    c.paint_with_alpha(alpha)
    c.restore()


def draw_end_card(c, T, log=None):
    if T < END + 0.5:
        return
    sp = card_sprites()
    t = T - END

    def a_at(t0):
        return smooth(clamp((t - t0) / 0.35))

    def blit(key, cx, cy, alpha, dy=0.0):
        spr, tw, th, base, pad = sp[key]
        c.set_source_surface(spr, cx - tw / 2, cy - th / 2 + dy)
        c.paint_with_alpha(alpha)
        if log is not None and alpha > 0.5:
            log.append((cx - tw / 2 + pad, cy - th / 2 + pad, cx + tw / 2 - pad, cy + th / 2 - pad))

    # the little watch, still ticking
    a0 = a_at(0.55)
    if a0 > 0:
        c.save()
        c.push_group()
        SH.watch(c, 513, 420, 0.16, SH.sec_ticking(T, 0), age=61, t=T)
        c.pop_group_to_source()
        c.paint_with_alpha(a0)
        c.restore()
    blit('ep', 513, 555, a_at(0.7))
    blit('head', 513, 640, a_at(0.8), 14 * (1 - a_at(0.8)))
    aA, aB = a_at(1.25), a_at(1.75)
    tick = 0.04 * max(0, math.sin((T % 1.0) * math.pi)) if t > 3 else 0
    plaque(c, 120, 735, 786, 210, aA)
    medallion(c, 212, 840, 64, 'A', aA, tick)
    blit('a1', 572, 800, aA)
    blit('a2', 470, 878, aA)
    plaque(c, 120, 985, 786, 170, aB)
    medallion(c, 212, 1070, 64, 'B', aB, tick)
    blit('b1', 572, 1072, aB)
    blit('q', 513, 1240, a_at(2.35))
    blit('c', 513, 1335, a_at(2.75), 10 * (1 - a_at(2.75)))


# ------------------------------------------------------------------------------------------------ the frame
def lights(c, T, rw):
    # sconces on the pilasters, footlights from below
    for x in (46, 1034):
        SH.add_glow(c, x, 886, 120 * flicker(T, int(x), 0.1), (1.0, 0.75, 0.42), 0.32)
    a = 0.15 * flicker(T, 3, 0.05)
    c.save()
    arch_path(c, 0)
    c.clip()
    c.set_operator(cairo.OPERATOR_ADD)
    c.set_source(lin_grad(0, STAGE_LIP, 0, STAGE_LIP - 380, [(0, (1.0, 0.7, 0.38, a)), (1, (1.0, 0.7, 0.38, 0))]))
    c.rectangle(ARCH_X0, STAGE_LIP - 380, ARCH_X1 - ARCH_X0, 380)
    c.fill()
    # dust in the footlight beams
    for i in range(34):
        ph = (T * (0.02 + 0.03 * rnd(5, i)) + rnd(6, i)) % 1
        x = ARCH_X0 + 40 + (ARCH_X1 - ARCH_X0 - 80) * rnd(7, i) + 30 * math.sin(T * 0.5 + i)
        y = STAGE_LIP - 40 - ph * 900
        aa = 0.35 * math.sin(math.pi * ph) * (0.4 + 0.6 * rnd(8, i))
        c.set_source_rgba(1.0, 0.85, 0.6, aa)
        ellipse(c, x, y, 2.2, 2.2)
        c.fill()
    c.restore()


def frame(f, samples=SAMPLES, log=None):
    T = f / FPS
    st = static()
    rgb, shot, rw = stage_rgb(f, samples)
    rgb = rewind_look(rgb, T, rw)
    s = rgb_surf(rgb)
    c = cairo.Context(s)
    draw_curtain(c, T)
    c.set_source_surface(st['pros'], 0, 0)
    c.paint()
    lights(c, T, rw)
    draw_captions(c, T, log)
    draw_end_card(c, T, log)
    out = surf_rgb(s)
    # grade: vignette, canvas, grain on twos
    out = out * st['vig']
    lum = out.mean(-1, keepdims=True) / 255.0
    out = out * (1 + 0.022 * st['weave'])
    g = st['grain'][(f // 2 * 7) % 24][..., None]
    out = out + g * (3.2 * (0.35 + 0.65 * np.sqrt(np.clip(lum, 0, 1))))
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


# ------------------------------------------------------------------------------------------------ CLI
def _frame_worker(f):
    log = []
    a = frame(f, SAMPLES, log)
    return f, a.tobytes(), hashlib.md5(a.tobytes()).hexdigest(), log


def cmd_stills(times, outdir=BUILD / 'stills'):
    import cv2
    outdir.mkdir(parents=True, exist_ok=True)
    fs = [int(round(float(x) * FPS)) for x in times]
    with Pool(min(8, len(fs))) as pool:
        for f, raw, md5, log in pool.imap(_frame_worker, fs):
            a = np.frombuffer(raw, np.uint8).reshape(H, W, 3)
            p = outdir / f'f{f:05d}.png'
            cv2.imwrite(str(p), a[..., ::-1])
            print(p)


def beat_frames():
    out = []
    for s in SH.SHOTS:
        # the beat's key moment: 60 % into the shot, or just after its main action
        t = s['t0'] + 0.6 * (s['t1'] - s['t0'])
        if s['id'] == 'S25':
            t = 88.0
        out.append((s['id'], s['label'], t))
    return out


def cmd_contact():
    import cv2
    from PIL import Image, ImageDraw, ImageFont
    beats = beat_frames()
    d = BUILD / 'contact'
    d.mkdir(parents=True, exist_ok=True)
    fs = [int(round(t * FPS)) for _, _, t in beats]
    frames = {}
    t0 = time.time()
    with Pool(8) as pool:
        for f, raw, md5, log in pool.imap(_frame_worker, fs):
            frames[f] = np.frombuffer(raw, np.uint8).reshape(H, W, 3)
            cv2.imwrite(str(d / f'f{f:05d}.png'), frames[f][..., ::-1])
    dt = time.time() - t0
    cols, tw, th = 6, 270, 480
    rows = math.ceil(len(beats) / cols)
    sheet = Image.new('RGB', (cols * tw, rows * (th + 46)), (18, 6, 9))
    dr = ImageDraw.Draw(sheet)
    fnt = ImageFont.truetype(str(pathlib.Path(__file__).parent.parent / 'fonts' / 'PlayfairDisplay[wght].ttf'), 17)
    for i, ((sid, label, t), f) in enumerate(zip(beats, fs)):
        im = Image.fromarray(frames[f]).resize((tw, th), Image.LANCZOS)
        x, y = (i % cols) * tw, (i // cols) * (th + 46)
        sheet.paste(im, (x, y))
        dr.text((x + 6, y + th + 3), f'{sid}  {t:5.2f}s  f{f}', fill=(236, 196, 104), font=fnt)
        dr.text((x + 6, y + th + 23), label[:34], fill=(230, 220, 200), font=fnt)
    sheet.save(d / 'contact-sheet-keyframes.jpg', quality=92)
    json.dump([{'id': s, 'label': l, 't': t, 'frame': f} for (s, l, t), f in zip(beats, fs)],
              open(d / 'keyframes.json', 'w'), indent=1)
    print(f'{len(fs)} key frames in {dt:.1f}s ({dt / len(fs) * 8:.2f} s/frame/worker)', d / 'contact-sheet-keyframes.jpg')


def cmd_bench(f0, f1, samples):
    global SAMPLES
    SAMPLES = samples
    os.environ['SAMPLES'] = str(samples)
    fs = list(range(f0, f1))
    t0 = time.time()
    with Pool(8, initializer=_set_samples, initargs=(samples,)) as pool:
        n = 0
        for f, raw, md5, log in pool.imap(_frame_worker, fs, chunksize=2):
            n += 1
    dt = time.time() - t0
    print(json.dumps({'frames': n, 'samples': samples, 'wall_s': round(dt, 2), 'fps': round(n / dt, 3),
                      'sec_per_frame_wall': round(dt / n, 3), 'sec_per_frame_cpu': round(dt / n * 8, 3)}))


def _set_samples(s):
    global SAMPLES
    SAMPLES = s


def verify_chunk(path, md5s):
    """Lossless check: decode the chunk and compare every frame's md5 with what was rendered."""
    p = subprocess.run([FFMPEG, '-v', 'error', '-i', str(path), '-f', 'framemd5', '-pix_fmt', 'rgb24', '-'],
                       capture_output=True, text=True)
    got = [ln.split(',')[-1].strip() for ln in p.stdout.splitlines() if ln and not ln.startswith('#')]
    ok = p.returncode == 0 and got == md5s
    return ok, len(got), p.stderr.strip()[:300]


def cmd_chunks(k0, k1):
    OUT.mkdir(parents=True, exist_ok=True)
    nchunks = math.ceil(NF / CHUNK)
    with Pool(8) as pool:
        for k in range(k0, min(k1, nchunks - 1) + 1):
            path = OUT / f'chunk_{k:03d}.mkv'
            man = OUT / f'chunk_{k:03d}.json'
            ver = render_version()
            if path.exists() and man.exists():
                m = json.load(open(man))
                if m.get('verified') and m.get('version') == ver:
                    print(f'chunk {k:03d}: already verified at version {ver}, skipped')
                    continue
            f0, f1 = k * CHUNK, min(NF, (k + 1) * CHUNK)
            t0 = time.time()
            tmp = OUT / f'chunk_{k:03d}.partial.mkv'
            enc = subprocess.Popen([FFMPEG, '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
                                    '-r', str(FPS), '-i', '-', '-c:v', 'ffv1', '-level', '3', '-slices', '16',
                                    '-g', '1', '-pix_fmt', 'bgr0', str(tmp)], stdin=subprocess.PIPE)
            md5s, logs = [], []
            for f, raw, md5, log in pool.imap(_frame_worker, range(f0, f1), chunksize=1):
                enc.stdin.write(raw)
                md5s.append(md5)
                logs.append(log)
            enc.stdin.close()
            enc.wait()
            dt = time.time() - t0
            ok, n, err = verify_chunk(tmp, md5s)
            if ok:
                tmp.rename(path)
            # caption/end-card boxes outside the safe area
            bad = [(f0 + i, b) for i, lg in enumerate(logs) for b in lg
                   if b[0] < SAFE['x0'] or b[2] > SAFE['x1'] or b[1] < SAFE['y0'] or b[3] > SAFE['y1']]
            json.dump({'chunk': k, 'version': ver, 'frames': [f0, f1], 'samples': SAMPLES, 'render_s': round(dt, 1),
                       'sec_per_frame': round(dt / (f1 - f0), 3), 'verified': ok, 'decoded_frames': n,
                       'md5': md5s, 'text_outside_safe': bad[:20], 'error': err}, open(man, 'w'))
            print(f'chunk {k:03d} frames {f0}-{f1 - 1}: {dt:.1f}s ({dt / (f1 - f0):.2f} s/frame wall), '
                  f'lossless verify {"OK" if ok else "FAILED"} ({n} frames), text outside safe: {len(bad)}', flush=True)
            if not ok:
                print('  ', err)


def cmd_revalidate(k0, k1, per=10):
    """After a code change outside a chunk's shots: re-render `per` frames of each verified chunk with the current code
    and accept the chunk at the new version only if every one is md5-identical to what was rendered and verified."""
    ver = render_version()
    with Pool(8) as pool:
        for k in range(k0, k1 + 1):
            man = OUT / f'chunk_{k:03d}.json'
            if not man.exists():
                print(f'chunk {k:03d}: no manifest'); continue
            m = json.load(open(man))
            if m.get('version') == ver:
                print(f'chunk {k:03d}: already at {ver}'); continue
            if not m.get('verified'):
                print(f'chunk {k:03d}: not verified, must render'); continue
            f0, f1 = m['frames']
            picks = sorted(set(int(round(x)) for x in np.linspace(f0, f1 - 1, per)))
            bad = []
            for f, raw, md5, log in pool.imap(_frame_worker, picks):
                if md5 != m['md5'][f - f0]:
                    bad.append(f)
            if bad:
                m['verified'] = False
                print(f'chunk {k:03d}: {len(bad)}/{len(picks)} frames differ -> marked for re-render')
            else:
                m.setdefault('revalidated', []).append({'from': m['version'], 'to': ver, 'frames_checked': picks})
                m['version'] = ver
                print(f'chunk {k:03d}: {len(picks)}/{len(picks)} frames md5-identical under {ver} -> kept')
            json.dump(m, open(man, 'w'))


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'stills':
        cmd_stills(sys.argv[2:])
    elif cmd == 'contact':
        cmd_contact()
    elif cmd == 'bench':
        cmd_bench(int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]) if len(sys.argv) > 4 else SAMPLES)
    elif cmd == 'chunks':
        cmd_chunks(int(sys.argv[2]), int(sys.argv[3]))
    elif cmd == 'revalidate':
        cmd_revalidate(int(sys.argv[2]), int(sys.argv[3]))
