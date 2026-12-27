"""The 29 shots of Episode 1, each a pure function of time (local t, global T), drawn inside the proscenium.
Times come from build/timeline.json (the narration's word times)."""
import json
import math

import cairocffi as cairo
import numpy as np

from core import (ARCH_X0, ARCH_X1, ARCH_APEX, STAGE_LIP, ASSETS, BUILD, FONTS, H, PAL, W, arch_path, blit, clamp,
                  ease_in, ease_in_out, ease_out, back_out, ellipse, from_numpy, hexc, keys, lerp, lin_grad, load_png,
                  mix, rad_grad, ramp, rgba, rnd, rrect, shade, smooth, text_sprite, text_width, vnoise, flicker)

SC = (540.0, 892.0)                      # centre of the stage opening
TAU = 2 * math.pi
IDX = json.load(open(ASSETS / 'index.json'))
TL = json.load(open(BUILD / 'timeline.json'))


def A(name):
    return load_png(ASSETS / f'{name}.png'), IDX[name]


def put(c, name, x, y, s=1.0, rot=0.0, alpha=1.0, anchor=None, flip=False, op=None):
    surf, m = A(name)
    k = m.get('scale', 1.0)
    if anchor is None:
        anchor = m.get('pivot', (m['w'] / 2, m['h'] / 2))
    elif anchor == 'center':
        anchor = (m['w'] / 2, m['h'] / 2)
    elif anchor == 'tl':
        anchor = (0, 0)
    blit(c, surf, x, y, scale=s / k, rot=rot, ax=anchor[0], ay=anchor[1], alpha=alpha, flip=flip, op=op)


def plate(c, name, alpha=1.0):
    put(c, name, 0, 0, 1.0, anchor='tl', alpha=alpha)


class cam:
    """with cam(c, zoom, cx, cy): draw in set coordinates; (cx, cy) lands on the stage centre."""

    def __init__(self, c, z, cx, cy, rot=0.0, shake=(0, 0)):
        self.c, self.z, self.cx, self.cy, self.rot, self.shake = c, z, cx, cy, rot, shake

    def __enter__(self):
        c = self.c
        c.save()
        c.translate(SC[0] + self.shake[0], SC[1] + self.shake[1])
        if self.rot:
            c.rotate(self.rot)
        c.scale(self.z, self.z)
        c.translate(-self.cx, -self.cy)
        return c

    def __exit__(self, *a):
        self.c.restore()


def add_glow(c, x, y, r, col, a):
    c.save()
    c.set_operator(cairo.OPERATOR_ADD)
    g = rad_grad(x, y, 0, r, [(0, (col[0], col[1], col[2], a)), (0.3, (col[0], col[1], col[2], a * 0.4)),
                              (1, (col[0], col[1], col[2], 0))])
    c.set_source(g)
    c.arc(x, y, r, 0, TAU)
    c.fill()
    c.restore()


def wash(c, col, a, op=cairo.OPERATOR_OVER):
    c.save()
    c.set_operator(op)
    c.set_source_rgba(col[0], col[1], col[2], a)
    c.paint()
    c.restore()


def bokeh(c, seed, n, col, t=0.0, rmin=30, rmax=90, a=0.18):
    c.save()
    c.set_operator(cairo.OPERATOR_ADD)
    for i in range(n):
        x = ARCH_X0 + (ARCH_X1 - ARCH_X0) * rnd(seed, i) + 18 * math.sin(t * 0.4 + i)
        y = ARCH_APEX + (STAGE_LIP - ARCH_APEX) * rnd(seed + 3, i) + 10 * math.cos(t * 0.3 + i)
        r = rmin + (rmax - rmin) * rnd(seed + 7, i)
        aa = a * (0.5 + 0.5 * rnd(seed + 11, i)) * flicker(t, seed + i, 0.15)
        c.set_source(rad_grad(x, y, r * 0.6, r, [(0, (col[0], col[1], col[2], aa)), (1, (col[0], col[1], col[2], 0))]))
        c.arc(x, y, r, 0, TAU)
        c.fill()
    c.restore()


def dark_bg(c, col=None, light=None):
    col = col or PAL['wine_black']
    c.save()
    c.set_source(lin_grad(0, 0, 0, H, [(0, shade(col, 0.6)), (0.5, col), (1, shade(col, 0.5))]))
    c.paint()
    if light:
        x, y, r, lc, a = light
        add_glow(c, x, y, r, lc, a)
    c.restore()


# ------------------------------------------------------------------------------------------------ puppets
J = {'waist': (0, -330), 'neck': (0, -470), 'shN': (-2, -452), 'shF': (6, -456), 'hipN': (8, -122), 'hipF': (-8, -122)}
PUP = 1.7                                # px per body unit the pieces were painted at
D = math.radians


def _figure(c, who, x, y, k, p, right=True):
    head = p.get('headspr', {'bea': 'shead_bea17', 'sis': 'shead_sis17'}[who])
    body = 'body_' + who
    c.save()
    c.translate(x, y + p.get('dy', 0))
    c.scale(k * (1 if right else -1), k)
    c.rotate(D(p.get('rot', 0)))
    s = 1 / PUP
    for leg, hip, ang in (('leg_f', 'hipF', p.get('legF', 0)), ('leg_n', 'hipN', p.get('legN', 0))):
        put(c, leg, J[hip][0], J[hip][1], s, D(ang))
    c.save()
    wx, wy = J['waist']
    c.translate(wx, wy)
    c.rotate(D(p.get('lean', 0)))
    c.translate(-wx, -wy)
    put(c, f'arm_{who}_f', J['shF'][0], J['shF'][1], s, D(p.get('armF', 4)))
    put(c, body, wx, wy, s)
    put(c, head, J['neck'][0], J['neck'][1], s, D(p.get('head', 0)))
    if p.get('prop') == 'watch':
        # the small watch dangling from the near hand
        a = D(p.get('armN', 0))
        hx, hy = J['shN'][0] - math.sin(a) * 190, J['shN'][1] + math.cos(a) * 190
        put(c, 'small_watch', hx, hy, 0.62, D(p.get('watchrot', 0)))
    put(c, f'arm_{who}_n', J['shN'][0], J['shN'][1], s, D(p.get('armN', -4)))
    c.restore()
    c.restore()


