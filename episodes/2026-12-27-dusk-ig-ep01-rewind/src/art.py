"""Vector art for every plate, prop and puppet piece. Each function draws into a fresh cairo surface and returns it
(unpainted). assets.py runs the painter over each one and caches the result as PNG.

Coordinates are pixels of the asset itself. Puppet parts return (surface, pivot)."""
import math

import cairocffi as cairo
import numpy as np

from core import (ARCH_APEX, ARCH_CX, ARCH_SPRING, ARCH_X0, ARCH_X1, H, PAL, STAGE_LIP, W, arch_path, blob, ellipse,
                  glow, hexc, lin_grad, mix, poly, rad_grad, rgba, rnd, rrect, shade, text_sprite, blit)

TAU = 2 * math.pi
K = 1.0                       # resolution multiplier (assets.py sets 1.25 for plates the camera pushes into)


def surface(w=W, h=H):
    return cairo.ImageSurface(cairo.FORMAT_ARGB32, int(round(w * K)), int(round(h * K)))


def ctx(s):
    c = cairo.Context(s)
    if K != 1.0:
        c.scale(K, K)
    return c


# ============================================================================ proscenium (the fixed frame)
def proscenium():
    s = surface()
    c = ctx(s)
    # wall around the opening: deep wine with a soft falloff
    c.set_source(lin_grad(0, 0, 0, H, [(0, PAL['wine_black']), (0.35, PAL['wine_deep']), (0.8, PAL['claret']),
                                       (1, PAL['wine_black'])]))
    c.paint()
    # gilt outer moulding following the arch (three bands)
    for inset, wdt, col in [(-58, 14, PAL['brass_dk']), (-44, 18, PAL['brass']), (-24, 10, PAL['brass_hi']),
                            (-12, 6, PAL['brass_dk'])]:
        arch_path(c, inset)
        c.set_line_width(wdt)
        rgba(c, col)
        c.stroke()
    # spandrel scrolls
    for side in (-1, 1):
        cx = ARCH_CX + side * 360
        for k in range(3):
            c.new_path()
            r = 60 - k * 16
            c.arc(cx, 205 + k * 6, r, math.pi * (0.1 if side > 0 else 0.9) - 1.2, math.pi * (0.1 if side > 0 else 0.9) + 1.9)
            c.set_line_width(7 - k * 1.5)
            rgba(c, PAL['brass'] if k != 1 else PAL['brass_hi'])
            c.stroke()
        for j in range(5):
            x = ARCH_CX + side * (170 + j * 48)
            y = 160 + (j * j) * 5
            rgba(c, PAL['brass_hi'])
            ellipse(c, x, y, 7, 7)
            c.fill()
    # cartouche at the apex: a sun-clock emblem
    cx, cy = ARCH_CX, 150
    c.set_source(rad_grad(cx - 20, cy - 25, 4, 92, [(0, PAL['brass_glint']), (0.35, PAL['brass_hi']),
                                                     (0.75, PAL['brass']), (1, PAL['brass_dk'])]))
    ellipse(c, cx, cy, 96, 70)
    c.fill()
    rgba(c, PAL['wine_deep'])
    ellipse(c, cx, cy, 70, 50)
    c.fill()
    rgba(c, PAL['brass_hi'])
    c.set_line_width(4)
    ellipse(c, cx, cy, 58, 40)
    c.stroke()
    for k in range(12):
        a = k / 12 * TAU
        c.move_to(cx + math.cos(a) * 44, cy + math.sin(a) * 30)
        c.line_to(cx + math.cos(a) * 54, cy + math.sin(a) * 37)
    c.set_line_width(3)
    c.stroke()
    c.move_to(cx, cy)
    c.line_to(cx, cy - 26)
    c.move_to(cx, cy)
    c.line_to(cx + 20, cy + 8)
    c.set_line_width(4)
    c.stroke()
    # rays above the cartouche
    for k in range(9):
        a = math.pi + (k + 1) / 10 * math.pi
        c.move_to(cx + math.cos(a) * 104, cy + math.sin(a) * 78)
        c.line_to(cx + math.cos(a) * 150, cy + math.sin(a) * 118)
    c.set_line_width(5)
    rgba(c, PAL['brass'])
    c.stroke()
    # pilasters
    for side in (0, 1):
        x0 = 0 if side == 0 else ARCH_X1 + 4
        x1 = ARCH_X0 - 4 if side == 0 else W
        wdt = x1 - x0
        c.set_source(lin_grad(x0, 0, x1, 0, [(0, PAL['brass_dk']), (0.3, PAL['brass_hi']), (0.55, PAL['brass']),
                                             (1, PAL['brass_dk'])]))
        c.rectangle(x0 + 8, 560, wdt - 16, 1010)
        c.fill()
        # flutes
        for k in range(4):
            fx = x0 + 18 + k * (wdt - 36) / 3.4
            c.set_source(lin_grad(fx, 0, fx + 12, 0, [(0, (0.25, 0.15, 0.05, 0.85)), (1, (0.95, 0.8, 0.45, 0.4))]))
            rrect(c, fx, 640, 10, 840, 5)
            c.fill()
        # capital and base
        for y, hgt in [(540, 46), (1486, 70)]:
            c.set_source(lin_grad(0, y, 0, y + hgt, [(0, PAL['brass_hi']), (0.5, PAL['brass']), (1, PAL['brass_dk'])]))
            c.rectangle(x0, y, wdt, hgt)
            c.fill()
        # sconce on the pilaster
        sx, sy = (x0 + x1) / 2, 880
        rgba(c, PAL['brass_dk'])
        c.move_to(sx - 20, sy + 70)
        c.curve_to(sx - 30, sy + 30, sx + 30, sy + 30, sx + 20, sy + 70)
        c.close_path()
        c.fill()
        c.set_source(rad_grad(sx, sy + 6, 2, 34, [(0, PAL['lamp_hot']), (0.5, PAL['lamp']), (1, (1, 0.6, 0.3, 0.0))]))
        ellipse(c, sx, sy + 6, 22, 30)
        c.fill()
        rgba(c, PAL['brass_hi'])
        c.rectangle(sx - 18, sy + 32, 36, 8)
        c.fill()
    # valance (pelmet) across the arch head, scalloped, with fringe
    c.save()
    arch_path(c, -2)
    c.clip()
    vy = ARCH_APEX - 10
    c.set_source(lin_grad(0, vy, 0, vy + 150, [(0, PAL['wine_black']), (0.4, PAL['wine']), (0.75, PAL['wine_hi']),
                                               (1, PAL['wine_deep'])]))
    c.move_to(0, 0)
    c.line_to(W, 0)
    n = 7
    xs = np.linspace(ARCH_X0 - 40, ARCH_X1 + 40, n + 1)
    c.line_to(W, vy + 60)
    for i in range(n, 0, -1):
        xa, xb = xs[i], xs[i - 1]
        c.curve_to(xa, vy + 150, xb, vy + 150, xb, vy + 60)
    c.line_to(0, vy + 60)
    c.close_path()
    c.fill()
    # fringe dots along the scallops
    for i in range(n):
        xa, xb = xs[i], xs[i + 1]
        for k in range(18):
            u = (k + 0.5) / 18
            x = (1 - u) ** 3 * xa + 3 * (1 - u) ** 2 * u * xa + 3 * (1 - u) * u * u * xb + u ** 3 * xb
            y = (1 - u) ** 3 * (vy + 60) + 3 * (1 - u) ** 2 * u * (vy + 150) + 3 * (1 - u) * u * u * (vy + 150) + u ** 3 * (vy + 60)
            rgba(c, PAL['brass_hi'])
            c.rectangle(x - 2, y - 2, 4, 22)
            c.fill()
    c.restore()
    # side drapes: tied back swags inside the arch
    for side in (-1, 1):
        drape(c, side)
    # stage lip, footlight hoods, apron
    c.set_source(lin_grad(0, STAGE_LIP, 0, H, [(0, PAL['umber_mid']), (0.08, PAL['umber']), (0.5, PAL['wine_black']),
                                               (1, (0.03, 0.01, 0.01, 1))]))
    c.rectangle(0, STAGE_LIP, W, H - STAGE_LIP)
    c.fill()
    c.set_source(lin_grad(0, STAGE_LIP - 6, 0, STAGE_LIP + 24, [(0, PAL['brass_hi']), (0.4, PAL['brass']),
                                                                 (1, PAL['brass_dk'])]))
    c.rectangle(0, STAGE_LIP - 6, W, 30)
    c.fill()
    for k in range(9):
        fx = ARCH_X0 + 30 + k * (ARCH_X1 - ARCH_X0 - 60) / 8
        c.set_source(lin_grad(0, STAGE_LIP + 10, 0, STAGE_LIP + 60, [(0, PAL['brass_hi']), (1, PAL['brass_dk'])]))
        c.move_to(fx - 38, STAGE_LIP + 16)
        c.curve_to(fx - 30, STAGE_LIP + 66, fx + 30, STAGE_LIP + 66, fx + 38, STAGE_LIP + 16)
        c.close_path()
        c.fill()
    # brass rail lower down (mostly under the app's own UI)
    c.set_source(lin_grad(0, 1690, 0, 1712, [(0, PAL['brass_hi']), (1, PAL['brass_dk'])]))
    c.rectangle(0, 1690, W, 22)
    c.fill()
    for k in range(12):
        x = 40 + k * 90
        c.set_source(lin_grad(x, 0, x + 14, 0, [(0, PAL['brass_dk']), (0.5, PAL['brass_hi']), (1, PAL['brass_dk'])]))
        c.rectangle(x, 1712, 14, 120)
        c.fill()
    # cut the opening (transparent) and keep a thin inner shadow
    c.save()
    arch_path(c, 0)
    c.clip()
    c.set_operator(cairo.OPERATOR_CLEAR)
    c.paint()
    c.restore()
    # re-draw the drapes and valance over the opening edge (they hang inside it)
    c.save()
    arch_path(c, 0)
    c.clip()
    for side in (-1, 1):
        drape(c, side, inner=True)
    c.restore()
    return s


def drape(c, side, inner=False):
    """A wine swag tied back with a gold rope. side -1 left, +1 right."""
    x_out = ARCH_X0 - 30 if side < 0 else ARCH_X1 + 30
    x_in = ARCH_X0 + 150 if side < 0 else ARCH_X1 - 150
    tie_y = 760
    top = ARCH_APEX + 40
    g = lin_grad(x_out, 0, x_in, 0, [(0, PAL['wine_black']), (0.3, PAL['wine']), (0.55, PAL['wine_hi']),
                                     (0.8, PAL['wine']), (1, PAL['wine_deep'])])
    c.set_source(g)
    c.move_to(x_out, top - 60)
    c.curve_to(x_in + side * -10, top + 40, x_in - side * 40, tie_y - 200, x_out + side * -0 + (40 if side < 0 else -40), tie_y)
    c.curve_to(x_out + (70 if side < 0 else -70), tie_y + 160, x_out + (10 if side < 0 else -10), 1300, x_out, 1560)
    c.line_to(x_out - side * 80, 1560)
    c.line_to(x_out - side * 80, top - 60)
    c.close_path()
    c.fill()
    # folds
    for k in range(4):
        u = (k + 1) / 5
        xa = x_out + (x_in - x_out) * u * 0.8
        c.move_to(xa, top)
        c.curve_to(xa, top + 200, x_out + (30 if side < 0 else -30) * (1 + u), tie_y - 80, x_out + (40 if side < 0 else -40), tie_y)
        c.set_line_width(6)
        rgba(c, PAL['wine_black'], 0.5)
        c.stroke()
    # gold rope tie-back and tassel
    tx = x_out + (40 if side < 0 else -40)
    rgba(c, PAL['brass_hi'])
    c.set_line_width(9)
    c.move_to(tx - 40, tie_y - 10)
    c.curve_to(tx - 10, tie_y + 20, tx + 10, tie_y + 20, tx + 40, tie_y - 10)
    c.stroke()
    c.set_source(lin_grad(tx - 14, 0, tx + 14, 0, [(0, PAL['brass_dk']), (0.5, PAL['brass_hi']), (1, PAL['brass_dk'])]))
    c.move_to(tx - 8, tie_y + 14)
    c.line_to(tx + 8, tie_y + 14)
    c.line_to(tx + 18, tie_y + 90)
    c.line_to(tx - 18, tie_y + 90)
    c.close_path()
    c.fill()


