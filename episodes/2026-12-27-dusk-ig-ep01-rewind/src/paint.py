"""Painterly finish for every plate and cut-out: layered brush strokes (coarse to fine, Hertzmann-style) that follow
the image's own structure, then bristle streaks (line-integral convolution along the stroke field), a canvas weave
and a faint impasto relief. Deterministic: every random draw comes from the seed.

ref: float32 HxWx3 in [0, 1] (sRGB). mask: optional float32 HxW coverage; strokes are clipped to it, so a cut-out
keeps a crisp card edge while its inside is painted."""
import math

import cairocffi as cairo
import cv2
import numpy as np


# ---------------------------------------------------------------- cairo <-> numpy
def surface_from_rgba(rgba):
    """Straight-alpha float RGBA -> cairo ARGB32 (premultiplied BGRA)."""
    rgba = np.clip(rgba, 0, 1)
    a = rgba[..., 3:4]
    pm = rgba[..., :3] * a
    bgra = np.concatenate([pm[..., 2:3], pm[..., 1:2], pm[..., 0:1], a], -1)
    arr = (bgra * 255 + 0.5).astype(np.uint8)
    h, w = arr.shape[:2]
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    buf = np.ndarray((h, surf.get_stride() // 4, 4), np.uint8, buffer=surf.get_data())
    buf[:, :w] = arr
    surf.mark_dirty()
    return surf


def surface_view(surf):
    surf.flush()
    h, w = surf.get_height(), surf.get_width()
    return np.ndarray((h, surf.get_stride() // 4, 4), np.uint8, buffer=surf.get_data())[:, :w]


def rgba_from_surface(surf):
    f = surface_view(surf).astype(np.float32) / 255.0
    a = f[..., 3:4]
    rgb = f[..., [2, 1, 0]] / np.maximum(a, 1e-6)
    rgb = np.where(a > 1e-6, rgb, 0)
    return np.concatenate([np.clip(rgb, 0, 1), a], -1)


def rgb_from_surface(surf):
    """Opaque surfaces: just the colour (premultiplied == straight when alpha is 1)."""
    return surface_view(surf)[..., [2, 1, 0]].astype(np.float32) / 255.0


# ---------------------------------------------------------------- fields
def smooth_noise(h, w, scale, rng, octaves=3):
    out = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        s = max(2, int(scale / (2 ** o)))
        small = rng.standard_normal((h // s + 2, w // s + 2)).astype(np.float32)
        out += amp * cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)
        tot += amp
        amp *= 0.5
    return out / tot


def orientation(ref, rng, sigma=5.0, base=0.95, wobble=0.32):
    """Stroke direction (radians) along edges, falling back to a hand-drawn diagonal field where flat."""
    h, w = ref.shape[:2]
    lum = (ref[..., 0] * 0.3 + ref[..., 1] * 0.59 + ref[..., 2] * 0.11).astype(np.float32)
    lum = cv2.GaussianBlur(lum, (0, 0), 1.5)
    gx = cv2.Sobel(lum, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(lum, cv2.CV_32F, 0, 1, ksize=3)
    jxx = cv2.GaussianBlur(gx * gx, (0, 0), sigma)
    jxy = cv2.GaussianBlur(gx * gy, (0, 0), sigma)
    jyy = cv2.GaussianBlur(gy * gy, (0, 0), sigma)
    tmp = np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2)
    l1, l2 = (jxx + jyy + tmp) / 2, (jxx + jyy - tmp) / 2
    coh = ((l1 - l2) / (l1 + l2 + 1e-7)) ** 2
    # absolute edge strength: smooth light falloff (slope ~0.001/px) gets no say, a drawn edge does
    strength = np.clip((l1 + l2) / 0.05, 0, 1)
    wgt = np.clip(coh * strength * 1.6, 0, 1)
    edge = 0.5 * np.arctan2(2 * jxy, jxx - jyy) + math.pi / 2
    dflt = base + wobble * smooth_noise(h, w, 260, rng)
    vx = wgt * np.cos(2 * edge) + (1 - wgt) * np.cos(2 * dflt)
    vy = wgt * np.sin(2 * edge) + (1 - wgt) * np.sin(2 * dflt)
    return (0.5 * np.arctan2(vy, vx)).astype(np.float32)


def lic(theta, rng, length=9, grain=0.7):
    """Bristle streaks: white noise smeared along the stroke field. Zero mean, unit std."""
    h, w = theta.shape
    noise = rng.random((h, w)).astype(np.float32)
    noise = cv2.GaussianBlur(noise, (0, 0), grain)
    cx, cy = np.cos(theta).astype(np.float32), np.sin(theta).astype(np.float32)
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    acc = noise.copy()
    for sgn in (1.0, -1.0):
        px, py = gx.copy(), gy.copy()
        pdx, pdy = cx * sgn, cy * sgn
        for _ in range(length):
            dx = cv2.remap(cx, px, py, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            dy = cv2.remap(cy, px, py, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
            flip = (dx * pdx + dy * pdy) < 0
            dx = np.where(flip, -dx, dx)
            dy = np.where(flip, -dy, dy)
            px += dx
            py += dy
            pdx, pdy = dx, dy
            acc += cv2.remap(noise, px, py, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    acc /= (2 * length + 1)
    acc -= acc.mean()
    return acc / (acc.std() + 1e-7)


def weave(h, w, rng, period=4.6):
    """Canvas: warp and weft threads with a little irregularity."""
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    jit = smooth_noise(h, w, 40, rng) * 0.9
    a = np.sin(2 * math.pi * (x + jit) / period)
    b = np.sin(2 * math.pi * (y - jit) / period)
    t = 0.5 * (a * (b > 0) + b * (b <= 0))
    t += 0.35 * rng.standard_normal((h, w)).astype(np.float32)
    t = cv2.GaussianBlur(t, (0, 0), 0.6)
    return (t - t.mean()) / (t.std() + 1e-7)


def extend_colours(ref, mask, iters=24):
    """Spread colour outward from the covered area so strokes near a cut-out edge don't drag in black."""
    m = (mask > 0.5).astype(np.float32)
    col = ref * m[..., None]
    wsum = m.copy()
    out = ref.copy()
    k = 5
    for _ in range(iters):
        col_b = cv2.blur(col, (k, k))
        w_b = cv2.blur(wsum, (k, k))
        fill = (wsum < 0.5) & (w_b > 1e-4)
        newc = col_b / np.maximum(w_b, 1e-6)[..., None]
        col = np.where(fill[..., None], newc, col)
        wsum = np.where(fill, 1.0, wsum)
    out = np.where(wsum[..., None] > 0.5, col, ref)
    return out.astype(np.float32)


# ---------------------------------------------------------------- the painter
def paint(ref, seed=0, mask=None, radii=(22, 11, 5.5, 2.6), thresh=(0.0, 0.11, 0.085, 0.07), lengths=(9, 9, 7, 5),
          jitter=0.024, stroke_alpha=0.92, lic_amp=0.075, weave_amp=0.028, impasto=0.05, detail=None,
          dir_base=0.95):
    """Returns float32 RGBA (straight alpha). `detail` (HxW, 0..1) forces fine strokes where it is high (faces,
    numerals) by lowering the threshold there."""
    rng = np.random.default_rng(seed)
    ref = np.clip(ref.astype(np.float32), 0, 1)
    h, w = ref.shape[:2]
    if mask is not None:
        ref = extend_colours(ref, mask)
    theta = orientation(ref, rng, base=dir_base)
    cos_t, sin_t = np.cos(theta), np.sin(theta)

    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    ctx = cairo.Context(surf)
    under = cv2.GaussianBlur(ref, (0, 0), radii[0] * 0.7)
    ctx.set_source_surface(surface_from_rgba(np.concatenate([under, np.ones((h, w, 1), np.float32)], -1)))
    ctx.paint()
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)

    n_strokes = 0
    for li, (R, T, L) in enumerate(zip(radii, thresh, lengths)):
        refR = cv2.GaussianBlur(ref, (0, 0), max(0.6, R * 0.45))
        cur = rgb_from_surface(surf)
        diff = np.abs(cur - refR).sum(-1)
        g = max(2, int(round(R * 0.95)))
        hc, wc = h // g, w // g
        d = diff[:hc * g, :wc * g].reshape(hc, g, wc, g).transpose(0, 2, 1, 3).reshape(hc, wc, g * g)
        err = d.mean(-1)
        am = d.argmax(-1)
        tmap = np.full((hc, wc), T, np.float32)
        if detail is not None and li > 0:
            dsm = cv2.resize(detail.astype(np.float32), (wc, hc), interpolation=cv2.INTER_AREA)
            tmap = tmap * (1 - 0.7 * np.clip(dsm, 0, 1))
        if mask is not None:
            msm = cv2.resize(mask.astype(np.float32), (wc, hc), interpolation=cv2.INTER_AREA)
            keep = msm > 0.02
        else:
            keep = np.ones((hc, wc), bool)
        sel = keep & ((err > tmap) if li > 0 else True)
        cy_idx, cx_idx = np.nonzero(sel)
        if len(cy_idx) == 0:
            continue
        off = am[cy_idx, cx_idx]
        sx = cx_idx * g + off % g + rng.uniform(-0.3, 0.3, len(cx_idx)) * g
        sy = cy_idx * g + off // g + rng.uniform(-0.3, 0.3, len(cy_idx)) * g
        order = rng.permutation(len(sx))
        jit = rng.normal(0, jitter, (len(sx), 3)).astype(np.float32)
        lum_jit = rng.normal(0, jitter * 0.8, len(sx)).astype(np.float32)
        wj = rng.uniform(0.78, 1.18, len(sx))
        aj = rng.uniform(0.82, 1.0, len(sx))
        stop = 0.16 if li == 0 else 0.11
        for k in order:
            x, y = float(sx[k]), float(sy[k])
            ix, iy = min(w - 1, max(0, int(x))), min(h - 1, max(0, int(y)))
            col = refR[iy, ix]
            c = np.clip(col + jit[k] + lum_jit[k], 0, 1)
            pts = [(x, y)]
            pdx = pdy = 0.0
            for step in range(L):
                ix, iy = min(w - 1, max(0, int(x))), min(h - 1, max(0, int(y)))
                dx, dy = float(cos_t[iy, ix]), float(sin_t[iy, ix])
                if dx * pdx + dy * pdy < 0:
                    dx, dy = -dx, -dy
                nx, ny = x + dx * R, y + dy * R
                if not (0 <= nx < w and 0 <= ny < h):
                    break
                jx, jy = int(nx), int(ny)
                if step >= 1 and abs(refR[jy, jx] - col).sum() > stop:
                    break
                x, y, pdx, pdy = nx, ny, dx, dy
                pts.append((x, y))
            ctx.set_source_rgba(float(c[0]), float(c[1]), float(c[2]), stroke_alpha * float(aj[k]))
            ctx.set_line_width(2 * R * float(wj[k]))
            ctx.move_to(*pts[0])
            if len(pts) == 1:
                ctx.line_to(pts[0][0] + 0.01, pts[0][1])
            else:
                for p in pts[1:]:
                    ctx.line_to(*p)
            ctx.stroke()
            n_strokes += 1

    rgb = rgb_from_surface(surf)
    # bristles, canvas and relief
    streak = lic(theta, rng)
    cw = weave(h, w, rng)
    lum = rgb.mean(-1, keepdims=True)
    rgb = rgb * (1 + lic_amp * streak[..., None] * (0.55 + 0.45 * lum))
    height = cv2.GaussianBlur(streak, (0, 0), 0.9) * 0.7 + cw * 0.3
    nx = cv2.Sobel(height, cv2.CV_32F, 1, 0, ksize=3)
    ny = cv2.Sobel(height, cv2.CV_32F, 0, 1, ksize=3)
    shade = (-0.6 * nx - 0.8 * ny)
    shade = shade / (np.abs(shade).std() + 1e-7)
    rgb = rgb + impasto * 0.25 * shade[..., None] * (0.35 + 0.65 * lum)
    rgb = rgb * (1 + weave_amp * cw[..., None])
    rgb = np.clip(rgb, 0, 1)
    alpha = np.ones((h, w), np.float32) if mask is None else np.clip(mask, 0, 1).astype(np.float32)
    out = np.concatenate([rgb, alpha[..., None]], -1)
    paint.last_strokes = n_strokes
    return out


paint.last_strokes = 0