def figure(c, who, x, y, k, pose, right=True, dark=0.0, rim=None, rim_off=(4, -2)):
    """rim: (r, g, b, a) light on the edge facing rim_off (screen px)."""
    if rim is not None:
        c.push_group()
        _figure(c, who, x + rim_off[0], y + rim_off[1], k, pose, right)
        pat = c.pop_group()
        c.set_source_rgba(*rim)
        c.mask(pat)
    if dark > 0:
        c.push_group()
        _figure(c, who, x, y, k, pose, right)
        pat = c.pop_group()
        c.set_source(pat)
        c.paint()
        c.set_source_rgba(0.06, 0.02, 0.03, dark)
        c.mask(pat)
    else:
        _figure(c, who, x, y, k, pose, right)


def head(c, name, x, y, s, rot=0.0, flip=False, alpha=1.0, light=None):
    """A close-up head by its neck-base pivot. light: (r, g, b, a) wash multiplied onto it for mood."""
    if light is None:
        put(c, name, x, y, s, rot, alpha, flip=flip)
        return
    c.push_group()
    put(c, name, x, y, s, rot, 1.0, flip=flip)
    pat = c.pop_group()
    c.set_source(pat)
    c.paint_with_alpha(alpha)
    c.set_source_rgba(*light)
    c.mask(pat)


def head_center(x, y, s, flip=False):
    """Screen position of the face centre for a close-up head placed at (x, y)."""
    return x + (-2 if not flip else 2) * 5 * s, y - 92 * 5 * s