# ============================================================================ the main curtain (inside the arch)
def curtain(w=900, h=1400):
    s = surface(w, h)
    c = ctx(s)
    nf = 11
    for i in range(nf):
        x0 = i * w / nf
        x1 = (i + 1) * w / nf
        g = lin_grad(x0, 0, x1, 0, [(0, PAL['wine_black']), (0.25, PAL['wine']), (0.5, PAL['wine_hi']),
                                    (0.75, PAL['wine']), (1, PAL['wine_black'])])
        c.set_source(g)
        c.rectangle(x0 - 1, 0, x1 - x0 + 2, h)
        c.fill()
    # vertical light falloff (top-lit) and a darker hem
    c.set_source(lin_grad(0, 0, 0, h, [(0, (0, 0, 0, 0.55)), (0.25, (0, 0, 0, 0.0)), (0.85, (0, 0, 0, 0.1)),
                                       (1, (0, 0, 0, 0.45))]))
    c.paint()
    # gold braid and fringe at the hem
    c.set_source(lin_grad(0, h - 90, 0, h - 60, [(0, PAL['brass_hi']), (1, PAL['brass_dk'])]))
    c.rectangle(0, h - 92, w, 30)
    c.fill()
    for k in range(int(w / 7)):
        x = k * 7 + 2
        rgba(c, PAL['brass_hi'] if k % 2 else PAL['brass'])
        c.rectangle(x, h - 62, 4, 54 + 6 * math.sin(k * 1.7))
        c.fill()
    return s


# ============================================================================ the brass watch (macro)
def watch_case(R=380):
    """Case, bow, crown and bezel. Centre of the dial at (cx, cy) of the returned surface."""
    w, h = int(R * 2.5), int(R * 3.0)
    cx, cy = w / 2, h - R * 1.25
    s = surface(w, h)
    c = ctx(s)
    # bow (ring) and crown
    c.set_line_width(R * 0.085)
    c.set_source(lin_grad(cx - R * 0.4, 0, cx + R * 0.4, 0, [(0, PAL['brass_dk']), (0.4, PAL['brass_hi']),
                                                                (1, PAL['brass_dk'])]))
    ellipse(c, cx, cy - R * 1.42, R * 0.34, R * 0.3)
    c.stroke()
    c.set_source(lin_grad(cx - R * 0.16, 0, cx + R * 0.16, 0, [(0, PAL['brass_dk']), (0.45, PAL['brass_glint']),
                                                                (1, PAL['brass_dk'])]))
    rrect(c, cx - R * 0.15, cy - R * 1.2, R * 0.3, R * 0.2, R * 0.04)
    c.fill()
    for k in range(9):
        x = cx - R * 0.13 + k * R * 0.0325
        rgba(c, PAL['brass_dk'], 0.7)
        c.rectangle(x, cy - R * 1.19, R * 0.012, R * 0.18)
        c.fill()
    c.set_source(lin_grad(cx - R * 0.1, 0, cx + R * 0.1, 0, [(0, PAL['brass_dk']), (0.5, PAL['brass_hi']),
                                                               (1, PAL['brass_dk'])]))
    c.rectangle(cx - R * 0.08, cy - R * 1.02, R * 0.16, R * 0.08)
    c.fill()
    # case body
    c.set_source(rad_grad(cx, cy, R * 0.9, R * 1.06, [(0, PAL['brass_dk']), (0.4, PAL['brass']), (0.7, PAL['brass_hi']),
                                                      (1, PAL['brass_dk'])], fx=cx - R * 0.3, fy=cy - R * 0.4))
    ellipse(c, cx, cy, R * 1.06, R * 1.06)
    c.fill()
    # milled edge
    for k in range(180):
        a = k / 180 * TAU
        c.move_to(cx + math.cos(a) * R * 1.0, cy + math.sin(a) * R * 1.0)
        c.line_to(cx + math.cos(a) * R * 1.055, cy + math.sin(a) * R * 1.055)
    c.set_line_width(R * 0.007)
    rgba(c, PAL['brass_dk'], 0.8)
    c.stroke()
    # bezel
    c.set_source(lin_grad(cx - R, cy - R, cx + R, cy + R, [(0, PAL['brass_glint']), (0.3, PAL['brass_hi']),
                                                           (0.6, PAL['brass']), (1, PAL['brass_dk'])]))
    c.set_line_width(R * 0.075)
    ellipse(c, cx, cy, R * 0.955, R * 0.955)
    c.stroke()
    # hole for the dial
    c.set_operator(cairo.OPERATOR_CLEAR)
    ellipse(c, cx, cy, R * 0.915, R * 0.915)
    c.fill()
    return s, (cx, cy)


