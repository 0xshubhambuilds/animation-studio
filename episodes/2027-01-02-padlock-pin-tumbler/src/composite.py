"""Composite rendered frames: shear-line highlight, block / align accents, leader labels, vignette, grain.

usage: python composite.py A B [--out DIR]     (0-based inclusive) -> WORK/final/f%04d.png
Anchors (projected from 3D each frame) come from WORK/anchors_all.json.
"""
import os
import sys
import json
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import motion as MO  # noqa: E402
import lockgeo as G  # noqa: E402

WORK = os.environ.get('PADLOCK_WORK', '/projects/sandbox/.work/padlock')
W, H = 1080, 1920
SS = 2                                   # supersampling for overlay lines
FONT = '/usr/share/fonts/google-noto-vf/NotoSans[wght].ttf'
CYAN = (92, 232, 255)
RED = (255, 72, 52)
WHITE = (244, 246, 248)

# label placement: offset of the text block from its anchor (px), and text alignment
PLACE = {
    'KEY': dict(off=(150, -40), align='left'),
    'PLUG': dict(off=(150, 20), align='left'),
    'KEY PIN': dict(off=(120, 95), align='left'),
    'DRIVER PIN': dict(off=(90, 95), align='left'),
    'SPRING': dict(off=(40, 95), align='left'),
    'SHEAR LINE': dict(off=(120, -70), align='left'),
    'SHACKLE': dict(off=(-10, -70), align='right'),
}


def font(px, weight=620):
    f = ImageFont.truetype(FONT, px)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


F_LABEL = font(42, 640)


