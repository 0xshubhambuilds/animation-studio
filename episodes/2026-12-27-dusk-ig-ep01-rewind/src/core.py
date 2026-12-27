"""Shared constants and drawing helpers for DUSK IG Series A (hand-painted theatre look).

Frame 1080x1920 @ 30 fps. Every shot plays inside the proscenium arch; the frame itself is a painted overlay.
All drawing is cairo (vector) or numpy; text is Pillow (FreeType) from bundled OFL fonts."""
import math
import os
import pathlib

import cairocffi as cairo
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
ROOT = pathlib.Path(__file__).resolve().parent.parent
BUILD = ROOT / 'build'
ASSETS = BUILD / 'assets'
FONTS = ROOT / 'fonts'

# ------------------------------------------------------------------ the locked palette (brass and wine)
def hexc(h, a=1.0):
    h = h.lstrip('#')
    return (int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, a)


PAL = {
    'wine_black': hexc('1a070b'), 'wine_deep': hexc('3a0d17'), 'wine': hexc('6e1626'), 'wine_hi': hexc('9c2a3a'),
    'claret': hexc('51101d'), 'rose': hexc('c46a6a'),
    'brass_dk': hexc('5c3a12'), 'brass': hexc('b0802f'), 'brass_hi': hexc('e8c26a'), 'brass_glint': hexc('fff0c0'),
    'umber': hexc('2b170e'), 'umber_mid': hexc('4a2a18'), 'walnut': hexc('5a3420'),
    'ivory': hexc('f1e6cf'), 'cream': hexc('e2cfa7'), 'parch': hexc('c9b089'),
    'lamp': hexc('ffc46b'), 'lamp_hot': hexc('fff1cf'), 'ember': hexc('ff8a3d'),
    'night': hexc('141a33'), 'night_mid': hexc('27305a'), 'moon': hexc('f4ead2'), 'teal_shadow': hexc('1f3a3f'),
    'skin': hexc('e9b99a'), 'skin_sh': hexc('b97a61'), 'blush': hexc('d77b74'),
    'hair': hexc('5a2e1b'), 'hair_hi': hexc('8a4a2a'), 'hair_grey': hexc('b9b2aa'), 'hair_white': hexc('ece7df'),
}

# ------------------------------------------------------------------ the proscenium (fixed framing device)
ARCH_X0, ARCH_X1 = 92, 988          # inner opening, left/right
ARCH_SPRING = 600                    # where the straight jambs turn into the arch
ARCH_APEX = 236                      # top of the opening
STAGE_LIP = 1548                     # bottom of the opening (stage floor edge)
ARCH_CX = (ARCH_X0 + ARCH_X1) / 2
# IG Reels safe area for anything that must be read (top bar, right-hand buttons, bottom caption strip)
SAFE = dict(x0=96, x1=930, y0=250, y1=1500)
CAP_Y = 1392                         # caption baseline centre


def arch_path(ctx, inset=0.0):
    """The opening: straight jambs, elliptical head."""
    x0, x1 = ARCH_X0 + inset, ARCH_X1 - inset
    rx = (x1 - x0) / 2
    ry = ARCH_SPRING - (ARCH_APEX + inset)
    ctx.new_path()
    ctx.move_to(x0, STAGE_LIP - inset * 0)
    ctx.line_to(x0, ARCH_SPRING)
    ctx.save()
    ctx.translate(ARCH_CX, ARCH_SPRING)
    ctx.scale(rx, ry)
    ctx.arc(0, 0, 1, math.pi, 2 * math.pi)
    ctx.restore()
    ctx.line_to(x1, STAGE_LIP)
    ctx.close_path()


# ------------------------------------------------------------------ easing and keys
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def ease_in_out(x):
    x = clamp(x)
    return 0.5 - 0.5 * math.cos(math.pi * x)


def ease_out(x, p=3):
    x = clamp(x)
    return 1 - (1 - x) ** p


def ease_in(x, p=2):
    x = clamp(x)
    return x ** p


def back_out(x, s=1.7):
    x = clamp(x) - 1
    return 1 + x * x * ((s + 1) * x + s)


def lerp(a, b, t):
    return a + (b - a) * t


def ramp(t, t0, t1, f=smooth):
    if t1 <= t0:
        return 1.0 if t >= t1 else 0.0
    return f((t - t0) / (t1 - t0))


def keys(t, ks, f=ease_in_out):
    """ks: [(time, value), ...] sorted; values can be floats or tuples."""
    if t <= ks[0][0]:
        return ks[0][1]
    for (ta, va), (tb, vb) in zip(ks, ks[1:]):
        if t <= tb:
            u = f((t - ta) / (tb - ta)) if tb > ta else 1.0
            if isinstance(va, tuple):
                return tuple(lerp(a, b, u) for a, b in zip(va, vb))
            return lerp(va, vb, u)
    return ks[-1][1]