def watch_dial(R=380, warm=1.0):
    """The enamel dial with Roman numerals, minute track and the age window at 6 o'clock."""
    w = h = int(R * 1.86)
    cx = cy = w / 2
    s = surface(w, h)
    c = ctx(s)
    c.set_source(rad_grad(cx - R * 0.25, cy - R * 0.3, R * 0.05, R * 0.95,
                          [(0, mix(PAL['ivory'], (1, 1, 1, 1), 0.3)), (0.6, PAL['ivory']), (0.92, PAL['cream']),
                           (1, PAL['parch'])]))
    ellipse(c, cx, cy, R * 0.92, R * 0.92)
    c.fill()
    # guilloche rings
    for k in range(26):
        rgba(c, PAL['parch'], 0.18)
        c.set_line_width(1.2)
        ellipse(c, cx, cy, R * (0.2 + k * 0.012), R * (0.2 + k * 0.012))
        c.stroke()
    # minute track
    for k in range(60):
        a = k / 60 * TAU - math.pi / 2
        r0 = R * (0.80 if k % 5 == 0 else 0.835)
        c.move_to(cx + math.cos(a) * r0, cy + math.sin(a) * r0)
        c.line_to(cx + math.cos(a) * R * 0.87, cy + math.sin(a) * R * 0.87)
        c.set_line_width(R * (0.012 if k % 5 == 0 else 0.005))
        rgba(c, PAL['umber'])
        c.stroke()
    rgba(c, PAL['umber'], 0.9)
    c.set_line_width(R * 0.006)
    ellipse(c, cx, cy, R * 0.875, R * 0.875)
    c.stroke()
    ellipse(c, cx, cy, R * 0.795, R * 0.795)
    c.stroke()
    # Roman numerals, radially placed (upright)
    numerals = ['XII', 'I', 'II', 'III', 'IIII', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI']
    for k, nm in enumerate(numerals):
        if nm == 'VI':
            continue                      # the age window sits there
        a = k / 12 * TAU - math.pi / 2
        size = int(R * 0.15)
        spr, tw, th, base, pad = text_sprite(nm, 'caps', size, 700, fill=(40, 22, 14))
        r = R * 0.66
        x, y = cx + math.cos(a) * r, cy + math.sin(a) * r
        c.save()
        c.translate(x, y)
        c.rotate(a + math.pi / 2)
        c.translate(-tw / 2, -th / 2 + size * 0.02)
        c.set_source_surface(spr, 0, 0)
        c.paint()
        c.restore()
    # age window frame (digits are drawn live)
    wx, wy, ww, wh = cx - R * 0.17, cy + R * 0.42, R * 0.34, R * 0.2
    c.set_source(lin_grad(wx, wy, wx, wy + wh, [(0, PAL['brass_dk']), (0.5, PAL['brass_hi']), (1, PAL['brass_dk'])]))
    rrect(c, wx - R * 0.03, wy - R * 0.03, ww + R * 0.06, wh + R * 0.06, R * 0.03)
    c.fill()
    rgba(c, (0.12, 0.05, 0.05, 1))
    rrect(c, wx, wy, ww, wh, R * 0.02)
    c.fill()
    # makers' small seconds ring (decorative)
    rgba(c, PAL['umber'], 0.5)
    c.set_line_width(R * 0.004)
    ellipse(c, cx, cy - R * 0.36, R * 0.12, R * 0.12)
    c.stroke()
    return s, (cx, cy), (wx, wy, ww, wh)


def watch_hand(kind, R=380):
    """Breguet-style hands. Returned with the pivot at (px, py); the hand points up (12 o'clock)."""
    L = {'hour': 0.5, 'minute': 0.74, 'second': 0.84}[kind] * R
    tail = {'hour': 0.08, 'minute': 0.1, 'second': 0.2}[kind] * R
    wdt = {'hour': 0.05, 'minute': 0.036, 'second': 0.012}[kind] * R
    w, h = int(R * 0.4), int(L + tail + R * 0.12)
    px, py = w / 2, L + R * 0.06
    s = surface(w, h)
    c = ctx(s)
    col = (0.10, 0.08, 0.16, 1) if kind != 'second' else (0.55, 0.12, 0.12, 1)
    rgba(c, col)
    if kind == 'second':
        c.move_to(px - wdt / 2, py + tail)
        c.line_to(px - wdt * 0.3, py - L)
        c.line_to(px + wdt * 0.3, py - L)
        c.line_to(px + wdt / 2, py + tail)
        c.close_path()
        c.fill()
        ellipse(c, px, py + tail * 0.75, wdt * 2.4, wdt * 2.4)
        c.fill()
        ellipse(c, px, py, wdt * 2.0, wdt * 2.0)
        c.fill()
    else:
        c.move_to(px - wdt / 2, py + tail)
        c.line_to(px - wdt / 2, py - L * 0.62)
        c.line_to(px, py - L)
        c.line_to(px + wdt / 2, py - L * 0.62)
        c.line_to(px + wdt / 2, py + tail)
        c.close_path()
        c.fill()
        # the Breguet moon (hollow ring)
        c.set_line_width(wdt * 0.55)
        ellipse(c, px, py - L * 0.66, wdt * 1.15, wdt * 1.15)
        c.stroke()
        ellipse(c, px, py, wdt * 1.3, wdt * 1.3)
        c.fill()
    # brass cap
    c.set_source(rad_grad(px - 2, py - 2, 1, R * 0.03, [(0, PAL['brass_glint']), (1, PAL['brass'])]))
    ellipse(c, px, py, R * 0.026, R * 0.026)
    c.fill()
    return s, (px, py)


def gear(r=150, teeth=24, hub=0.28, spokes=5, col=None):
    col = col or PAL['brass']
    w = h = int(r * 2.3)
    cx = cy = w / 2
    s = surface(w, h)
    c = ctx(s)
    pts = []
    for k in range(teeth * 4):
        a = k / (teeth * 4) * TAU
        ph = k % 4
        rr = r * (1.0 if ph in (1, 2) else 0.88)
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
    poly(c, pts)
    c.set_source(rad_grad(cx - r * 0.3, cy - r * 0.3, r * 0.1, r * 1.1, [(0, PAL['brass_glint']), (0.4, col),
                                                                         (1, PAL['brass_dk'])]))
    c.fill_preserve()
    rgba(c, PAL['brass_dk'])
    c.set_line_width(r * 0.02)
    c.stroke()
    # lightening holes between spokes
    c.set_operator(cairo.OPERATOR_CLEAR)
    for k in range(spokes):
        a0 = k / spokes * TAU + 0.18
        a1 = (k + 1) / spokes * TAU - 0.18
        c.new_path()
        c.arc(cx, cy, r * 0.74, a0, a1)
        c.arc_negative(cx, cy, r * (hub + 0.1), a1 - 0.12, a0 + 0.12)
        c.close_path()
        c.fill()
    c.set_operator(cairo.OPERATOR_OVER)
    rgba(c, PAL['brass_dk'])
    ellipse(c, cx, cy, r * 0.1, r * 0.1)
    c.fill()
    rgba(c, PAL['brass_glint'], 0.8)
    ellipse(c, cx - r * 0.02, cy - r * 0.02, r * 0.04, r * 0.04)
    c.fill()
    return s, (cx, cy)


def small_watch(r=60):
    """The watch at puppet scale (in a hand, on a chain)."""
    w = h = int(r * 3.2)
    cx, cy = w / 2, h * 0.6
    s = surface(w, h)
    c = ctx(s)
    c.set_source(rad_grad(cx - r * 0.3, cy - r * 0.3, r * 0.1, r * 1.05,
                          [(0, PAL['brass_glint']), (0.45, PAL['brass_hi']), (0.8, PAL['brass']), (1, PAL['brass_dk'])]))
    ellipse(c, cx, cy, r, r)
    c.fill()
    rgba(c, PAL['ivory'])
    ellipse(c, cx, cy, r * 0.78, r * 0.78)
    c.fill()
    rgba(c, PAL['umber'])
    for k in range(12):
        a = k / 12 * TAU
        c.move_to(cx + math.cos(a) * r * 0.62, cy + math.sin(a) * r * 0.62)
        c.line_to(cx + math.cos(a) * r * 0.72, cy + math.sin(a) * r * 0.72)
    c.set_line_width(r * 0.05)
    c.stroke()
    c.move_to(cx, cy)
    c.line_to(cx, cy - r * 0.5)
    c.move_to(cx, cy)
    c.line_to(cx + r * 0.35, cy + r * 0.1)
    c.set_line_width(r * 0.07)
    c.stroke()
    c.set_source(lin_grad(cx - r * 0.2, 0, cx + r * 0.2, 0, [(0, PAL['brass_dk']), (0.5, PAL['brass_hi']),
                                                             (1, PAL['brass_dk'])]))
    c.rectangle(cx - r * 0.16, cy - r * 1.22, r * 0.32, r * 0.24)
    c.fill()
    c.set_line_width(r * 0.09)
    ellipse(c, cx, cy - r * 1.42, r * 0.28, r * 0.24)
    c.stroke()
    return s, (cx, cy - r * 1.62)          # pivot: where the chain attaches


# ============================================================================ the twins (profile rig)
def _hair_col(grey):
    """grey 0 (chestnut, 17) .. 1 (white, 84)."""
    if grey <= 0.6:
        return mix(PAL['hair'], PAL['hair_grey'], grey / 0.6), mix(PAL['hair_hi'], (0.85, 0.82, 0.78, 1), grey / 0.6)
    u = (grey - 0.6) / 0.4
    return mix(PAL['hair_grey'], PAL['hair_white'], u), mix((0.85, 0.82, 0.78, 1), (1, 1, 1, 1), u)


def head_profile(S=4.0, age=17, grey=0.0, expr='neutral', ribbon=None, dress=None, eyes=1.0, collar=True, bust=True):
    """Profile facing right. S = pixels per unit (the head is ~120 units tall).
    expr: neutral, wonder, sad, fierce, shock, sleep. eyes: 1 open .. 0 closed. Returns (surface, pivot=neck base)."""
    ribbon = ribbon or PAL['wine']
    dress = dress or PAL['wine']
    W_, H_ = int(220 * S), int(250 * S)
    s = surface(W_, H_)
    c = ctx(s)
    c.translate(W_ * 0.46, H_ * 0.40)
    c.scale(S, S)
    old = clamp01((age - 17) / 67)
    hair, hair_hi = _hair_col(grey)
    skin = mix(PAL['skin'], (0.9, 0.78, 0.7, 1), old * 0.5)
    skin_sh = mix(PAL['skin_sh'], (0.68, 0.52, 0.46, 1), old * 0.5)
    # ---- shoulders and dress (behind the neck)
    if bust:
      c.set_source(lin_grad(-90, 70, 70, 140, [(0, shade(dress, 0.55)), (0.6, dress), (1, shade(dress, 1.15))]))
      c.move_to(-95, 150)
      c.curve_to(-92, 108, -55, 86, -10, 84)
      c.curve_to(25, 84, 55, 96, 64, 120)
      c.line_to(70, 150)
      c.close_path()
      c.fill()
    # ---- back hair mass (behind the head)
    rgba(c, shade(hair, 0.8))
    if age >= 70:
        # a low bun
        ellipse(c, -50, 2, 26, 24)
        c.fill()
        blob(c, [(-44, -58), (-60, -30), (-62, 6), (-40, 26), (-10, 18), (-20, -50)])
        c.fill()
    else:
        blob(c, [(10, -66), (-30, -64), (-58, -40), (-66, 0), (-60, 40), (-46, 58), (-18, 60), (-6, 30), (-4, -20)])
        c.fill()
    # ---- neck
    c.set_source(lin_grad(-10, 40, 30, 40, [(0, skin_sh), (1, skin)]))
    c.move_to(-14, 30)
    c.curve_to(-16, 60, -18, 80, -22, 92)
    c.line_to(26, 92)
    c.curve_to(20, 76, 18, 60, 22, 44)
    c.close_path()
    c.fill()
    if collar:
        rgba(c, PAL['ivory'])
        c.move_to(-34, 88)
        c.curve_to(-20, 104, 20, 104, 36, 88)
        c.curve_to(22, 96, -20, 96, -34, 88)
        c.fill()
        for k in range(7):
            ellipse(c, -28 + k * 9.5, 97 + 2 * math.sin(k), 4.4, 4.4)
            c.fill()
    # ---- head: skull + face profile (one path)
    face = [(-40, -40), (-20, -60), (14, -62), (36, -48), (45, -28), (48, -14), (46, -5), (52, 4), (60, 14),
            (56, 19), (49, 22), (51, 27), (49, 31), (47, 33), (50, 37), (47, 41), (44, 50), (36, 57), (22, 60),
            (6, 54), (-8, 44), (-22, 36), (-36, 18), (-46, -8)]
    if old > 0.6:
        face[16] = (43, 52)
        face[17] = (34, 60)
        face[18] = (18, 62)
    c.set_source(lin_grad(-40, 0, 60, 0, [(0, skin_sh), (0.45, skin), (1, shade(skin, 1.05))]))
    blob(c, face, tension=0.42)
    c.fill()
    # jaw shadow and cheek blush
    rgba(c, skin_sh, 0.35)
    blob(c, [(-8, 44), (6, 54), (22, 60), (14, 48), (0, 40)], tension=0.5)
    c.fill()
    c.set_source(rad_grad(26, 18, 1, 16, [(0, (PAL['blush'][0], PAL['blush'][1], PAL['blush'][2], 0.55 - old * 0.25)),
                                          (1, (PAL['blush'][0], PAL['blush'][1], PAL['blush'][2], 0))]))
    ellipse(c, 26, 18, 18, 14)
    c.fill()
    # ---- ear
    rgba(c, skin_sh)
    blob(c, [(-6, -6), (2, -10), (6, 0), (4, 12), (-2, 18), (-8, 10)])
    c.fill()
    rgba(c, shade(skin_sh, 0.75))
    c.set_line_width(1.6)
    c.move_to(0, -4)
    c.curve_to(4, 2, 2, 10, -2, 12)
    c.stroke()
    # ---- eye (profile almond, opening to the right)
    ex, ey = 34, -8
    lid = {'neutral': 0.0, 'wonder': -0.25, 'sad': 0.25, 'fierce': 0.3, 'shock': -0.35, 'sleep': 1.0}.get(expr, 0)
    openness = max(0.0, min(1.0, eyes * (1 - max(0, lid) * 0.6)))
    if expr == 'sleep':
        openness = 0.0
    if openness > 0.05:
        rgba(c, (0.98, 0.95, 0.9, 1))
        c.move_to(ex - 9, ey)
        c.curve_to(ex - 4, ey - 6 * openness, ex + 6, ey - 6 * openness, ex + 9, ey - 0.5)
        c.curve_to(ex + 5, ey + 4 * openness, ex - 4, ey + 4 * openness, ex - 9, ey)
        c.fill()
        rgba(c, (0.22, 0.12, 0.07, 1))
        ellipse(c, ex + 3.5, ey - 0.5, 3.6, 4.6 * openness)
        c.fill()
        rgba(c, (1, 1, 1, 0.9))
        ellipse(c, ex + 4.6, ey - 2.2 * openness, 1.1, 1.1)
        c.fill()
    # upper lid line + lashes
    rgba(c, (0.18, 0.07, 0.06, 1))
    c.set_line_width(2.2)
    c.move_to(ex - 10, ey + (0 if openness > 0.05 else 1))
    if openness > 0.05:
        c.curve_to(ex - 4, ey - 7 * openness, ex + 6, ey - 7 * openness, ex + 10, ey - 0.5)
    else:
        c.curve_to(ex - 4, ey + 4, ex + 6, ey + 4, ex + 10, ey + 0.5)
    c.stroke()
    for k in range(3):
        bx = ex + 4 + k * 2.6
        by = ey - (5.2 - k * 1.4) * max(openness, 0.15) + (0 if openness > 0.05 else 3)
        c.move_to(bx, by)
        c.line_to(bx + 3.2, by - 2.6 + (4 if openness <= 0.05 else 0))
    c.set_line_width(1.4)
    c.stroke()
    # brow
    brow = {'neutral': (0, 0), 'wonder': (-4, -2), 'sad': (-3, 3), 'fierce': (3, -3), 'shock': (-6, -2),
            'sleep': (0, 1)}.get(expr, (0, 0))
    rgba(c, shade(hair, 0.65) if grey < 0.7 else (0.6, 0.58, 0.55, 1))
    c.set_line_width(3.2)
    c.move_to(ex - 12, ey - 13 + brow[0] * 0.5)
    c.curve_to(ex - 4, ey - 18 + brow[0], ex + 6, ey - 18 + brow[1], ex + 12, ey - 13 + brow[1])
    c.stroke()
    # ---- nose shading, nostril, mouth
    rgba(c, skin_sh, 0.8)
    c.set_line_width(1.6)
    c.move_to(55, 18)
    c.curve_to(52, 19, 50, 18, 49, 16)
    c.stroke()
    mouth_open = {'shock': 4.5, 'wonder': 2.2, 'fierce': 0.0}.get(expr, 0.0)
    lip = mix(PAL['rose'], (0.7, 0.45, 0.42, 1), old)
    rgba(c, lip)
    if mouth_open > 0:
        ellipse(c, 47.5, 33, 3.2, mouth_open)
        c.fill()
        rgba(c, (0.25, 0.05, 0.06, 1))
        ellipse(c, 48.2, 33, 1.8, mouth_open * 0.7)
        c.fill()
    else:
        c.move_to(51, 28)
        c.curve_to(48, 29, 47, 31, 47.5, 33)
        c.curve_to(48, 35, 50, 36.5, 50, 37)
        c.line_to(46, 33)
        c.close_path()
        c.fill()
        rgba(c, (0.35, 0.12, 0.1, 0.9))
        c.set_line_width(1.5)
        drop = {'sad': 2.0, 'fierce': -0.5}.get(expr, 0.4)
        c.move_to(48.5, 33)
        c.line_to(42, 33.5 + drop)
        c.stroke()
    # ---- age lines
    if old > 0.25:
        k = (old - 0.25) / 0.75
        rgba(c, skin_sh, 0.35 + 0.45 * k)
        c.set_line_width(1.2 + 0.6 * k)
        for j in range(int(1 + 2 * k)):
            c.move_to(ex - 12 - j * 2.5, ey - 1 + j * 3)
            c.line_to(ex - 17 - j * 3, ey - 2 + j * 5)
        c.stroke()
        c.move_to(47, 22)
        c.curve_to(40, 26, 38, 32, 40, 40)
        c.stroke()
        if old > 0.6:
            c.move_to(36, -30)
            c.curve_to(40, -31, 43, -31, 45, -30)
            c.move_to(34, -36)
            c.curve_to(39, -37, 42, -37, 44, -36)
            c.move_to(32, 44)
            c.curve_to(30, 50, 26, 54, 20, 56)
            c.stroke()
            rgba(c, skin_sh, 0.3)
            ellipse(c, 20, 26, 12, 9)
            c.fill()
    # ---- front hair: bob with a side fringe, or swept back into the bun when old
    c.set_source(lin_grad(-40, -60, 30, 40, [(0, hair_hi), (0.5, hair), (1, shade(hair, 0.75))]))
    c.save()
    if age >= 70:
        blob(c, [(40, -42), (24, -60), (-10, -66), (-42, -50), (-56, -22), (-52, 6), (-40, 0), (-30, -30),
                 (-6, -46), (20, -46)], tension=0.45)
        c.fill_preserve()
        c.clip()
    else:
        blob(c, [(44, -34), (34, -58), (6, -68), (-30, -62), (-58, -38), (-66, 0), (-62, 40), (-52, 58),
                 (-36, 62), (-30, 46), (-38, 30), (-40, 4), (-28, -18), (-8, -30), (18, -32), (34, -26)],
             tension=0.45)
        c.fill()
        # the curl at the end of the bob, under the ear
        blob(c, [(-36, 40), (-20, 46), (-12, 58), (-24, 64), (-44, 60)])
        c.fill()
        # strands stay inside the hair: clip to the bob (front mass + curl)
        blob(c, [(44, -34), (34, -58), (6, -68), (-30, -62), (-58, -38), (-66, 0), (-62, 40), (-52, 58),
                 (-36, 62), (-30, 46), (-38, 30), (-40, 4), (-28, -18), (-8, -30), (18, -32), (34, -26)],
             tension=0.45)
        blob(c, [(-36, 40), (-20, 46), (-12, 58), (-24, 64), (-44, 60)])
        c.clip()
    # strands and highlights
    c.set_line_width(1.6)
    for k in range(16):
        u = k / 15
        rgba(c, hair_hi, 0.55)
        c.move_to(30 - u * 70, -58 + u * 10)
        c.curve_to(10 - u * 60, -40 + u * 20, -30 - u * 20, -10 + u * 30, -40 - u * 18, 30 + u * 20)
        c.stroke()
    # grey strands creeping in (in front, before the hair turns fully)
    if 0.02 < grey < 0.95:
        rng = np.random.default_rng(7)
        n = int(6 + grey * 40)
        for k in range(n):
            u = rng.random()
            rgba(c, (0.88, 0.86, 0.83, 1), 0.55 + 0.4 * min(1, grey * 2))
            c.set_line_width(1.2 + rng.random())
            x0 = 34 - u * 80
            c.move_to(x0, -58 + u * 8)
            c.curve_to(x0 - 10, -30, x0 - 18 - u * 6, 0, x0 - 22 - u * 6, 26 + u * 20)
            c.stroke()
    c.restore()
    # ribbon (a bow at the crown)
    if ribbon is not None and age < 70:
        rgba(c, ribbon)
        blob(c, [(-26, -58), (-46, -76), (-52, -60), (-36, -52)])
        c.fill()
        blob(c, [(-26, -58), (-6, -80), (2, -64), (-16, -54)])
        c.fill()
        rgba(c, shade(ribbon, 0.7))
        ellipse(c, -24, -58, 6, 5)
        c.fill()
    return s, (W_ * 0.46 + 2 * S, H_ * 0.40 + 92 * S)


def clamp01(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


# full-body pieces (profile, facing right). Units: the figure is ~600 units tall, feet at y=0.
def body_profile(S=1.0, dress=None, age=17):
    dress = dress or PAL['wine']
    W_, H_ = int(260 * S), int(520 * S)
    s = surface(W_, H_)
    c = ctx(s)
    c.translate(W_ * 0.5, H_)
    c.scale(S, S)
    stoop = clamp01((age - 50) / 34) * 14
    # skirt to mid-calf (A-line), bodice, waist sash
    c.set_source(lin_grad(-90, 0, 90, 0, [(0, shade(dress, 0.55)), (0.55, dress), (1, shade(dress, 1.12))]))
    c.move_to(-14 - stoop, -470)
    c.curve_to(-40 - stoop, -440, -44, -380, -40, -330)
    c.curve_to(-70, -260, -96, -170, -104, -110)
    c.curve_to(-60, -100, 40, -100, 96, -112)
    c.curve_to(86, -180, 60, -270, 38, -330)
    c.curve_to(40, -380, 34, -440, 14 - stoop, -470)
    c.close_path()
    c.fill()
    # hem shadow and folds
    for k in range(4):
        x = -70 + k * 45
        rgba(c, shade(dress, 0.6), 0.5)
        c.set_line_width(5)
        c.move_to(x * 0.4, -320)
        c.curve_to(x * 0.6, -250, x * 0.9, -170, x, -108)
        c.stroke()
    rgba(c, PAL['brass'] if dress != PAL['cream'] else PAL['wine'])
    c.rectangle(-40, -338, 80, 12)
    c.fill()
    rgba(c, PAL['ivory'])
    c.move_to(-22 - stoop, -470)
    c.curve_to(-10, -452, 12, -452, 24 - stoop, -470)
    c.curve_to(10, -460, -10, -460, -22 - stoop, -470)
    c.fill()
    return s, (W_ * 0.5, H_ - 330 * S)        # pivot: the waist


def leg_profile(S=1.0, near=True):
    W_, H_ = int(80 * S), int(150 * S)
    s = surface(W_, H_)
    c = ctx(s)
    c.translate(W_ * 0.4, 0)
    c.scale(S, S)
    sk = (0.22, 0.12, 0.1, 1) if near else (0.15, 0.08, 0.07, 1)
    rgba(c, sk)
    c.move_to(-8, 0)
    c.curve_to(-9, 50, -6, 100, -5, 130)
    c.line_to(6, 130)
    c.curve_to(8, 100, 10, 50, 9, 0)
    c.close_path()
    c.fill()
    # shoe (points right)
    rgba(c, (0.1, 0.05, 0.05, 1))
    c.move_to(-8, 126)
    c.curve_to(-8, 144, 10, 146, 34, 144)
    c.curve_to(36, 136, 24, 130, 8, 126)
    c.close_path()
    c.fill()
    rgba(c, PAL['brass'])
    ellipse(c, 10, 134, 3, 3)
    c.fill()
    return s, (W_ * 0.4, 2 * S)               # pivot: knee-ish top (under the hem)


def arm_profile(S=1.0, dress=None, near=True, hand_open=False):
    """Sleeve + forearm + hand as one piece hanging down from the shoulder pivot."""
    dress = dress or PAL['wine']
    W_, H_ = int(90 * S), int(250 * S)
    s = surface(W_, H_)
    c = ctx(s)
    c.translate(W_ * 0.5, 14 * S)
    c.scale(S, S)
    col = dress if near else shade(dress, 0.7)
    c.set_source(lin_grad(-20, 0, 20, 0, [(0, shade(col, 0.7)), (1, col)]))
    c.move_to(-16, -6)
    c.curve_to(-20, 60, -16, 120, -12, 170)
    c.line_to(12, 170)
    c.curve_to(16, 120, 20, 60, 16, -6)
    c.close_path()
    c.fill()
    rgba(c, PAL['ivory'])
    c.rectangle(-13, 160, 26, 10)
    c.fill()
    skin = PAL['skin'] if near else shade(PAL['skin'], 0.82)
    rgba(c, skin)
    if hand_open:
        blob(c, [(-9, 168), (10, 168), (14, 196), (6, 214), (-6, 212), (-12, 192)])
    else:
        blob(c, [(-9, 168), (10, 168), (13, 190), (2, 204), (-10, 196)])
    c.fill()
    rgba(c, shade(skin, 0.8))
    c.set_line_width(1.5)
    c.move_to(9, 176)
    c.curve_to(14, 184, 12, 190, 8, 192)
    c.stroke()
    return s, (W_ * 0.5, 14 * S)


# ============================================================================ sets (painted plates)
def _wall_damask(c, x0, y0, x1, y1, base, motif, step=120, rot=0):
    c.save()
    c.rectangle(x0, y0, x1 - x0, y1 - y0)
    c.clip()
    rgba(c, base)
    c.paint()
    for j, y in enumerate(np.arange(y0 - step, y1 + step, step)):
        for i, x in enumerate(np.arange(x0 - step, x1 + step, step)):
            xx = x + (step / 2 if j % 2 else 0)
            rgba(c, motif, 0.5)
            c.save()
            c.translate(xx, y)
            for k in range(4):
                c.rotate(math.pi / 2)
                blob(c, [(0, 0), (step * 0.12, -step * 0.08), (step * 0.22, 0), (step * 0.12, step * 0.07)])
                c.fill()
            ellipse(c, 0, 0, step * 0.05, step * 0.05)
            c.fill()
            c.restore()
    c.restore()


def parlour(w=1300, h=2300, lamp=(640, 980)):
    """The twins' parlour: damask wall, arched dusk window, fringed lamp, wainscot, floorboards."""
    s = surface(w, h)
    c = ctx(s)
    floor_y = h * 0.64
    _wall_damask(c, 0, 0, w, floor_y, PAL['wine_deep'], PAL['claret'], step=130)
    # arched window with a dusk sky
    wx0, wx1, wtop, wbot = w * 0.62, w * 0.9, h * 0.2, h * 0.47
    c.save()
    c.move_to(wx0, wbot)
    c.line_to(wx0, wtop + (wx1 - wx0) / 2)
    c.arc(( wx0 + wx1) / 2, wtop + (wx1 - wx0) / 2, (wx1 - wx0) / 2, math.pi, TAU)
    c.line_to(wx1, wbot)
    c.close_path()
    c.clip_preserve()
    c.set_source(lin_grad(0, wtop, 0, wbot, [(0, hexc('2a2350')), (0.45, hexc('8a3b5a')), (0.8, hexc('e58a4e')),
                                             (1, hexc('ffd08a'))]))
    c.fill()
    # rooftops outside
    rgba(c, hexc('2a1420'))
    pts = [(wx0, wbot)]
    x = wx0
    k = 0
    while x < wx1:
        hh = 40 + 60 * rnd(3, k)
        pts += [(x, wbot - hh), (x + 50, wbot - hh)]
        x += 50
        k += 1
    pts += [(wx1, wbot)]
    poly(c, pts)
    c.fill()
    c.restore()
    # window frame and mullions
    rgba(c, PAL['walnut'])
    c.set_line_width(18)
    c.move_to(wx0, wbot)
    c.line_to(wx0, wtop + (wx1 - wx0) / 2)
    c.arc((wx0 + wx1) / 2, wtop + (wx1 - wx0) / 2, (wx1 - wx0) / 2, math.pi, TAU)
    c.line_to(wx1, wbot)
    c.close_path()
    c.stroke()
    c.set_line_width(8)
    c.move_to((wx0 + wx1) / 2, wtop)
    c.line_to((wx0 + wx1) / 2, wbot)
    c.move_to(wx0, wtop + (wbot - wtop) * 0.55)
    c.line_to(wx1, wtop + (wbot - wtop) * 0.55)
    c.stroke()
    # sill
    rgba(c, shade(PAL['walnut'], 1.1))
    c.rectangle(wx0 - 30, wbot, wx1 - wx0 + 60, 26)
    c.fill()
    # a framed painting on the left
    px0, py0 = w * 0.1, h * 0.24
    rgba(c, PAL['brass'])
    c.rectangle(px0, py0, 230, 290)
    c.fill()
    c.set_source(lin_grad(0, py0, 0, py0 + 290, [(0, hexc('3b3a2a')), (1, hexc('6a4a2a'))]))
    c.rectangle(px0 + 22, py0 + 22, 186, 246)
    c.fill()
    rgba(c, hexc('c9a46a'), 0.8)
    ellipse(c, px0 + 115, py0 + 120, 40, 52)
    c.fill()
    # wainscot
    c.set_source(lin_grad(0, floor_y - 300, 0, floor_y, [(0, PAL['walnut']), (1, PAL['umber'])]))
    c.rectangle(0, floor_y - 300, w, 300)
    c.fill()
    for k in range(7):
        x = 30 + k * w / 7
        rgba(c, PAL['umber'], 0.8)
        c.set_line_width(5)
        rrect(c, x, floor_y - 270, w / 7 - 60, 220, 8)
        c.stroke()
    rgba(c, PAL['brass_dk'])
    c.rectangle(0, floor_y - 310, w, 14)
    c.fill()
    # floorboards in perspective toward a vanishing point
    vx, vy = w * 0.5, h * 0.38
    c.set_source(lin_grad(0, floor_y, 0, h, [(0, hexc('3a2014')), (1, hexc('1e0f09'))]))
    c.rectangle(0, floor_y, w, h - floor_y)
    c.fill()
    for k in range(-14, 15):
        xb = vx + k * 120
        xt = vx + (xb - vx) * (floor_y - vy) / (h - vy)
        rgba(c, (0.1, 0.05, 0.03, 1), 0.7)
        c.set_line_width(3)
        c.move_to(xt, floor_y)
        c.line_to(xb, h)
        c.stroke()
    # rug
    rgba(c, hexc('5a1420'), 0.95)
    ellipse(c, w * 0.5, floor_y + (h - floor_y) * 0.42, w * 0.42, (h - floor_y) * 0.22)
    c.fill()
    rgba(c, PAL['brass'], 0.6)
    c.set_line_width(10)
    ellipse(c, w * 0.5, floor_y + (h - floor_y) * 0.42, w * 0.38, (h - floor_y) * 0.18)
    c.stroke()
    # side table + fringed lamp (practical)
    lx, ly = lamp
    rgba(c, PAL['umber'])
    c.rectangle(lx - 90, floor_y - 260, 180, 18)
    c.fill()
    c.rectangle(lx - 8, floor_y - 250, 16, 250)
    c.fill()
    rgba(c, (0, 0, 0, 0.35))
    ellipse(c, lx, floor_y + 6, 110, 14)
    c.fill()
    rgba(c, PAL['brass_dk'])
    c.rectangle(lx - 6, floor_y - 520, 12, 260)
    c.fill()
    c.set_source(lin_grad(lx - 120, 0, lx + 120, 0, [(0, hexc('b5502a')), (0.5, hexc('ffb85a')), (1, hexc('b5502a'))]))
    c.move_to(lx - 70, floor_y - 640)
    c.line_to(lx + 70, floor_y - 640)
    c.line_to(lx + 125, floor_y - 520)
    c.line_to(lx - 125, floor_y - 520)
    c.close_path()
    c.fill()
    for k in range(26):
        x = lx - 125 + k * 10
        rgba(c, PAL['brass_hi'])
        c.rectangle(x, floor_y - 520, 4, 26)
        c.fill()
    # light: the lamp's pool, the window's glow
    c.set_operator(cairo.OPERATOR_ADD)
    glow(c, lx, floor_y - 560, 620, PAL['lamp'], 0.42)
    glow(c, lx, floor_y - 560, 160, PAL['lamp_hot'], 0.5)
    glow(c, (wx0 + wx1) / 2, wbot - 60, 420, hexc('ff9a5a'), 0.22)
    glow(c, lx, floor_y + 80, 520, PAL['lamp'], 0.16)
    c.set_operator(cairo.OPERATOR_OVER)
    # dark corners
    c.set_source(rad_grad(lx, floor_y - 400, 300, w * 1.0, [(0, (0, 0, 0, 0)), (1, (0.02, 0, 0.01, 0.72))]))
    c.paint()
    return s


def tabletop(w=1300, h=2300, cloth=True):
    """High-angle table insert: dark wood, lace cloth, lamp pool."""
    s = surface(w, h)
    c = ctx(s)
    c.set_source(lin_grad(0, 0, 0, h, [(0, hexc('2a140b')), (1, hexc('140906'))]))
    c.paint()
    for k in range(18):
        y = k * h / 18
        rgba(c, hexc('3c2012'), 0.5)
        c.set_line_width(3)
        c.move_to(0, y)
        c.curve_to(w * 0.3, y + 20, w * 0.6, y - 20, w, y + 10)
        c.stroke()
    if cloth:
        cx, cy = w * 0.5, h * 0.55
        rgba(c, PAL['ivory'], 0.92)
        ellipse(c, cx, cy, w * 0.46, h * 0.3)
        c.fill()
        rgba(c, PAL['parch'], 0.7)
        c.set_line_width(4)
        for k in range(48):
            a = k / 48 * TAU
            ellipse(c, cx + math.cos(a) * w * 0.43, cy + math.sin(a) * h * 0.28, 16, 16)
            c.stroke()
        for r in (0.2, 0.3):
            ellipse(c, cx, cy, w * r, h * r * 0.65)
            c.stroke()
    c.set_operator(cairo.OPERATOR_ADD)
    glow(c, w * 0.62, h * 0.38, 900, PAL['lamp'], 0.35)
    c.set_operator(cairo.OPERATOR_OVER)
    c.set_source(rad_grad(w * 0.55, h * 0.5, 300, w * 1.05, [(0, (0, 0, 0, 0)), (1, (0.02, 0, 0, 0.7))]))
    c.paint()
    return s


def station(w=1300, h=2300):
    """Railway station: iron-and-glass arched shed, gas lamps, clock, platform edge."""
    s = surface(w, h)
    c = ctx(s)
    plat_y = h * 0.66
    # dusk through the shed glass
    c.set_source(lin_grad(0, 0, 0, plat_y, [(0, hexc('20183a')), (0.5, hexc('6a2c4a')), (0.85, hexc('d8784a')),
                                            (1, hexc('f7b46a'))]))
    c.rectangle(0, 0, w, plat_y)
    c.fill()
    # the arched roof ribs
    cx = w * 0.5
    for k, rr in enumerate([1.5, 1.25, 1.02, 0.82]):
        rgba(c, hexc('241018'), 0.95 - k * 0.12)
        c.set_line_width(26 - k * 4)
        c.save()
        c.translate(cx, plat_y - 200)
        c.scale(w * 0.5 * rr, h * 0.42 * rr)
        c.arc(0, 0, 1, math.pi, TAU)
        c.restore()
        c.stroke()
    # glazing bars
    for k in range(-12, 13):
        rgba(c, hexc('241018'), 0.7)
        c.set_line_width(5)
        c.move_to(cx, plat_y - 200)
        a = math.pi + (k + 13) / 26 * math.pi
        c.line_to(cx + math.cos(a) * w * 0.8, plat_y - 200 + math.sin(a) * h * 0.65)
        c.stroke()
    # far wall/buildings silhouette
    rgba(c, hexc('2a1420'))
    c.rectangle(0, plat_y - 260, w, 260)
    c.fill()
    for k in range(10):
        x = 40 + k * 130
        rgba(c, PAL['lamp'], 0.65)
        rrect(c, x, plat_y - 220, 46, 70, 20)
        c.fill()
    # columns
    for x in (w * 0.08, w * 0.92):
        c.set_source(lin_grad(x - 22, 0, x + 22, 0, [(0, hexc('1a0a10')), (0.5, hexc('4a2a2a')), (1, hexc('1a0a10'))]))
        c.rectangle(x - 22, h * 0.12, 44, plat_y - h * 0.12)
        c.fill()
    # the clock hanging from the roof
    kx, ky = w * 0.5, h * 0.26
    rgba(c, hexc('241018'))
    c.rectangle(kx - 6, 0, 12, ky - 90)
    c.fill()
    c.set_source(rad_grad(kx - 20, ky - 20, 4, 96, [(0, PAL['brass_hi']), (1, PAL['brass_dk'])]))
    ellipse(c, kx, ky, 96, 96)
    c.fill()
    rgba(c, PAL['ivory'])
    ellipse(c, kx, ky, 78, 78)
    c.fill()
    rgba(c, PAL['umber'])
    c.set_line_width(5)
    for k in range(12):
        a = k / 12 * TAU
        c.move_to(kx + math.cos(a) * 62, ky + math.sin(a) * 62)
        c.line_to(kx + math.cos(a) * 72, ky + math.sin(a) * 72)
    c.stroke()
    c.set_line_width(7)
    c.move_to(kx, ky)
    c.line_to(kx + 30, ky - 40)
    c.move_to(kx, ky)
    c.line_to(kx - 50, ky + 4)
    c.stroke()
    # platform (receding), edge stripe, track bed below
    c.set_source(lin_grad(0, plat_y, 0, h, [(0, hexc('4a3028')), (1, hexc('1c100c'))]))
    c.rectangle(0, plat_y, w, h - plat_y)
    c.fill()
    for k in range(9):
        y = plat_y + (k + 1) ** 1.6 * 9
        rgba(c, (0, 0, 0, 0.25))
        c.set_line_width(2)
        c.move_to(0, y)
        c.line_to(w, y)
        c.stroke()
    rgba(c, PAL['cream'], 0.75)
    c.rectangle(0, plat_y + 4, w, 10)
    c.fill()
    # gas lamps on posts
    for x in (w * 0.2, w * 0.8):
        rgba(c, hexc('1a0a0a'))
        c.rectangle(x - 8, plat_y - 560, 16, 560)
        c.fill()
        c.set_source(rad_grad(x, plat_y - 590, 4, 40, [(0, PAL['lamp_hot']), (1, PAL['lamp'])]))
        rrect(c, x - 26, plat_y - 640, 52, 72, 10)
        c.fill()
    c.set_operator(cairo.OPERATOR_ADD)
    for x in (w * 0.2, w * 0.8):
        glow(c, x, plat_y - 600, 380, PAL['lamp'], 0.4)
        glow(c, x, plat_y + 40, 300, PAL['lamp'], 0.12)
    glow(c, w * 0.5, plat_y - 250, 700, hexc('ff9a5a'), 0.18)
    c.set_operator(cairo.OPERATOR_OVER)
    c.set_source(rad_grad(w * 0.5, h * 0.45, 400, w * 1.1, [(0, (0, 0, 0, 0)), (1, (0.02, 0, 0.02, 0.6))]))
    c.paint()
    return s


def train(w=1500, h=560, livery=None):
    """Locomotive + carriage in profile, facing left (it leaves to the left). Wheels drawn separately."""
    livery = livery or PAL['wine']
    s = surface(w, h)
    c = ctx(s)
    base = h - 110
    # carriage (right)
    c.set_source(lin_grad(0, 140, 0, base, [(0, shade(livery, 1.15)), (0.5, livery), (1, shade(livery, 0.55))]))
    rrect(c, 720, 150, 760, base - 150, 26)
    c.fill()
    rgba(c, PAL['brass'])
    c.rectangle(720, 330, 760, 14)
    c.fill()
    for k in range(5):
        x = 760 + k * 140
        rgba(c, PAL['lamp'], 0.95)
        rrect(c, x, 190, 96, 120, 14)
        c.fill()
        rgba(c, PAL['brass_dk'])
        c.set_line_width(6)
        rrect(c, x, 190, 96, 120, 14)
        c.stroke()
    rgba(c, shade(livery, 0.45))
    c.rectangle(1080, 190, 70, base - 200)
    c.fill()
    # roof
    rgba(c, hexc('2a1418'))
    c.move_to(705, 156)
    c.curve_to(760, 110, 1440, 110, 1495, 156)
    c.close_path()
    c.fill()
    # locomotive (left): boiler, cab, chimney, dome
    c.set_source(lin_grad(0, 200, 0, base, [(0, hexc('3a2a2a')), (0.4, hexc('1e1414')), (1, hexc('0e0808'))]))
    rrect(c, 60, 250, 560, base - 250, 40)
    c.fill()
    c.set_source(lin_grad(0, 120, 0, base, [(0, shade(livery, 1.2)), (1, shade(livery, 0.5))]))
    c.rectangle(470, 130, 210, base - 130)
    c.fill()
    rgba(c, PAL['lamp'], 0.9)
    rrect(c, 510, 170, 120, 110, 12)
    c.fill()
    rgba(c, hexc('1a1010'))
    c.rectangle(455, 112, 240, 26)
    c.fill()
    for x, wd, ht in [(130, 54, 150), (300, 76, 80)]:
        c.set_source(lin_grad(x, 0, x + wd, 0, [(0, PAL['brass_dk']), (0.5, PAL['brass_hi']), (1, PAL['brass_dk'])]))
        c.rectangle(x, 250 - ht, wd, ht)
        c.fill()
    c.set_source(lin_grad(120, 0, 196, 0, [(0, PAL['brass_dk']), (0.5, PAL['brass_hi']), (1, PAL['brass_dk'])]))
    c.rectangle(118, 96, 80, 22)
    c.fill()
    # brass bands on the boiler
    for x in (200, 330, 440):
        rgba(c, PAL['brass'])
        c.rectangle(x, 250, 12, base - 250)
        c.fill()
    # headlamp and buffer beam
    c.set_source(rad_grad(66, 300, 3, 30, [(0, PAL['lamp_hot']), (1, PAL['lamp'])]))
    ellipse(c, 70, 300, 26, 26)
    c.fill()
    rgba(c, PAL['wine'])
    c.rectangle(20, base - 70, 80, 50)
    c.fill()
    # chassis under everything
    rgba(c, hexc('0d0707'))
    c.rectangle(40, base - 10, 1440, 40)
    c.fill()
    return s


def wheel(r=70):
    w = h = int(r * 2.3)
    cx = cy = w / 2
    s = surface(w, h)
    c = ctx(s)
    rgba(c, hexc('120a0a'))
    ellipse(c, cx, cy, r, r)
    c.fill()
    rgba(c, PAL['wine'])
    ellipse(c, cx, cy, r * 0.82, r * 0.82)
    c.fill()
    rgba(c, hexc('120a0a'))
    c.set_line_width(r * 0.09)
    for k in range(10):
        a = k / 10 * TAU
        c.move_to(cx, cy)
        c.line_to(cx + math.cos(a) * r * 0.82, cy + math.sin(a) * r * 0.82)
    c.stroke()
    rgba(c, PAL['brass_hi'])
    ellipse(c, cx, cy, r * 0.16, r * 0.16)
    c.fill()
    return s, (cx, cy)


def steam_puff(r=140, seed=0):
    w = h = int(r * 2.6)
    s = surface(w, h)
    c = ctx(s)
    for k in range(9):
        a = rnd(seed, k) * TAU
        d = r * 0.45 * rnd(seed + 5, k)
        rr = r * (0.42 + 0.3 * rnd(seed + 9, k))
        x, y = w / 2 + math.cos(a) * d, h / 2 + math.sin(a) * d
        c.set_source(rad_grad(x - rr * 0.3, y - rr * 0.3, rr * 0.1, rr, [(0, (1, 0.95, 0.88, 0.95)),
                                                                         (0.7, (0.85, 0.78, 0.74, 0.85)),
                                                                         (1, (0.7, 0.62, 0.62, 0.0))]))
        ellipse(c, x, y, rr, rr)
        c.fill()
    return s, (w / 2, h / 2)


def season_flat(kind, w=1300, h=2300):
    """Painted backcloths for the skipped year: spring, summer, autumn, winter."""
    s = surface(w, h)
    c = ctx(s)
    sky = {'spring': [hexc('f4c9c3'), hexc('d98a95'), hexc('8a4a6a')],
           'summer': [hexc('ffe1a0'), hexc('f0a65a'), hexc('a04a3a')],
           'autumn': [hexc('f0b070'), hexc('b0502e'), hexc('4a1a1e')],
           'winter': [hexc('dfe3ea'), hexc('8f98b8'), hexc('3a3a5a')]}[kind]
    hor = h * 0.62
    c.set_source(lin_grad(0, 0, 0, hor, [(0, sky[2]), (0.6, sky[1]), (1, sky[0])]))
    c.rectangle(0, 0, w, hor)
    c.fill()
    # hills
    for k, col in enumerate([shade(sky[2], 0.9), shade(sky[2], 0.7)]):
        rgba(c, col)
        c.move_to(0, h)
        pts = [(x, hor - 120 + k * 90 - 80 * math.sin(x / w * 3.1 + k * 1.7)) for x in np.linspace(0, w, 30)]
        for p in pts:
            c.line_to(*p)
        c.line_to(w, h)
        c.close_path()
        c.fill()
    # the tree (same tree every season)
    tx, ty = w * 0.5, hor + 60
    rgba(c, hexc('2a140e'))
    c.move_to(tx - 30, ty)
    c.curve_to(tx - 20, ty - 200, tx - 10, ty - 380, tx - 4, ty - 520)
    c.line_to(tx + 10, ty - 520)
    c.curve_to(tx + 16, ty - 380, tx + 30, ty - 200, tx + 36, ty)
    c.close_path()
    c.fill()
    c.set_line_width(14)
    for a, L in [(-2.2, 260), (-0.9, 280), (-1.6, 300), (-2.6, 200), (-0.5, 220)]:
        c.move_to(tx, ty - 380)
        c.line_to(tx + math.cos(a) * L, ty - 380 + math.sin(a) * L)
    c.stroke()
    leaf = {'spring': (hexc('f7c6d4'), 0.95), 'summer': (hexc('5a7a3a'), 1.0), 'autumn': (hexc('d0602a'), 0.9),
            'winter': (hexc('f4f4f8'), 0.55)}[kind]
    rng = np.random.default_rng({'spring': 1, 'summer': 2, 'autumn': 3, 'winter': 4}[kind])
    for k in range(70 if kind != 'winter' else 26):
        a = rng.uniform(math.pi, TAU)
        d = rng.uniform(0, 330)
        x, y = tx + math.cos(a) * d * 1.1, ty - 520 + math.sin(a) * d * 0.7 + 60
        rgba(c, shade(leaf[0], rng.uniform(0.8, 1.1)), leaf[1])
        ellipse(c, x, y, rng.uniform(40, 90), rng.uniform(30, 70))
        c.fill()
    if kind == 'winter':
        rgba(c, (0.95, 0.96, 1.0, 1))
        c.move_to(0, h)
        for x in np.linspace(0, w, 30):
            c.line_to(x, hor + 40 - 30 * math.sin(x / 200))
        c.line_to(w, h)
        c.close_path()
        c.fill()
    if kind == 'autumn':
        for k in range(40):
            rgba(c, hexc('c0502a'), 0.9)
            ellipse(c, rng.uniform(0, w), rng.uniform(hor + 40, h), 14, 8)
            c.fill()
    # sun / moon
    sx, sy = {'spring': (w * 0.25, h * 0.2), 'summer': (w * 0.75, h * 0.16), 'autumn': (w * 0.2, h * 0.35),
              'winter': (w * 0.78, h * 0.22)}[kind]
    c.set_operator(cairo.OPERATOR_ADD)
    glow(c, sx, sy, 300, mix(sky[0], (1, 1, 1, 1), 0.4), 0.55)
    c.set_operator(cairo.OPERATOR_OVER)
    rgba(c, mix(sky[0], (1, 1, 1, 1), 0.6))
    ellipse(c, sx, sy, 70, 70)
    c.fill()
    # batten at the top (it's a flown cloth)
    rgba(c, PAL['umber'])
    c.rectangle(0, 0, w, 30)
    c.fill()
    return s


def stage_floor(w=1300, h=900):
    s = surface(w, h)
    c = ctx(s)
    c.set_source(lin_grad(0, 0, 0, h, [(0, hexc('3a2216')), (1, hexc('140a06'))]))
    c.paint()
    vx, vy = w * 0.5, -h * 1.2
    for k in range(-18, 19):
        xb = vx + k * 90
        xt = vx + (xb - vx) * (0 - vy) / (h - vy)
        rgba(c, (0.08, 0.04, 0.02, 1), 0.6)
        c.set_line_width(3)
        c.move_to(xt, 0)
        c.line_to(xb, h)
        c.stroke()
    return s


def staircase(w=1300, h=2300):
    s = surface(w, h)
    c = ctx(s)
    _wall_damask(c, 0, 0, w, h, hexc('2e0c14'), hexc('48121e'), step=140)
    # landing window light
    c.set_source(lin_grad(0, h * 0.1, 0, h * 0.4, [(0, hexc('f7c07a')), (1, hexc('c46a3a'))]))
    rrect(c, w * 0.6, h * 0.08, 300, 460, 150)
    c.fill()
    # stairs descending from top-right to bottom-left
    n = 12
    x0, y0 = w * 0.95, h * 0.38
    dx, dy = -w * 0.065, h * 0.042
    pts = [(x0 + 200, y0)]
    for k in range(n):
        xa, ya = x0 + dx * k, y0 + dy * k
        pts += [(xa, ya), (xa, ya + dy)]
    pts += [(x0 + dx * n - 300, y0 + dy * n), (x0 + dx * n - 300, h), (x0 + 200, h)]
    c.set_source(lin_grad(0, y0, 0, h, [(0, hexc('5a3020')), (1, hexc('1e0e08'))]))
    poly(c, pts)
    c.fill()
    for k in range(n):
        xa, ya = x0 + dx * k, y0 + dy * k
        rgba(c, PAL['brass'], 0.8)
        c.rectangle(xa + dx, ya + dy - 4, -dx + 200, 6)
        c.fill()
    # stringer + banister
    rgba(c, hexc('2a140c'))
    c.set_line_width(26)
    c.move_to(x0 + 200, y0 + 120)
    c.line_to(x0 + dx * n - 300, y0 + dy * n + 140)
    c.stroke()
    c.set_line_width(14)
    c.move_to(x0 + 100, y0 - 260)
    c.line_to(x0 + dx * n - 100, y0 + dy * n - 240)
    c.stroke()
    for k in range(0, n, 1):
        xa, ya = x0 + dx * k, y0 + dy * k
        c.set_line_width(7)
        c.move_to(xa + dx * 0.5, ya + dy - 4)
        c.line_to(xa + dx * 0.5, ya + dy - 250)
        c.stroke()
    c.set_operator(cairo.OPERATOR_ADD)
    glow(c, w * 0.72, h * 0.25, 700, PAL['lamp'], 0.3)
    c.set_operator(cairo.OPERATOR_OVER)
    c.set_source(rad_grad(w * 0.6, h * 0.35, 300, w * 1.1, [(0, (0, 0, 0, 0)), (1, (0.02, 0, 0, 0.7))]))
    c.paint()
    return s


def dressing_room(w=1300, h=2300):
    """A dressing-room mirror ringed with bulbs. The glass is left dark: the reflection is composited live."""
    s = surface(w, h)
    c = ctx(s)
    _wall_damask(c, 0, 0, w, h, hexc('2a0a12'), hexc('3e101a'), step=120)
    mx0, my0, mx1, my1 = w * 0.16, h * 0.14, w * 0.84, h * 0.6
    c.set_source(lin_grad(mx0, 0, mx1, 0, [(0, PAL['brass_dk']), (0.3, PAL['brass_hi']), (0.6, PAL['brass']),
                                           (1, PAL['brass_dk'])]))
    rrect(c, mx0 - 70, my0 - 70, mx1 - mx0 + 140, my1 - my0 + 140, 40)
    c.fill()
    # glass (dark, slightly reflective)
    c.set_source(lin_grad(mx0, my0, mx1, my1, [(0, hexc('2a2228')), (0.5, hexc('1a1418')), (1, hexc('2a2026'))]))
    rrect(c, mx0, my0, mx1 - mx0, my1 - my0, 18)
    c.fill()
    # bulbs around the frame
    pos = []
    for k in range(6):
        pos.append((mx0 - 36, my0 + k * (my1 - my0) / 5))
        pos.append((mx1 + 36, my0 + k * (my1 - my0) / 5))
    for k in range(1, 6):
        pos.append((mx0 + k * (mx1 - mx0) / 6, my0 - 36))
    for x, y in pos:
        c.set_source(rad_grad(x - 4, y - 4, 2, 24, [(0, PAL['lamp_hot']), (0.6, PAL['lamp']), (1, hexc('c07a3a'))]))
        ellipse(c, x, y, 22, 22)
        c.fill()
    # dressing table
    ty = my1 + 120
    c.set_source(lin_grad(0, ty, 0, ty + 60, [(0, PAL['walnut']), (1, PAL['umber'])]))
    c.rectangle(0, ty, w, 60)
    c.fill()
    c.set_source(lin_grad(0, ty + 60, 0, h, [(0, PAL['umber']), (1, hexc('0e0604'))]))
    c.rectangle(0, ty + 60, w, h - ty - 60)
    c.fill()
    # props on the table: powder jar, lipstick, perfume bottle
    rgba(c, PAL['rose'])
    ellipse(c, w * 0.25, ty - 10, 60, 22)
    c.fill()
    rgba(c, PAL['cream'])
    rrect(c, w * 0.2, ty - 60, 100, 50, 14)
    c.fill()
    c.set_source(lin_grad(w * 0.7, 0, w * 0.76, 0, [(0, PAL['brass_dk']), (0.5, PAL['brass_hi']), (1, PAL['brass_dk'])]))
    c.rectangle(w * 0.7, ty - 70, 26, 70)
    c.fill()
    rgba(c, PAL['wine_hi'])
    rrect(c, w * 0.702, ty - 100, 22, 36, 9)
    c.fill()
    rgba(c, hexc('a06a8a'), 0.85)
    blob(c, [(w * 0.56, ty), (w * 0.53, ty - 80), (w * 0.56, ty - 130), (w * 0.6, ty - 80), (w * 0.58, ty)])
    c.fill()
    c.set_operator(cairo.OPERATOR_ADD)
    for x, y in pos:
        glow(c, x, y, 90, PAL['lamp'], 0.35)
    glow(c, w * 0.5, ty - 40, 700, PAL['lamp'], 0.2)
    c.set_operator(cairo.OPERATOR_OVER)
    return s, (mx0, my0, mx1, my1)


def roof_night(w=1300, h=2300):
    """The theatre roof at night: moon, clouds, city, the dome, parapet with a brass rail."""
    s = surface(w, h)
    c = ctx(s)
    c.set_source(lin_grad(0, 0, 0, h * 0.7, [(0, hexc('0c0f24')), (0.5, PAL['night']), (0.85, PAL['night_mid']),
                                             (1, hexc('5a3a5a'))]))
    c.paint()
    rng = np.random.default_rng(11)
    for k in range(160):
        x, y = rng.uniform(0, w), rng.uniform(0, h * 0.45)
        rgba(c, (1, 0.97, 0.9, 1), rng.uniform(0.3, 0.9))
        r = rng.uniform(1, 2.6)
        ellipse(c, x, y, r, r)
        c.fill()
    mx, my = w * 0.7, h * 0.2
    c.set_operator(cairo.OPERATOR_ADD)
    glow(c, mx, my, 420, hexc('9ab0e0'), 0.35)
    c.set_operator(cairo.OPERATOR_OVER)
    c.set_source(rad_grad(mx - 30, my - 30, 10, 110, [(0, (1, 0.98, 0.92, 1)), (1, PAL['moon'])]))
    ellipse(c, mx, my, 110, 110)
    c.fill()
    rgba(c, hexc('d8ccb0'), 0.6)
    for dx, dy, r in [(-30, -20, 18), (25, 30, 24), (40, -40, 12)]:
        ellipse(c, mx + dx, my + dy, r, r)
        c.fill()
    # clouds
    for k in range(5):
        y = h * (0.1 + 0.07 * k)
        rgba(c, hexc('2a3060'), 0.55)
        for j in range(6):
            ellipse(c, w * (0.1 + 0.18 * j) + 80 * math.sin(k + j), y + 20 * math.cos(j * 2 + k), 160, 34)
            c.fill()
    # city skyline with lit windows
    base = h * 0.6
    x = 0
    k = 0
    while x < w:
        bw = rng.uniform(70, 160)
        bh = rng.uniform(140, 420)
        rgba(c, hexc('120c1e'))
        c.rectangle(x, base - bh, bw, bh + 10)
        c.fill()
        for yy in np.arange(base - bh + 20, base - 10, 34):
            for xx in np.arange(x + 12, x + bw - 16, 26):
                if rng.random() < 0.35:
                    rgba(c, PAL['lamp'], rng.uniform(0.5, 0.95))
                    c.rectangle(xx, yy, 10, 16)
                    c.fill()
        x += bw + rng.uniform(4, 20)
        k += 1
    # the theatre's dome and the marquee star (no lettering)
    dx = w * 0.24
    c.set_source(rad_grad(dx - 40, base - 380, 20, 230, [(0, PAL['brass_hi']), (0.6, PAL['brass']), (1, PAL['brass_dk'])]))
    c.save()
    c.translate(dx, base - 260)
    c.scale(220, 180)
    c.arc(0, 0, 1, math.pi, TAU)
    c.restore()
    c.close_path()
    c.fill()
    rgba(c, hexc('241426'))
    c.rectangle(dx - 240, base - 262, 480, 262)
    c.fill()
    for j in range(9):
        a = math.pi + (j + 0.5) / 9 * math.pi
        rgba(c, PAL['lamp_hot'])
        ellipse(c, dx + math.cos(a) * 200, base - 262 + math.sin(a) * 162, 7, 7)
        c.fill()
    rgba(c, PAL['brass_hi'])
    poly(c, [(dx + 20 * math.cos(a), base - 470 + 20 * math.sin(a)) if i % 2 == 0 else
             (dx + 8 * math.cos(a), base - 470 + 8 * math.sin(a))
             for i, a in enumerate(np.linspace(-math.pi / 2, 1.5 * math.pi, 11)[:-1])])
    c.fill()
    # the roof deck and the parapet (front edge) with a brass rail
    c.set_source(lin_grad(0, base, 0, h, [(0, hexc('2a2030')), (1, hexc('0e0a12'))]))
    c.rectangle(0, base, w, h - base)
    c.fill()
    py = h * 0.72
    c.set_source(lin_grad(0, py, 0, py + 140, [(0, hexc('6a5a6a')), (1, hexc('2a2030'))]))
    c.rectangle(0, py, w, 140)
    c.fill()
    for k in range(14):
        rgba(c, hexc('1a1420'), 0.6)
        c.set_line_width(3)
        c.move_to(k * w / 13, py)
        c.line_to(k * w / 13, py + 140)
        c.stroke()
    rgba(c, PAL['brass'])
    c.rectangle(0, py - 120, w, 12)
    c.fill()
    for k in range(10):
        c.rectangle(40 + k * w / 9.5, py - 120, 8, 120)
        c.fill()
    # chimney pots
    for x in (w * 0.08, w * 0.9):
        rgba(c, hexc('3a2a30'))
        c.rectangle(x - 40, base - 120, 80, 130)
        c.fill()
        rgba(c, hexc('5a2a2a'))
        c.rectangle(x - 30, base - 150, 24, 34)
        c.rectangle(x + 6, base - 160, 24, 44)
        c.fill()
    # string lights across the roof
    for k in range(18):
        u = k / 17
        x = u * w
        y = base - 280 + 90 * math.sin(u * math.pi)
        rgba(c, PAL['lamp_hot'])
        ellipse(c, x, y, 6, 6)
        c.fill()
    c.set_operator(cairo.OPERATOR_ADD)
    for k in range(18):
        u = k / 17
        glow(c, u * w, base - 280 + 90 * math.sin(u * math.pi), 50, PAL['lamp'], 0.4)
    glow(c, dx, base - 300, 500, PAL['lamp'], 0.18)
    c.set_operator(cairo.OPERATOR_OVER)
    return s


def side_table_candle(w=1300, h=2300):
    """For 'a fire': a side table by a heavy drape, a candlestick (flame drawn live)."""
    s = surface(w, h)
    c = ctx(s)
    _wall_damask(c, 0, 0, w, h, hexc('2a0c12'), hexc('40121c'), step=130)
    # drape on the right
    for k in range(7):
        x0 = w * 0.6 + k * 75
        c.set_source(lin_grad(x0, 0, x0 + 75, 0, [(0, PAL['wine_black']), (0.5, PAL['wine_hi']), (1, PAL['wine_black'])]))
        c.rectangle(x0, 0, 76, h)
        c.fill()
    # table
    ty = h * 0.62
    c.set_source(lin_grad(0, ty, 0, ty + 40, [(0, PAL['walnut']), (1, PAL['umber'])]))
    c.rectangle(w * 0.1, ty, w * 0.6, 40)
    c.fill()
    rgba(c, PAL['umber'])
    c.rectangle(w * 0.14, ty + 40, 30, h - ty)
    c.rectangle(w * 0.62, ty + 40, 30, h - ty)
    c.fill()
    c.set_source(lin_grad(0, ty + 40, 0, h, [(0, (0, 0, 0, 0.0)), (1, (0, 0, 0, 0.7))]))
    c.rectangle(0, ty + 40, w, h)
    c.fill()
    return s


def candlestick(h=520):
    w = int(h * 0.6)
    s = surface(w, h)
    c = ctx(s)
    cx = w / 2
    c.set_source(lin_grad(cx - 90, 0, cx + 90, 0, [(0, PAL['brass_dk']), (0.4, PAL['brass_hi']), (1, PAL['brass_dk'])]))
    ellipse(c, cx, h - 30, 110, 26)
    c.fill()
    c.rectangle(cx - 16, h * 0.45, 32, h * 0.52)
    c.fill()
    ellipse(c, cx, h * 0.45, 50, 14)
    c.fill()
    c.set_source(lin_grad(cx - 22, 0, cx + 22, 0, [(0, hexc('d8c8a8')), (0.5, hexc('fff4dc')), (1, hexc('c8b498'))]))
    c.rectangle(cx - 22, h * 0.08, 44, h * 0.37)
    c.fill()
    rgba(c, (0.1, 0.06, 0.05, 1))
    c.rectangle(cx - 2, h * 0.04, 4, h * 0.05)
    c.fill()
    return s, (cx, h * 0.04)                 # pivot: the wick


def flame(h=120, seed=0, k=0):
    w = int(h * 0.7)
    s = surface(w, h)
    c = ctx(s)
    cx = w / 2
    lean = (rnd(seed, k) - 0.5) * 14
    c.set_source(rad_grad(cx, h * 0.75, 2, h * 0.7, [(0, (1, 0.98, 0.85, 1)), (0.35, (1, 0.8, 0.35, 0.95)),
                                                     (0.8, (0.9, 0.35, 0.1, 0.6)), (1, (0.6, 0.1, 0.05, 0))]))
    c.move_to(cx, h * 0.98)
    c.curve_to(cx - w * 0.42, h * 0.85, cx - w * 0.2, h * 0.4, cx + lean, h * 0.02)
    c.curve_to(cx + w * 0.25, h * 0.4, cx + w * 0.42, h * 0.85, cx, h * 0.98)
    c.fill()
    rgba(c, (0.35, 0.4, 0.9, 0.5))
    ellipse(c, cx, h * 0.9, w * 0.12, h * 0.06)
    c.fill()
    return s, (cx, h * 0.97)


def telephone(S=1.0):
    """Candlestick telephone (base + stem + mouthpiece) and its receiver (separate)."""
    W_, H_ = int(260 * S), int(620 * S)
    s = surface(W_, H_)
    c = ctx(s)
    c.scale(S, S)
    cx = 130
    c.set_source(lin_grad(40, 0, 220, 0, [(0, hexc('140c0c')), (0.5, hexc('3a2a2a')), (1, hexc('140c0c'))]))
    ellipse(c, cx, 590, 110, 26)
    c.fill()
    c.move_to(cx - 26, 590)
    c.curve_to(cx - 30, 500, cx - 14, 300, cx - 14, 160)
    c.line_to(cx + 14, 160)
    c.curve_to(cx + 14, 300, cx + 30, 500, cx + 26, 590)
    c.close_path()
    c.fill()
    # mouthpiece
    c.set_source(lin_grad(cx - 50, 0, cx + 50, 0, [(0, hexc('140c0c')), (0.5, hexc('4a3a3a')), (1, hexc('140c0c'))]))
    ellipse(c, cx + 20, 120, 50, 58)
    c.fill()
    rgba(c, PAL['brass'])
    c.set_line_width(6)
    ellipse(c, cx + 34, 120, 30, 40)
    c.stroke()
    # hook
    rgba(c, PAL['brass_hi'])
    c.set_line_width(8)
    c.move_to(cx - 14, 230)
    c.line_to(cx - 64, 220)
    c.line_to(cx - 70, 200)
    c.stroke()
    # bell-ring glint
    rgba(c, PAL['brass_hi'])
    c.rectangle(cx - 16, 400, 32, 10)
    c.fill()
    return s, (cx * S, 590 * S)


def receiver(S=1.0):
    W_, H_ = int(90 * S), int(230 * S)
    s = surface(W_, H_)
    c = ctx(s)
    c.scale(S, S)
    c.set_source(lin_grad(20, 0, 70, 0, [(0, hexc('140c0c')), (0.5, hexc('4a3a3a')), (1, hexc('140c0c'))]))
    rrect(c, 32, 40, 26, 160, 12)
    c.fill()
    ellipse(c, 45, 40, 36, 30)
    c.fill()
    rgba(c, PAL['brass'])
    c.rectangle(32, 120, 26, 8)
    c.fill()
    return s, (45 * S, 160 * S)


def teacup(S=1.0):
    """Cup + saucer in 3/4 high angle. Liquid drawn live."""
    W_, H_ = int(300 * S), int(240 * S)
    s = surface(W_, H_)
    c = ctx(s)
    c.scale(S, S)
    cx = 150
    rgba(c, (0, 0, 0, 0.3))
    ellipse(c, cx, 200, 140, 34)
    c.fill()
    c.set_source(lin_grad(20, 0, 280, 0, [(0, PAL['cream']), (0.5, (1, 0.98, 0.94, 1)), (1, PAL['parch'])]))
    ellipse(c, cx, 190, 132, 30)
    c.fill()
    rgba(c, PAL['brass'])
    c.set_line_width(4)
    ellipse(c, cx, 190, 118, 25)
    c.stroke()
    # cup body
    c.set_source(lin_grad(60, 0, 240, 0, [(0, PAL['parch']), (0.4, (1, 0.98, 0.94, 1)), (1, PAL['cream'])]))
    c.move_to(60, 70)
    c.curve_to(62, 150, 100, 190, cx, 190)
    c.curve_to(200, 190, 238, 150, 240, 70)
    c.close_path()
    c.fill()
    # handle
    rgba(c, PAL['cream'])
    c.set_line_width(14)
    c.arc(250, 110, 30, -1.2, 1.4)
    c.stroke()
    # rim + inside
    rgba(c, (1, 0.98, 0.94, 1))
    ellipse(c, cx, 70, 90, 22)
    c.fill()
    rgba(c, PAL['wine_hi'])
    c.set_line_width(5)
    ellipse(c, cx, 70, 90, 22)
    c.stroke()
    rgba(c, PAL['wine'], 0.8)
    c.set_line_width(6)
    c.move_to(70, 110)
    c.curve_to(110, 130, 190, 130, 232, 110)
    c.stroke()
    return s, (cx * S, 190 * S)


def cake(S=1.0, candles=17):
    W_, H_ = int(620 * S), int(520 * S)
    s = surface(W_, H_)
    c = ctx(s)
    c.scale(S, S)
    cx = 310
    rgba(c, (0, 0, 0, 0.35))
    ellipse(c, cx, 470, 290, 46)
    c.fill()
    c.set_source(lin_grad(0, 0, 620, 0, [(0, PAL['brass_dk']), (0.5, PAL['brass_hi']), (1, PAL['brass_dk'])]))
    ellipse(c, cx, 450, 280, 50)
    c.fill()
    # two tiers
    for (y0, y1, rx, ry) in [(300, 430, 230, 48), (190, 300, 160, 34)]:
        c.set_source(lin_grad(cx - rx, 0, cx + rx, 0, [(0, hexc('c79a92')), (0.5, hexc('f7dcd2')), (1, hexc('b98480'))]))
        c.rectangle(cx - rx, y0, 2 * rx, y1 - y0)
        c.fill()
        ellipse(c, cx, y1, rx, ry)
        c.fill()
        rgba(c, hexc('fbe8de'))
        ellipse(c, cx, y0, rx, ry)
        c.fill()
        rgba(c, PAL['wine'])
        for k in range(14):
            a = k / 14 * math.pi
            ellipse(c, cx + math.cos(a) * rx * 0.98, y0 + math.sin(a) * ry + 14, 10, 8)
            c.fill()
    return s, (cx * S, 190 * S)


def tally_marks(n, w=330, h=520, seed=3):
    """Lipstick tallies (bundles of five), written down the mirror like a receipt."""
    s = surface(w, h)
    c = ctx(s)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    rng = np.random.default_rng(seed)
    per_row = 2
    for i in range(n):
        g, k = divmod(i, 5)
        row, col = divmod(g, per_row)
        x0 = 24 + col * 150
        y0 = 26 + row * 118
        rgba(c, (0.78, 0.13, 0.2, 1), 0.95)
        c.set_line_width(13)
        if k < 4:
            x = x0 + k * 22 + rng.uniform(-3, 3)
            c.move_to(x, y0 + rng.uniform(-4, 4))
            c.line_to(x + rng.uniform(-6, 6), y0 + 86 + rng.uniform(-4, 4))
        else:
            c.move_to(x0 - 10, y0 + 70)
            c.line_to(x0 + 86, y0 + 14)
        c.stroke()
    return s


def hand_reach(S=1.0, dress=None, grip=0.0, sleeve=True):
    """A big hand + forearm for inserts (the catch, the slam). Points right; grip 0 open .. 1 closed."""
    dress = dress or PAL['wine']
    W_, H_ = int(620 * S), int(300 * S)
    s = surface(W_, H_)
    c = ctx(s)
    c.scale(S, S)
    if sleeve:
        c.set_source(lin_grad(0, 80, 0, 230, [(0, shade(dress, 1.15)), (1, shade(dress, 0.55))]))
        c.move_to(0, 70)
        c.curve_to(150, 80, 260, 100, 330, 116)
        c.line_to(330, 206)
        c.curve_to(250, 214, 140, 230, 0, 240)
        c.close_path()
        c.fill()
        rgba(c, PAL['ivory'])
        c.rectangle(318, 112, 20, 98)
        c.fill()
    c.set_source(lin_grad(0, 110, 0, 220, [(0, PAL['skin']), (1, PAL['skin_sh'])]))
    c.move_to(336, 124)
    c.curve_to(380, 120, 420, 118, 450, 124)
    # fingers: open (extended) to closed (curled)
    fx = 450 + 110 * (1 - grip)
    c.curve_to(fx, 126, fx + 20, 150, fx, 168 + 10 * grip)
    c.curve_to(fx - 60 * grip, 200, 450, 208, 420, 206)
    c.curve_to(390, 204, 360, 204, 336, 202)
    c.close_path()
    c.fill()
    # thumb
    rgba(c, PAL['skin'])
    blob(c, [(420, 128), (470 - 20 * grip, 96 + 30 * grip), (490 - 30 * grip, 110 + 30 * grip), (450, 140)])
    c.fill()
    rgba(c, PAL['skin_sh'])
    c.set_line_width(2.5)
    for k in range(3):
        y = 140 + k * 18
        c.move_to(fx - 60, y)
        c.curve_to(fx - 20, y + 2, fx, y + 6 + grip * 10, fx - 10 * grip, y + 14)
        c.stroke()
    return s, (0, 155 * S)