def smooth(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def label_alpha(t, t_in, t_out):
    return smooth((t - t_in) / 0.28) * (1 - smooth((t - (t_out - 0.28)) / 0.28))


def spaced_text(draw, xy, text, fnt, fill, spacing=3.5, anchor_right=False):
    widths = [draw.textlength(c, font=fnt) for c in text]
    total = sum(widths) + spacing * (len(text) - 1)
    x, y = xy
    if anchor_right:
        x -= total
    for c, w in zip(text, widths):
        draw.text((x, y), c, font=fnt, fill=fill)
        x += w + spacing
    return total


def draw_labels(base, t, A):
    """Leader labels on a supersampled RGBA overlay."""
    ov = Image.new('RGBA', (W * SS, H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    shadow = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    ds = ImageDraw.Draw(shadow)
    txt = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    dt = ImageDraw.Draw(txt)
    any_label = False
    for name, t_in, t_out in MO.LABELS:
        a = label_alpha(t, t_in, t_out)
        if a <= 0.002:
            continue
        any_label = True
        ax, ay = A[name] if name != 'KEY PIN' else A['KEY PIN']
        p = PLACE[name]
        slide = (1 - smooth((t - t_in) / 0.35)) * 14
        tx, ty = ax + p['off'][0], ay + p['off'][1] + slide
        col = CYAN if name == 'SHEAR LINE' else WHITE
        al = int(255 * a)
        # leader: anchor dot -> elbow -> under the text
        tw = dt.textlength(name, font=F_LABEL) + 3.5 * (len(name) - 1)
        right = p['align'] == 'right'
        ex = tx + (tw if right else 0)
        pts = [(ax, ay), (ex, ty + 50)]
        under = [(ex, ty + 50), (ex - tw if right else ex + tw, ty + 50)]
        for seg in (pts, under):
            d.line([(x * SS, y * SS) for x, y in seg], fill=col + (int(al * 0.85),), width=int(2.2 * SS))
        r = 6.0 * SS
        d.ellipse([ax * SS - r, ay * SS - r, ax * SS + r, ay * SS + r], fill=col + (al,),
                  outline=(10, 14, 22, int(al * 0.8)), width=int(1.5 * SS))
        # text with a soft shadow
        spaced_text(ds, (tx + (tw if right else 0), ty), name, F_LABEL, (0, 0, 0, int(al * 0.75)), anchor_right=right)
        spaced_text(dt, (tx + (tw if right else 0), ty), name, F_LABEL, col + (al,), anchor_right=right)
    if not any_label:
        return base
    ov = ov.resize((W, H), Image.LANCZOS)
    shadow = shadow.filter(ImageFilter.GaussianBlur(5))
    out = Image.alpha_composite(base.convert('RGBA'), shadow)
    out = Image.alpha_composite(out, ov)
    out = Image.alpha_composite(out, txt)
    return out


def draw_shear(base, t, A):
    sa = float(MO.shear_line_alpha(t))
    bg = float(MO.block_glow(t))
    ag = float(MO.align_glow(t))
    if sa <= 0.002 and bg <= 0.002 and ag <= 0.002:
        return base
    (x0, y0), (x1, y1) = A['shear_a'], A['shear_b']
    glow = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    dg = ImageDraw.Draw(glow)
    core = Image.new('RGBA', (W * SS, H * SS), (0, 0, 0, 0))
    dc = ImageDraw.Draw(core)
    k = 1.0 + 0.9 * ag
    if sa > 0.002:
        dg.line([(x0, y0), (x1, y1)], fill=CYAN + (int(150 * sa * k),), width=int(10 * k))
        # dashed core so it reads as a reference line
        n = 26
        for i in range(n):
            if i % 2:
                continue
            u0, u1 = i / n, (i + 1) / n
            p0 = (x0 + (x1 - x0) * u0, y0 + (y1 - y0) * u0)
            p1 = (x0 + (x1 - x0) * u1, y0 + (y1 - y0) * u1)
            dc.line([(p0[0] * SS, p0[1] * SS), (p1[0] * SS, p1[1] * SS)], fill=CYAN + (int(235 * sa),),
                    width=int(3.0 * SS))
    if bg > 0.002 and sa > 0.002:
        bx, by = A['block']
        half = abs(y1 - y0) / (25.6 - 2.2) * 2.2
        dg.line([(bx, by - half), (bx, by + half)], fill=RED + (int(200 * min(1, bg)),), width=18)
        dc.line([(bx * SS, (by - half) * SS), (bx * SS, (by + half) * SS)], fill=RED + (int(255 * min(1, bg)),),
                width=int(4 * SS))
    if ag > 0.002:
        for sx, sy in A['splits']:
            r = (5 + 7 * ag) * SS
            dc.ellipse([sx * SS - r, sy * SS - r, sx * SS + r, sy * SS + r], outline=WHITE + (int(255 * ag),),
                       width=int(2.5 * SS))
    glow = glow.filter(ImageFilter.GaussianBlur(9))
    core = core.resize((W, H), Image.LANCZOS)
    out = Image.alpha_composite(base.convert('RGBA'), glow)
    return Image.alpha_composite(out, core)


_VIG = None


def vignette():
    global _VIG
    if _VIG is None:
        y, x = np.mgrid[0:H, 0:W]
        nx, ny = (x - W / 2) / (W / 2), (y - H / 2) / (H / 2)
        r = np.sqrt(nx ** 2 * 0.8 + ny ** 2 * 0.55)
        _VIG = (1 - 0.22 * np.clip(r - 0.45, 0, 1) ** 1.6)[..., None]
    return _VIG


def grade(img, f):
    a = np.asarray(img.convert('RGB')).astype(np.float32)
    a *= vignette()
    rng = np.random.default_rng(1000 + f)
    g = rng.standard_normal((H // 2, W // 2)).astype(np.float32)
    g = np.asarray(Image.fromarray(g).resize((W, H), Image.BILINEAR))
    lum = a.mean(axis=2, keepdims=True) / 255.0
    a += (g[..., None] * 2.2) * (0.6 + 0.4 * (1 - lum))
    return Image.fromarray(np.clip(a + 0.5, 0, 255).astype(np.uint8))


def main():
    a, b = int(sys.argv[1]), int(sys.argv[2])
    out = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else os.path.join(WORK, 'final')
    src = sys.argv[sys.argv.index('--src') + 1] if '--src' in sys.argv else os.path.join(WORK, 'frames')
    os.makedirs(out, exist_ok=True)
    AN = json.load(open(os.path.join(WORK, 'anchors_all.json')))
    done = 0
    for f in range(a, b + 1):
        p = os.path.join(src, f'f{f:04d}.png')
        q = os.path.join(out, f'f{f:04d}.png')
        if not os.path.exists(p) or (os.path.exists(q) and '--force' not in sys.argv):
            continue
        t = f / MO.FPS
        img = Image.open(p).convert('RGB')
        if img.size != (W, H):
            img = img.resize((W, H), Image.LANCZOS)
        A = AN[str(f)]
        img = draw_shear(img, t, A)
        img = draw_labels(img, t, A)
        img = grade(img, f)
        img.save(q, compress_level=3)
        done += 1
    print('composited', done)


if __name__ == '__main__':
    main()