def rnd(seed, i=0):
    """Deterministic hash noise in [0, 1)."""
    x = math.sin(seed * 127.1 + i * 311.7) * 43758.5453
    return x - math.floor(x)


def vnoise(x, seed=0):
    """Smooth 1-D value noise in [-1, 1]."""
    i = math.floor(x)
    f = x - i
    a, b = rnd(seed, i) * 2 - 1, rnd(seed, i + 1) * 2 - 1
    return lerp(a, b, f * f * (3 - 2 * f))


def flicker(t, seed=0, amt=0.08):
    return 1 + amt * (0.6 * vnoise(t * 7.3, seed) + 0.4 * vnoise(t * 17.1, seed + 9))


# ------------------------------------------------------------------ cairo helpers
def surface(w=W, h=H):
    return cairo.ImageSurface(cairo.FORMAT_ARGB32, int(w), int(h))


def rgba(ctx, c, a=None):
    if a is None:
        ctx.set_source_rgba(*c)
    else:
        ctx.set_source_rgba(c[0], c[1], c[2], c[3] * a)


def mix(c1, c2, t):
    return tuple(lerp(a, b, t) for a, b in zip(c1, c2))


def shade(c, k):
    """k < 1 darkens, > 1 lightens toward white."""
    if k <= 1:
        return (c[0] * k, c[1] * k, c[2] * k, c[3])
    u = k - 1
    return (lerp(c[0], 1, u), lerp(c[1], 1, u), lerp(c[2], 1, u), c[3])


def lin_grad(x0, y0, x1, y1, stops):
    g = cairo.LinearGradient(x0, y0, x1, y1)
    for o, c in stops:
        g.add_color_stop_rgba(o, *c)
    return g


def rad_grad(cx, cy, r0, r1, stops, fx=None, fy=None):
    g = cairo.RadialGradient(cx if fx is None else fx, cy if fy is None else fy, r0, cx, cy, r1)
    for o, c in stops:
        g.add_color_stop_rgba(o, *c)
    return g


def glow(ctx, x, y, r, col, a=1.0, falloff=(0.0, 0.25, 1.0)):
    """Additive-looking light pool (use with OPERATOR_ADD or SCREEN for real add)."""
    c = col
    g = rad_grad(x, y, 0, r, [(falloff[0], (c[0], c[1], c[2], a)), (falloff[1], (c[0], c[1], c[2], a * 0.35)),
                              (falloff[2], (c[0], c[1], c[2], 0))])
    ctx.set_source(g)
    ctx.arc(x, y, r, 0, 2 * math.pi)
    ctx.fill()


def ellipse(ctx, cx, cy, rx, ry):
    ctx.save()
    ctx.translate(cx, cy)
    ctx.scale(max(rx, 1e-3), max(ry, 1e-3))
    ctx.arc(0, 0, 1, 0, 2 * math.pi)
    ctx.restore()