# ------------------------------------------------------------------------------------------------ the watch
ROMAN = ['XII', 'I', 'II', 'III', 'IIII', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI']
_digits = {}


def digit_sprite(n, size):
    key = (n, size)
    if key not in _digits:
        _digits[key] = text_sprite(str(n), 'caps', size, 800, fill=(240, 214, 150))
    return _digits[key]


def watch(c, x, y, s, sec, minute=10.2, hour=4.3, age=17.0, crack=0.0, gears=0.0, ember=0.0, dial_alpha=1.0,
          tremble=0.0, t=0.0, reflect=None, swing=0.0):
    """The macro watch centred at (x, y); s = 1 draws the dial at R=380 px. sec in seconds (0..60)."""
    _, mc = A('watch_case')
    dial, md = A('watch_dial')
    R = 380
    c.save()
    c.translate(x, y)
    if swing:
        # pendulum about the chain far above
        c.translate(0, -R * 3.2 * s)
        c.rotate(swing)
        c.translate(0, R * 3.2 * s)
    c.scale(s, s)
    # shadow behind
    c.set_source(rad_grad(18, 30, R * 0.8, R * 1.35, [(0, (0, 0, 0, 0.55)), (1, (0, 0, 0, 0))]))
    c.arc(18, 30, R * 1.35, 0, TAU)
    c.fill()
    if gears > 0:
        for name, gx, gy, sp, sc_ in (('gear_a', -110, -40, 0.6, 1.0), ('gear_b', 150, 60, -0.95, 1.0),
                                      ('gear_c', 20, 190, 1.4, 1.0), ('gear_b', -170, 200, -1.2, 0.8),
                                      ('gear_c', 190, -170, 1.6, 0.9)):
            put(c, name, gx, gy, sc_, t * sp * (1 + 3 * gears) * 2.0, alpha=gears, anchor=None)
        if ember > 0:
            add_glow(c, 0, 0, R * 0.9, (1.0, 0.35, 0.12), 0.45 * ember)
    put(c, 'watch_dial', 0, 0, 1.0, alpha=dial_alpha, anchor=(md['w'] / 2, md['h'] / 2))
    # age window digits (rolling)
    wx, wy, ww, wh = md['extra']
    wx -= md['w'] / 2
    wy -= md['h'] / 2
    c.save()
    rrect(c, wx, wy, ww, wh, 6)
    c.clip()
    a0 = math.floor(age)
    frac = age - a0
    frac = smooth(clamp((frac - 0.0) / 1.0))
    size = int(wh * 0.78)
    for n, off in ((a0, -frac), (a0 + 1, 1 - frac)):
        spr, tw, th, base, pad = digit_sprite(int(n), size)
        c.set_source_surface(spr, wx + ww / 2 - tw / 2, wy + wh / 2 - th / 2 + off * wh + size * 0.04)
        c.paint_with_alpha(dial_alpha)
    c.restore()
    if reflect is not None:
        name, ra = reflect
        c.save()
        c.arc(0, 0, R * 0.9, 0, TAU)
        c.clip()
        c.push_group()
        put(c, name, -40, 330, 0.62, flip=True)
        pat = c.pop_group()
        c.set_source(pat)
        c.paint_with_alpha(ra)
        c.restore()
    # hands
    tr = tremble * math.sin(t * 61) * 0.06
    put(c, 'hand_hour', 0, 0, 1.0, hour / 12 * TAU + tr * 0.3)
    put(c, 'hand_minute', 0, 0, 1.0, minute / 60 * TAU + tr * 0.6)
    put(c, 'hand_second', 0, 0, 1.0, sec / 60 * TAU + tr)
    # crystal glare
    c.save()
    c.set_operator(cairo.OPERATOR_ADD)
    c.set_source(rad_grad(-R * 0.35, -R * 0.45, 4, R * 0.55, [(0, (1, 0.95, 0.85, 0.22)), (1, (1, 0.95, 0.85, 0))]))
    ellipse(c, -R * 0.35, -R * 0.45, R * 0.55, R * 0.34)
    c.fill()
    c.restore()
    if crack > 0:
        c.save()
        c.arc(0, 0, R * 0.92, 0, TAU)
        c.clip()
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        for i in range(14):
            a = rnd(41, i) * TAU
            L = R * (0.35 + 0.6 * rnd(43, i)) * clamp(crack * 1.4 - rnd(47, i) * 0.3)
            px, py = R * 0.12 * math.cos(a), R * 0.12 * math.sin(a)
            c.move_to(-60 + px, -80 + py)
            pts = 4
            for j in range(1, pts + 1):
                u = j / pts
                aa = a + (rnd(i, j) - 0.5) * 0.5
                c.line_to(-60 + math.cos(aa) * L * u, -80 + math.sin(aa) * L * u)
            c.set_source_rgba(1, 1, 1, 0.95 * clamp(crack * 2))
            c.set_line_width(7)
            c.stroke_preserve()
            c.set_source_rgba(0.1, 0.08, 0.1, 0.75 * clamp(crack * 2))
            c.set_line_width(2.4)
            c.stroke()
        c.restore()
    put(c, 'watch_case', 0, 0, 1.0, anchor=tuple(mc['pivot']))
    c.restore()


def sec_ticking(T, base=42.0):
    """A real ticking second hand: jumps on each whole second with a tiny overshoot."""
    s = math.floor(T)
    u = T - s
    jump = 1 if u > 0.06 else back_out(u / 0.06, 2.4)
    return base + s + jump - 1


# ------------------------------------------------------------------------------------------------ shots
def cue(line, k, edge='s'):
    for w in TL['words']:
        if w['line'] == line and w['k'] == k:
            return w[edge]
    raise KeyError((line, k))


END = TL['end_card']
SHOTS = []


def shot(sid, t0, t1, label, rewinds=(), curtain=None):
    def deco(fn):
        SHOTS.append(dict(id=sid, t0=t0, t1=t1, fn=fn, label=label, rewinds=list(rewinds)))
        return fn
    return deco


# S01: the curtain rises on the twins, the watch between them --------------------------------------------
@shot('S01', 0.0, 3.85, 'wide: curtain rises on the twins and the shared watch')
def s01(c, t, T):
    z = lerp(1.0, 1.07, ease_in_out(t / 3.85))
    with cam(c, z, 650, 1130):
        plate(c, 'parlour')
        k = 1.2
        sway = 3 * math.sin(T * 1.6)
        pB = dict(armN=-62 + 2 * math.sin(T * 1.6), armF=10, head=4, headspr='shead_bea17')
        pS = dict(armN=-62 - 2 * math.sin(T * 1.6), armF=10, head=4, headspr='shead_sis17')
        rim = (1.0, 0.72, 0.38, 0.9)
        figure(c, 'bea', 455, 1590, k, pB, True, dark=0.42, rim=rim, rim_off=(5, -2))
        figure(c, 'sis', 845, 1590, k, pS, False, dark=0.42, rim=rim, rim_off=(-5, -2))
        # the watch on its chain between their hands
        hx, hy = 650, 1590 - 452 * k + 40
        c.set_source_rgba(*PAL['brass_hi'])
        c.set_line_width(3)
        c.move_to(hx - 70, hy - 20)
        c.curve_to(hx - 30, hy + 40, hx + 30, hy + 40, hx + 70, hy - 20)
        c.stroke()
        put(c, 'small_watch', hx, hy + 30, 0.9, D(sway))
        add_glow(c, hx, hy + 120, 120, PAL['lamp'], 0.25)


@shot('S02', 3.85, 4.96, 'two-shot close: one face (mirrored profiles)')
def s02(c, t, T):
    twin_faces(c, t, T, 'head_bea17', 'head_sis17', 1.11)


def twin_faces(c, t, T, left, right, dur, push=0.05):
    z = lerp(1.0, 1.0 + push, ease_in_out(t / dur))
    with cam(c, 1.55 * z, 650, 900):
        plate(c, 'parlour')
    wash(c, PAL['wine_black'], 0.55)
    add_glow(c, 540, 760, 360, PAL['lamp'], 0.35)
    bokeh(c, 5, 7, PAL['lamp'], T, 40, 110, 0.12)
    s = 0.6 * z
    y = 1215 + 20 * (z - 1)
    head(c, left, 300 - 30 * (z - 1), y, s)
    head(c, right, 780 + 30 * (z - 1), y, s, flip=True)


@shot('S03', 4.96, 6.27, 'high-angle insert: one birthday (17 candles)')
def s03(c, t, T):
    z = lerp(1.12, 1.2, ease_in_out(t / 1.31))
    with cam(c, z, 650, 1210):
        plate(c, 'tabletop_wood')
        put(c, 'cake', 650, 1250, 1.0)
        _, m = A('cake')
        # 17 candles on the top tier
        cx, cy = 650, 1250 - 0 * 1.0
        for i in range(17):
            a = i / 17 * TAU + 0.3
            x = cx + math.cos(a) * 150
            y = cy - 40 + math.sin(a) * 30
            c.set_source(lin_grad(x - 6, 0, x + 6, 0, [(0, hexc('d8c0a8')), (0.5, hexc('fff2e0')), (1, hexc('c8a890'))]))
            c.rectangle(x - 6, y - 62, 12, 62)
            c.fill()
            put(c, f'flame_{int(T * 15 + i) % 8}', x, y - 60, 0.38 * flicker(T, i, 0.12))
        for i in range(17):
            a = i / 17 * TAU + 0.3
            add_glow(c, cx + math.cos(a) * 150, cy - 40 + math.sin(a) * 30 - 76, 60, PAL['lamp'], 0.22)
    add_glow(c, 540, 820, 420, PAL['lamp'], 0.12)


@shot('S04', 6.27, 8.70, 'macro: one brass watch, swinging on its chain')
def s04(c, t, T):
    dark_bg(c, PAL['wine_black'], (540, 700, 600, PAL['lamp'], 0.18))
    bokeh(c, 9, 8, PAL['lamp'], T, 40, 120, 0.12)
    swing = 0.11 * math.cos(t * 2.1) * math.exp(-t * 0.35)
    # the chain up out of frame
    c.set_source_rgba(*PAL['brass_hi'])
    c.set_line_width(7)
    c.move_to(540 + math.sin(swing) * 900, -100)
    c.line_to(540, 420)
    c.stroke()
    s = lerp(0.74, 0.8, ease_in_out(t / 2.43))
    watch(c, 540, 930, s, sec_ticking(T, 40), t=T, swing=swing)


# ACT II: the power -------------------------------------------------------------------------------------------
@shot('S05a', 8.70, 10.36, 'close-up: Bea finds the watch can turn back')
def s05a(c, t, T):
    z = lerp(1.0, 1.06, ease_in_out(t / 1.66))
    with cam(c, 1.5 * z, 820, 900):
        plate(c, 'parlour')
    wash(c, PAL['wine_black'], 0.6)
    bokeh(c, 13, 6, PAL['lamp'], T, 50, 110, 0.1)
    s = 0.86 * z
    nm = 'head_bea17' if t < 0.9 else 'head_bea17w'
    head(c, nm, 380, 1460, s)
    # the watch held up in front of her face, its glow on her
    wx, wy = 790, 830 + 8 * math.sin(T * 2)
    add_glow(c, wx, wy, 380, PAL['lamp'], 0.35)
    put(c, 'small_watch', wx, wy - 120, 1.9, D(4 * math.sin(T * 1.3)))
    c.set_source_rgba(*PAL['brass_hi'])
    c.set_line_width(5)
    c.move_to(wx, wy - 120)
    c.line_to(wx - 40, ARCH_APEX - 40)
    c.stroke()


@shot('S05b', 10.36, 13.70, 'macro: the second hand sweeps back ten seconds', rewinds=[(10.42, 11.75)])
def s05b(c, t, T):
    dark_bg(c, PAL['wine_black'], (540, 900, 640, PAL['lamp'], 0.2))
    s = lerp(0.78, 0.86, ease_in_out(t / 3.34))
    t0 = 10.42 - 10.36
    if t < t0:
        sec = 52 + t
    elif t < t0 + 1.33:
        u = ease_in_out((t - t0) / 1.33)
        sec = 52 + t0 - 10 * u
    else:
        sec = sec_ticking(T - (t0 + 1.33) - 10.36 + 0.95, 52 + t0 - 10)
    watch(c, 540, 900, s, sec, t=T)


@shot('S06', 13.70, 17.13, 'high-angle insert: the spilled cup, undone', rewinds=[(15.30, 16.32)])
def s06(c, t, T):
    # story clock: spill 0..1.6 forward, rewind back to 0, then calm
    if t < 1.6:
        u = t
    elif t < 2.62:
        u = 1.6 * (1 - ease_in_out((t - 1.6) / 1.02))
    else:
        u = 0.0
    z = lerp(1.25, 1.32, t / 3.43)
    with cam(c, z, 650, 1180):
        plate(c, 'tabletop_wood')
        add_glow(c, 650, 1200, 520, PAL['lamp'], 0.22)
        tip = ease_in(clamp((u - 0.15) / 0.55), 2.2)
        rot = D(62) * tip
        bx = 520 + 40 * tip
        # spilled tea: a pool and droplets that grow with u
        spill = clamp((u - 0.45) / 0.9)
        if spill > 0:
            c.save()
            c.set_source_rgba(0.42, 0.2, 0.07, 0.92)
            px = 820 + 90 * spill
            for i in range(11):
                a = rnd(77, i) * TAU
                r = (50 + 80 * rnd(78, i)) * ease_out(spill)
                ellipse(c, px + math.cos(a) * 110 * spill, 1370 + math.sin(a) * 40 * spill, r, r * 0.4)
                c.fill()
            c.set_source_rgba(0.62, 0.32, 0.12, 0.9)
            ellipse(c, px, 1366, 150 * spill, 46 * spill)
            c.fill()
            c.set_source_rgba(1, 0.86, 0.6, 0.45)
            ellipse(c, px - 30, 1354, 80 * spill, 12 * spill)
            c.fill()
            if spill < 0.98:
                c.set_source_rgba(0.45, 0.22, 0.08, 0.95)
                c.set_line_width(22 * (1 - spill) + 6)
                c.move_to(bx + 230, 1180)
                c.curve_to(bx + 290, 1200, px - 40, 1260, px, 1360)
                c.stroke()
            # flying droplets
            for i in range(14):
                v = clamp((u - 0.45 - 0.02 * i) / 0.6)
                if 0 < v < 1:
                    x = 760 + 300 * v * (0.5 + rnd(81, i))
                    y = 1180 - 220 * math.sin(math.pi * v) * (0.4 + rnd(82, i)) + 160 * v
                    rr = 7 + 9 * rnd(83, i)
                    c.set_source_rgba(0.45, 0.22, 0.08, 0.95)
                    ellipse(c, x, y, rr, rr * 0.9)
                    c.fill()
            c.restore()
        put(c, 'teacup', bx, 1330, 1.0, rot)
        if u == 0.0 and t > 2.62:
            for i in range(3):
                ph = (T * 0.5 + i / 3) % 1
                c.set_source_rgba(1, 0.95, 0.9, 0.22 * math.sin(math.pi * ph))
                c.set_line_width(10)
                x = 650 + 20 * math.sin(T * 2 + i)
                c.move_to(x, 1180 - ph * 260)
                c.curve_to(x + 30, 1140 - ph * 260, x - 30, 1100 - ph * 260, x + 10, 1060 - ph * 260)
                c.stroke()
    add_glow(c, 600, 760, 500, PAL['lamp'], 0.1)


@shot('S07', 17.13, 20.77, 'wide: the missed train, un-missed', rewinds=[(18.50, 19.55)])
def s07(c, t, T):
    # branch A (missed): train leaves 0..1.37; rewind 1.37..2.42 back to 0; branch B (caught) after
    if t < 1.37:
        u, branch = t, 'A'
    elif t < 2.42:
        u, branch = 1.37 * (1 - ease_in_out((t - 1.37) / 1.05)), 'A'
    else:
        u, branch = t - 2.42, 'B'
    with cam(c, 1.0, 650, 1230):
        plate(c, 'station')
        plat = 1518
        if branch == 'A':
            tx = 760 - 1500 * ease_in(clamp(u / 1.37), 2.0)
            bx = 1350 - 520 * ease_out(clamp(u / 1.1))
            run = u < 1.1
        else:
            tx = 760 - 1700 * ease_in(clamp((u - 0.8) / 1.6), 2.2)
            bx = 1000 - 60 * ease_out(clamp(u / 0.5))
            run = u < 0.5
        # steam above the chimney
        for i in range(6):
            ph = (T * 0.8 + i / 6) % 1
            put(c, f'steam_{i}', tx + 150 + ph * 220, plat - 560 - ph * 380, 0.5 + ph * 0.9, alpha=0.75 * (1 - ph))
        put(c, 'train', tx, plat - 550, 1.0, anchor='tl')
        for wxo in (130, 330, 560, 820, 1080, 1340):
            put(c, 'wheel', tx + wxo, plat - 70, 1.0, -(tx / 70.0))
        rgba(c, hexc('2a1a16'))
        c.rectangle(-200, plat - 30, 1800, 60)
        c.fill()
        rgba(c, PAL['cream'], 0.8)
        c.rectangle(-200, plat - 30, 1800, 10)
        c.fill()
        add_glow(c, tx + 900, plat - 330, 500, PAL['lamp'], 0.16)
        # Bea: running in from the right (facing left), or boarding
        if branch == 'B' and u > 0.5:
            board = ease_in_out(clamp((u - 0.5) / 0.4))
            if board < 1:
                p = dict(legN=-18 * board, legF=12 * board, armN=-60 * board, headspr='shead_bea17', dy=-40 * board)
                figure(c, 'bea', bx - 40 * board + (tx - 760) * (1 if u > 0.8 else 0), plat + 150 - 120 * board,
                       0.82, p, right=False, dark=0.25, rim=(1, 0.75, 0.45, 0.8), rim_off=(-4, -2))
        else:
            ph = T * 9.0
            p = dict(legN=26 * math.sin(ph) if run else 0, legF=-26 * math.sin(ph) if run else 0,
                     armN=-30 * math.sin(ph) if run else 0, armF=30 * math.sin(ph) if run else 10,
                     lean=-8 if run else 0, dy=-abs(math.sin(ph)) * 18 if run else 0, headspr='shead_bea17')
            figure(c, 'bea', bx, plat + 150, 0.82, p, right=False, dark=0.25, rim=(1, 0.75, 0.45, 0.8),
                   rim_off=(-4, -2))


# ACT III: the cost -------------------------------------------------------------------------------------------
@shot('S08', 20.77, 24.39, 'macro: every rewind turns the age window one year',
      rewinds=[(21.10, 21.42), (21.75, 22.07), (22.40, 22.72)])
def s08(c, t, T):
    dark_bg(c, PAL['wine_black'], (540, 1000, 640, PAL['lamp'], 0.2))
    z = lerp(1.05, 1.55, ease_in_out(t / 3.62))
    age = 17.0
    sec = 30.0 + t
    for k, (a, b) in enumerate([(21.10, 21.42), (21.75, 22.07), (22.40, 22.72)]):
        if T >= a:
            sweep = ease_in_out(clamp((T - a) / (b - a)))
            sec -= 10 * sweep
            age += smooth(clamp((T - b + 0.02) / 0.2))
    watch(c, 540, 900 - 230 * (z - 1.05) / 0.5, 0.62 * z, sec, age=age, t=T)


@shot('S09', 24.39, 28.84, 'medium-wide: the year she skipped (backcloths fly past)')
def s09(c, t, T):
    flats = [('flat_spring', 24.39), ('flat_summer', 25.15), ('flat_autumn', 26.20), ('flat_winter', 26.55),
             ('flat_spring', 26.90)]
    z = lerp(1.0, 1.05, ease_in_out(t / 4.45))
    with cam(c, z, 650, 1150):
        cur = None
        for i, (nm, at) in enumerate(flats):
            if T >= at:
                cur = i
        # the flat underneath, then the one flying in
        if cur is not None and cur > 0:
            plate(c, flats[cur - 1][0])
        nm, at = flats[cur]
        dur = 0.28 if at > 26 else 0.5
        y = -2300 * (1 - ease_in_out(clamp((T - at) / dur))) if cur > 0 else 0
        put(c, nm, 0, y, 1.0, anchor='tl')
        put(c, 'stage_floor', 0, 1400, 1.0, anchor='tl')
        # petals after the last spring flies in
        if T > 27.0:
            for i in range(26):
                ph = ((T - 27.0) * 0.35 + rnd(91, i)) % 1
                x = 100 + 1100 * rnd(92, i) + 60 * math.sin(T * 1.3 + i)
                y = 200 + ph * 1300
                c.set_source_rgba(0.98, 0.78, 0.84, 0.85)
                ellipse(c, x, y, 9, 5)
                c.fill()
        add_glow(c, 650, 1100, 520, PAL['lamp'], 0.2)
        p = dict(armN=-55, armF=-30, head=12, prop='watch', headspr='shead_bea17' if T < 27.0 else 'shead_bea20')
        figure(c, 'bea', 600, 1660, 1.05, p, True, dark=0.12, rim=(1, 0.8, 0.5, 0.7), rim_off=(-4, -3))


@shot('S10a', 28.84, 30.50, 'close-up: grey creeps into her hair')
def s10a(c, t, T):
    dark_bg(c, PAL['wine_black'], (780, 700, 520, PAL['lamp'], 0.28))
    bokeh(c, 21, 6, PAL['lamp'], T, 50, 110, 0.1)
    z = lerp(1.0, 1.08, ease_in_out(t / 1.66))
    s = 0.95 * z
    x, y = 420, 1440
    u = t / 1.66
    seq = [('head_bea_g10', 0.0), ('head_bea_g25', 0.42), ('head_bea_g40', 0.8)]
    head(c, 'head_bea_g10', x, y, s)
    for nm, at in seq[1:]:
        a = smooth(clamp((u - at) / 0.3))
        if a > 0:
            head(c, nm, x, y, s, alpha=a)


@shot('S10b', 30.50, 34.33, 'two-shot close: her sister stays seventeen')
def s10b(c, t, T):
    twin_faces(c, t, T, 'head_bea_g40', 'head_sis17', 3.83, push=0.07)


# ACT IV: the rewinds pile up ----------------------------------------------------------------------------------
@shot('S11', 34.33, 36.18, 'wide high: a fall on the stairs, rewound', rewinds=[(35.33, 36.15)])
def s11(c, t, T):
    if t < 1.0:
        u = t
    else:
        u = 1.0 * (1 - ease_in_out(clamp((t - 1.0) / 0.82)))
    with cam(c, 1.3, 760, 1250):
        plate(c, 'staircase')
        add_glow(c, 820, 1150, 520, PAL['lamp'], 0.3)
        f = ease_in(clamp((u - 0.12) / 0.8), 1.6)
        x = lerp(1040, 560, f)
        y = lerp(1000, 1500, f) - 160 * math.sin(math.pi * f)
        rot = -150 * f
        p = dict(armN=-150 * min(1, f * 3), armF=-120 * min(1, f * 3), legN=-30 * f, legF=30 * f,
                 headspr='shead_sis17s' if f > 0.05 else 'shead_sis17')
        add_glow(c, x, y - 250, 380, PAL['lamp'], 0.25)
        figure(c, 'sis', x, y, 0.95, dict(p, rot=rot), right=False, dark=0.05, rim=(1, 0.8, 0.55, 0.95),
               rim_off=(3, -3))


@shot('S12', 36.18, 37.22, 'insert: a fire at the curtain, rewound', rewinds=[(36.70, 37.20)])
def s12(c, t, T):
    u = t if t < 0.5 else 0.5 * (1 - ease_in_out(clamp((t - 0.5) / 0.5)))
    with cam(c, 1.15, 640, 1300):
        plate(c, 'candle_room')
        tip = ease_in(clamp(u / 0.3), 2.0)
        cx, cy = 520, 1426
        put(c, 'candlestick', cx, cy, 1.0, D(55) * tip, anchor=(156, 520))
        fire = clamp((u - 0.2) / 0.3)
        wick_x = cx + math.sin(D(55) * tip) * 500
        wick_y = cy - math.cos(D(55) * tip) * 500
        put(c, f'flame_{int(T * 20) % 8}', wick_x, wick_y, 0.55, D(55) * tip * 0.3)
        add_glow(c, wick_x, wick_y - 30, 200, PAL['lamp'], 0.4)
        if fire > 0:
            for i in range(9):
                fx = 800 + 70 * i * 0.5 + 40 * rnd(55, i)
                fy = 1350 - 420 * rnd(56, i) * fire
                put(c, f'flame_{int(T * 24 + i) % 8}', fx, fy, (1.2 + 1.8 * rnd(57, i)) * fire)
            add_glow(c, 880, 1100, 600, PAL['ember'], 0.5 * fire)


@shot('S13a', 37.22, 38.08, 'insert: the telephone rings, her hand lifts the receiver')
def s13a(c, t, T):
    with cam(c, 1.25, 600, 1260):
        plate(c, 'candle_room')
        add_glow(c, 600, 1050, 560, PAL['lamp'], 0.42)
        ring = (t < 0.55) * math.sin(T * 70) * 5
        lift = ease_in_out(clamp((t - 0.5) / 0.3))
        k = 0.62
        bx, by = 560, 1426
        put(c, 'telephone', bx + ring * 0.5, by, k, D(ring * 0.4))
        # receiver on its hook (left of the stem), lifted by her hand
        hx, hy = bx - 72 * 1.6 * k, by - 365 * 1.6 * k
        rx, ry = hx - 10 + 120 * lift, hy + 60 - 220 * lift
        put(c, 'receiver', rx, ry, k * 1.1, D(-6 + 40 * lift))
        reach = ease_out(clamp(t / 0.5))
        put(c, 'hand_bea_grip' if lift > 0.2 else 'hand_bea_open', rx - 540 * (1 - reach) - 300, ry - 30, 0.62, D(-14))
        if t < 0.55:
            for i in range(3):
                rr = 60 + ((T * 3 + i / 3) % 1) * 160
                c.set_source_rgba(1, 0.85, 0.5, 0.35 * (1 - ((T * 3 + i / 3) % 1)))
                c.set_line_width(4)
                c.arc(bx, by - 420 * k, rr, -2.4, -0.7)
                c.stroke()


@shot('S13b', 38.08, 41.33, 'close-up: the call she wished she never answered', rewinds=[(39.90, 40.95)])
def s13b(c, t, T):
    rew = clamp((T - 39.9) / 1.05)
    dark_bg(c, hexc('180a10'), (300, 700, 520, PAL['lamp'], 0.2))
    z = lerp(1.0, 1.06, ease_in_out(t / 3.25))
    s = 0.92 * z
    x, y = 470, 1450
    nm = 'head_bea45s'
    head(c, nm, x, y, s)
    if rew > 0.5:
        head(c, 'head_bea48', x, y, s, alpha=smooth((rew - 0.5) / 0.5))
    # receiver held at the ear (her hand from below), drops away in the rewind
    up = 1 - ease_in_out(rew)
    ex, ey = x - 40 * s, y - 440 * s                      # her ear
    _, mr = A('receiver')
    put(c, 'receiver', ex - 6, ey + 10 + 700 * (1 - up), 1.3 * s / 0.92, D(16), anchor=(72, 64))
    # a tear from the eye, down the cheek
    if 0.9 < t < 1.9 and rew == 0:
        exx, eyy = x + 34 * 5 * s, y - 100 * 5 * s
        ty = eyy + 30 * s + 160 * s * ease_in(clamp((t - 0.9) / 1.0))
        c.set_source_rgba(0.92, 0.96, 1, 0.85)
        ellipse(c, exx - 8 * s, ty, 7 * s / 0.92, 10 * s / 0.92)
        c.fill()


@shot('S14', 41.33, 45.62, 'medium: the mirror keeps the receipt (lipstick tallies)')
def s14(c, t, T):
    z = lerp(0.92, 0.99, ease_in_out(t / 4.29))
    with cam(c, z, 650, 860):
        plate(c, 'dressing')
        mx0, my0, mx1, my1 = 208, 322, 1092, 1380
        c.save()
        rrect(c, mx0, my0, mx1 - mx0, my1 - my0, 18)
        c.clip()
        add_glow(c, 760, 900, 520, PAL['lamp'], 0.16)
        # her reflection (mirrored), dim through the glass
        head(c, 'head_bea48', 840, 1400, 0.74, flip=True, light=(0.05, 0.03, 0.08, 0.3))
        # the tallies, written down the glass as the years go
        counts = [(41.33, 'tally_3'), (41.85, 'tally_7'), (42.40, 'tally_12'), (42.95, 'tally_18'),
                  (43.45, 'tally_24'), (43.95, 'tally_31')]
        prev = None
        for at, nm in counts:
            if T >= at:
                a = smooth(clamp((T - at) / 0.25))
                if prev:
                    put(c, prev, 236, 352, 1.45, anchor='tl', alpha=1.0)
                put(c, nm, 236, 352, 1.45, anchor='tl', alpha=a)
                prev = nm
        c.restore()
        for i in range(12):
            add_glow(c, mx0 - 36 if i % 2 == 0 else mx1 + 36, my0 + (i // 2) * (my1 - my0) / 5, 70, PAL['lamp'],
                     0.18 * flicker(T, i, 0.08))


# ACT V: tonight ----------------------------------------------------------------------------------------------
@shot('S15', 45.62, 48.95, 'wide: the theatre roof at night, her sister on the ledge')
def s15(c, t, T):
    z = lerp(1.0, 1.08, ease_in_out(t / 3.33))
    with cam(c, z, 650, 1250):
        plate(c, 'roof')
        for i in range(4):
            x = (T * 18 + i * 420) % 1700 - 200
            c.set_source_rgba(0.2, 0.24, 0.42, 0.35)
            ellipse(c, x, 360 + i * 90, 220, 30)
            c.fill()
        moon = (0.75, 0.82, 1.0, 0.85)
        sway = 6 * math.sin(T * 2.2)
        figure(c, 'sis', 900, 1540, 0.78, dict(armN=-80 + sway, armF=-100 - sway, head=-6, headspr='shead_sis17'),
               right=True, dark=0.55, rim=moon, rim_off=(-4, -3))
        figure(c, 'bea', 600, 1660, 0.82, dict(armN=-30, armF=8, head=-4, headspr='shead_bea61', lean=4),
               right=True, dark=0.62, rim=moon, rim_off=(-4, -3))


@shot('S16', 48.95, 52.13, 'medium: her sister slips off the ledge (slow motion)')
def s16(c, t, T):
    slip = 50.22
    follow = ease_in_out(clamp((T - slip) / 2.4))
    with cam(c, 1.25, 760, 1280 + 160 * follow):
        plate(c, 'roof')
        add_glow(c, 860, 1250, 520, (0.62, 0.72, 1.0), 0.22)
        moon = (0.75, 0.82, 1.0, 0.9)
        if T < slip:
            p = dict(armN=-80 + 6 * math.sin(T * 2.2), armF=-100, head=-6, headspr='shead_sis17')
            figure(c, 'sis', 830, 1540, 0.78, p, True, dark=0.25, rim=moon, rim_off=(-4, -3))
        else:
            u = T - slip
            slow = 0.6 * (1 - math.exp(-u / 0.6)) + 0.12 * u
            rot = -(45 * ease_out(clamp(slow / 0.8)) + 25 * slow)
            p = dict(armN=-150 - 20 * math.sin(u * 3), armF=-170, legN=-40 * clamp(slow), legF=20, head=-20,
                     headspr='shead_sis17s', rot=rot)
            figure(c, 'sis', 830 + 60 * slow, 1540 + 230 * slow * slow, 0.78, p, True, dark=0.22, rim=moon,
                   rim_off=(-4, -3))
            reach = ease_out(clamp(u / 0.8))
            put(c, 'hand_bea_open', 260 + 330 * reach, 1330 - 20 * reach, 0.5, D(-6))


@shot('S17', 52.13, 55.52, 'close-up: Bea, older now, raises the watch')
def s17(c, t, T):
    dark_bg(c, PAL['night'], (860, 520, 500, (0.6, 0.7, 1.0), 0.25))
    z = lerp(1.0, 1.08, ease_in_out(t / 3.39))
    s = 0.9 * z
    head(c, 'head_bea61f', 380, 1470, s)
    wx, wy = 800, 790 + 6 * math.sin(T * 3)
    add_glow(c, wx, wy, 360, PAL['lamp'], 0.32)
    put(c, 'small_watch', wx, wy - 120, 2.0, D(3 * math.sin(T * 2)))
    c.set_source_rgba(*PAL['brass_hi'])
    c.set_line_width(5)
    c.move_to(wx, wy - 120)
    c.line_to(wx - 60, ARCH_APEX - 40)
    c.stroke()


@shot('S18', 55.52, 59.72, 'macro: the watch is hungry (gears, ember light)')
def s18(c, t, T):
    dark_bg(c, hexc('120608'), (540, 900, 700, PAL['ember'], 0.15 + 0.1 * math.sin(T * 3)))
    g = ease_in_out(clamp(t / 1.2))
    z = lerp(0.8, 0.92, ease_in_out(t / 4.2))
    shake = (3 * g * vnoise(T * 13, 1), 3 * g * vnoise(T * 13, 2))
    breathe = 0.5 + 0.5 * math.sin(T * 4.2)
    watch(c, 540 + shake[0], 900 + shake[1], z, 41 + 0.6 * math.sin(T * 5) * g, age=61, gears=g, ember=g * breathe,
          dial_alpha=1 - 0.55 * g, tremble=g, t=T)


@shot('S19', 59.72, 63.88, 'macro: the age window rolls all the way to 84')
def s19(c, t, T):
    dark_bg(c, hexc('120608'), (540, 1000, 700, PAL['lamp'], 0.18))
    land = 61.95
    if T < 59.9:
        age = 61.0
    elif T < land:
        u = (T - 59.9) / (land - 59.9)
        age = 61 + 23 * ease_in_out(u)
    else:
        age = 84.0
    z = keys(T, [(59.72, 1.45), (61.9, 1.6), (62.6, 1.6), (63.88, 0.9)])
    yy = keys(T, [(59.72, 900 - 230 * 0.8), (61.9, 900 - 230 * 0.9), (62.6, 900 - 230 * 0.9), (63.88, 900)])
    refl = ('head_bea84o', 0.45 * smooth(clamp((T - 62.4) / 0.8))) if T > 62.4 else None
    watch(c, 540, yy, 0.62 * z, 41.0, age=age, t=T, reflect=refl, tremble=0.4 if T < land else 0)
    if land <= T < land + 0.25:
        wash(c, (1, 0.9, 0.7), 0.35 * (1 - (T - land) / 0.25), cairo.OPERATOR_ADD)


# ACT VI: the choice ------------------------------------------------------------------------------------------
@shot('S20a', 63.88, 65.38, 'insert (option A): she catches her sister’s wrist', rewinds=[(63.90, 64.95)])
def s20a(c, t, T):
    dark_bg(c, PAL['night'], (600, 700, 600, (0.6, 0.7, 1.0), 0.15))
    with cam(c, 1.6, 700, 1700):
        plate(c, 'roof', 0.8)
    wash(c, PAL['wine_black'], 0.35)
    g = ease_out(clamp((t - 0.45) / 0.55))
    put(c, 'hand_sis_open' if t < 1.02 else 'hand_sis_grip', 1180 - 380 * g, 1180 + 60 * g, 0.95, D(200), flip=False)
    put(c, 'hand_bea_open' if t < 0.98 else 'hand_bea_grip', -120 + 380 * g, 760 - 40 * g, 0.95, D(28))


@shot('S20b', 65.38, 68.05, 'close-up (option A): she wakes up an old woman')
def s20b(c, t, T):
    dark_bg(c, hexc('2a140c'), (820, 600, 600, PAL['lamp'], 0.3))
    bokeh(c, 31, 6, PAL['lamp'], T, 50, 120, 0.09)
    z = lerp(1.0, 1.06, ease_in_out(t / 2.67))
    s = 0.92 * z
    head(c, 'head_bea84z', 400, 1460, s)
    a = smooth(clamp((T - 65.95) / 0.12))
    if a > 0:
        head(c, 'head_bea84o', 400, 1460, s, alpha=a)


@shot('S21', 68.05, 71.18, 'insert (option B): she breaks the watch on the ledge')
def s21(c, t, T):
    hit = 69.37
    dark_bg(c, hexc('10121e'), (540, 700, 600, (0.6, 0.7, 1.0), 0.16))
    with cam(c, 2.0, 650, 1700):
        plate(c, 'roof', 0.9)
    wash(c, (0.06, 0.07, 0.12), 0.35)
    if T < hit:
        u = (T - 68.05) / (hit - 68.05)
        lift = keys(T, [(68.05, 760.0), (68.9, 600.0), (hit - 0.16, 560.0), (hit, 1010.0)], f=ease_in_out)
        y = lift
        tilt = lerp(-0.3, 0.05, u)
        crack, shake = 0.0, (0, 0)
    else:
        v = T - hit
        y = 1010
        tilt = 0.05
        crack = ease_out(clamp(v / 0.12))
        shake = (14 * math.exp(-v * 10) * math.sin(v * 90), 10 * math.exp(-v * 10) * math.cos(v * 80))
    with cam(c, 1.0, 540, 892, shake=shake):
        watch(c, 540, y, 0.6, 41.0, age=61, crack=crack, t=T)
        c.save()
        c.translate(540, y)
        c.rotate(tilt)
        c.restore()
    if hit <= T < hit + 0.08:
        wash(c, (1, 1, 1), 0.5, cairo.OPERATOR_ADD)
    if T > hit:
        for i in range(16):
            v = T - hit
            ang = rnd(61, i) * math.pi + math.pi
            d = 260 * ease_out(clamp(v / 0.6)) * (0.4 + rnd(62, i))
            x = 540 + math.cos(ang) * d
            y2 = 1010 + math.sin(ang) * d * 0.5 + 300 * v * v
            c.set_source_rgba(0.9, 0.92, 1.0, 0.8 * clamp(1 - v / 1.5))
            ellipse(c, x, y2, 5, 3)
            c.fill()


@shot('S22', 71.18, 74.93, 'insert (option B): her sister catches herself on the rail')
def s22(c, t, T):
    grab = 73.50
    with cam(c, 1.9, 520, 1590):
        plate(c, 'roof')
    wash(c, (0.05, 0.06, 0.12), 0.3)
    # the rail and the stone ledge, close
    c.set_source(lin_grad(0, 820, 0, 1600, [(0, hexc('5a4a5a')), (1, hexc('1e1826'))]))
    c.rectangle(0, 980, W, 700)
    c.fill()
    for k in range(6):
        c.set_source_rgba(0.08, 0.06, 0.1, 0.6)
        c.rectangle(k * 210 + 40, 980, 6, 700)
        c.fill()
    c.set_source(lin_grad(0, 820, 0, 880, [(0, PAL['brass_glint']), (0.4, PAL['brass_hi']), (1, PAL['brass_dk'])]))
    c.rectangle(0, 826, W, 54)
    c.fill()
    for x in (160, 520, 880):
        c.set_source(lin_grad(x, 0, x + 34, 0, [(0, PAL['brass_dk']), (0.5, PAL['brass_hi']), (1, PAL['brass_dk'])]))
        c.rectangle(x, 880, 34, 120)
        c.fill()
    add_glow(c, 760, 700, 420, (0.7, 0.8, 1.0), 0.12)
    u = clamp((T - 71.18) / (grab - 71.18))
    y = lerp(2400, 1530, ease_out(u, 2.5))
    grip = T >= grab
    jolt = 0 if not grip else 8 * math.sin((T - grab) * 30) * math.exp(-(T - grab) * 5)
    put(c, 'hand_sis_grip' if grip else 'hand_sis_open', 300, y + jolt, 1.05, D(-78))
    if grip:
        c.set_source(lin_grad(0, 820, 0, 880, [(0, PAL['brass_glint']), (0.4, PAL['brass_hi']), (1, PAL['brass_dk'])]))
        c.rectangle(300, 826 + jolt * 0.2, 360, 30)
        c.fill()
        v = T - grab
        add_glow(c, 470, 850, 200, (0.85, 0.9, 1.0), 0.35 * math.exp(-v * 3))


@shot('S23', 74.93, 77.95, 'macro: the second hand is moving')
def s23(c, t, T):
    dark_bg(c, PAL['wine_black'], (540, 900, 640, PAL['lamp'], 0.2))
    z = lerp(0.84, 0.94, ease_in_out(t / 3.02))
    watch(c, 540, 900, z, sec_ticking(T, -16), age=61, t=T)


@shot('S24', 77.95, END, 'close-up: Bea, choose')
def s24(c, t, T):
    dark_bg(c, PAL['night'], (860, 560, 520, (0.6, 0.7, 1.0), 0.22))
    z = keys(T, [(77.95, 1.0), (78.5, 1.03), (79.3, 1.14)])
    s = 0.92 * z
    head(c, 'head_bea61s' if T < 78.5 else 'head_bea61f', 380, 1460 + 60 * (z - 1), s)
    add_glow(c, 820, 900, 340, PAL['lamp'], 0.28)
    put(c, 'small_watch', 820, 780, 2.0, D(2 * math.sin(T * 2)))


@shot('S25', END, 90.0, 'end card: A or B')
def s25(c, t, T):
    # the stage behind the closing curtain: the roof, dim
    with cam(c, 1.0, 650, 1250):
        plate(c, 'roof', 1.0)
    wash(c, PAL['wine_black'], 0.5)


def shot_at(T):
    for s in SHOTS:
        if s['t0'] <= T < s['t1']:
            return s
    return SHOTS[-1]


REWINDS = sorted(r for s in SHOTS for r in s['rewinds'])