def rrect(ctx, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    ctx.close_path()


def blob(ctx, pts, closed=True, tension=0.5):
    """Smooth closed (or open) curve through points (Catmull-Rom -> Bezier)."""
    n = len(pts)
    if n < 2:
        return
    P = list(pts)
    ctx.move_to(*P[0])
    rng = range(n) if closed else range(n - 1)
    for i in rng:
        p0 = P[(i - 1) % n] if closed else P[max(i - 1, 0)]
        p1 = P[i]
        p2 = P[(i + 1) % n] if closed else P[i + 1]
        p3 = P[(i + 2) % n] if closed else P[min(i + 2, n - 1)]
        k = tension / 3 * 2
        c1 = (p1[0] + (p2[0] - p0[0]) * k / 2, p1[1] + (p2[1] - p0[1]) * k / 2)
        c2 = (p2[0] - (p3[0] - p1[0]) * k / 2, p2[1] - (p3[1] - p1[1]) * k / 2)
        ctx.curve_to(c1[0], c1[1], c2[0], c2[1], p2[0], p2[1])
    if closed:
        ctx.close_path()


def poly(ctx, pts, closed=True):
    ctx.move_to(*pts[0])
    for p in pts[1:]:
        ctx.line_to(*p)
    if closed:
        ctx.close_path()


def to_numpy(surf):
    """Premultiplied BGRA uint8 view -> float32 straight RGBA copy."""
    surf.flush()
    h, w = surf.get_height(), surf.get_width()
    a = np.ndarray((h, surf.get_stride() // 4, 4), np.uint8, buffer=surf.get_data())[:, :w].astype(np.float32) / 255
    al = a[..., 3:4]
    rgb = np.where(al > 1e-6, a[..., [2, 1, 0]] / np.maximum(al, 1e-6), 0)
    return np.concatenate([np.clip(rgb, 0, 1), al], -1)


def from_numpy(rgba_f):
    rgba_f = np.clip(rgba_f, 0, 1)
    h, w = rgba_f.shape[:2]
    if rgba_f.shape[2] == 3:
        rgba_f = np.concatenate([rgba_f, np.ones((h, w, 1), np.float32)], -1)
    a = rgba_f[..., 3:4]
    pm = rgba_f[..., :3] * a
    bgra = np.concatenate([pm[..., 2:3], pm[..., 1:2], pm[..., 0:1], a], -1)
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    buf = np.ndarray((h, s.get_stride() // 4, 4), np.uint8, buffer=s.get_data())
    buf[:, :w] = (bgra * 255 + 0.5).astype(np.uint8)
    s.mark_dirty()
    return s


def save_png(surf, path):
    pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
    surf.write_to_png(str(path))


_cache = {}


def load_png(path):
    p = str(path)
    if p not in _cache:
        _cache[p] = cairo.ImageSurface.create_from_png(p)
    return _cache[p]


def blit(ctx, surf, x, y, scale=1.0, rot=0.0, ax=0.0, ay=0.0, alpha=1.0, sx=None, sy=None, op=None, flip=False,
         filt=cairo.FILTER_GOOD):
    """Draw `surf` so its anchor (ax, ay) in surface pixels lands on (x, y), scaled and rotated about it."""
    ctx.save()
    ctx.translate(x, y)
    if rot:
        ctx.rotate(rot)
    kx = (sx if sx is not None else scale) * (-1 if flip else 1)
    ky = sy if sy is not None else scale
    ctx.scale(kx, ky)
    ctx.translate(-ax, -ay)
    ctx.set_source_surface(surf, 0, 0)
    ctx.get_source().set_filter(filt)
    if op is not None:
        ctx.set_operator(op)
    if alpha >= 0.999:
        ctx.paint()
    else:
        ctx.paint_with_alpha(alpha)
    ctx.restore()


# ------------------------------------------------------------------ text (Pillow + bundled OFL fonts)
FONT_FILES = {
    'serif': FONTS / 'PlayfairDisplay[wght].ttf',
    'serif_it': FONTS / 'PlayfairDisplay-Italic[wght].ttf',
    'caps': FONTS / 'Cinzel[wght].ttf',
}
_fonts = {}


def font(kind, size, wght=700):
    key = (kind, size, wght)
    if key not in _fonts:
        f = ImageFont.truetype(str(FONT_FILES[kind]), size)
        try:
            f.set_variation_by_axes([wght])
        except Exception:
            pass
        _fonts[key] = f
    return _fonts[key]


def text_sprite(txt, kind='serif', size=64, wght=700, fill=(241, 230, 207), stroke=(26, 7, 11), stroke_w=0,
                shadow=0, shadow_col=(10, 3, 5), shadow_off=(0, 4), tracking=0):
    """Render text to a cairo surface. Returns (surface, width, height, baseline_y, pad)."""
    f = font(kind, size, wght)
    pad = int(stroke_w + shadow * 2 + 8)
    if tracking:
        widths = [f.getlength(ch) for ch in txt]
        tw = int(sum(widths) + tracking * (len(txt) - 1))
    else:
        tw = int(f.getlength(txt))
    asc, desc = f.getmetrics()
    w, h = tw + pad * 2 + abs(shadow_off[0]), asc + desc + pad * 2 + abs(shadow_off[1])
    img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def draw_at(ox, oy, col, sw, scol):
        if tracking:
            x = ox
            for ch in txt:
                d.text((x, oy), ch, font=f, fill=col, stroke_width=sw, stroke_fill=scol)
                x += f.getlength(ch) + tracking
        else:
            d.text((ox, oy), txt, font=f, fill=col, stroke_width=sw, stroke_fill=scol)

    if shadow:
        sh = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        dd = ImageDraw.Draw(sh)
        dd.text((pad + shadow_off[0], pad + shadow_off[1]), txt, font=f, fill=shadow_col + (200,),
                stroke_width=stroke_w + 2, stroke_fill=shadow_col + (200,))
        from PIL import ImageFilter
        sh = sh.filter(ImageFilter.GaussianBlur(shadow))
        img = Image.alpha_composite(img, sh)
        d = ImageDraw.Draw(img)
    draw_at(pad, pad, fill + (255,) if len(fill) == 3 else fill, stroke_w, stroke + (255,) if len(stroke) == 3 else stroke)
    arr = np.asarray(img).astype(np.float32) / 255
    return from_numpy(arr), w, h, pad + asc, pad


def text_width(txt, kind='serif', size=64, wght=700, tracking=0):
    f = font(kind, size, wght)
    if tracking:
        return sum(f.getlength(ch) for ch in txt) + tracking * (len(txt) - 1)
    return f.getlength(txt)
