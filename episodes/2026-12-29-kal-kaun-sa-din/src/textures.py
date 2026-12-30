"""Clean-Devanagari textures, typeset with HarfBuzz (Pillow + libraqm), Noto Sans Devanagari Bold:
calendar cards (१४ yesterday / १५ आज / १६ tomorrow), the phone screen (one PNG per frame) and the window view.

usage: python textures.py OUT_DIR
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cues as C  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = os.path.join(os.path.dirname(HERE), 'fonts', 'NotoSansDevanagari-Bold.ttf')
assert features.check('raqm'), 'libraqm is required for correct Devanagari shaping'

CAL = {
    '14': dict(num='१४', ink=(31, 112, 196), band=(117, 216, 255), label=None),
    '15': dict(num='१५', ink=(52, 38, 30), band=(196, 64, 52), label='आज'),
    '16': dict(num='१६', ink=(226, 116, 26), band=(255, 178, 121), label=None),
}


def font(size):
    return ImageFont.truetype(FONT, size, layout_engine=ImageFont.Layout.RAQM)


def center_text(d, xy, text, f, fill, stroke=0, stroke_fill=None):
    l, t, r, b = d.textbbox((0, 0), text, font=f, stroke_width=stroke, language='hi')
    x = xy[0] - (l + r) / 2
    y = xy[1] - (t + b) / 2
    d.text((x, y), text, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill, language='hi')


def paper(w, h, base=(243, 231, 207), seed=1):
    rng = np.random.default_rng(seed)
    a = np.ones((h, w, 3), np.float32) * np.array(base, np.float32)
    n = rng.normal(0, 3.0, (h // 4 + 1, w // 4 + 1, 1)).astype(np.float32)
    n = np.kron(n, np.ones((4, 4, 1), np.float32))[:h, :w]
    fib = rng.normal(0, 2.0, (h, w, 1)).astype(np.float32)
    a = np.clip(a + n + fib, 0, 255)
    return Image.fromarray(a.astype(np.uint8))


def calendar_cards(out):
    W, H = 720, 1200
    paths = {}
    for key, c in CAL.items():
        h = H if key == '15' else int(H * 0.128 / 0.150)
        w = int(W * (0.102 if key == '15' else 0.090) / 0.102)
        im = paper(w, h, seed=int(key))
        d = ImageDraw.Draw(im)
        # top band with the two ring holes
        bh = int(h * 0.15)
        d.rectangle([0, 0, w, bh], fill=c['band'])
        for fx in (0.28, 0.72):
            cx = int(w * fx)
            d.ellipse([cx - 22, bh // 2 - 22, cx + 22, bh // 2 + 22], fill=(60, 55, 50))
            d.ellipse([cx - 14, bh // 2 - 14, cx + 14, bh // 2 + 14], fill=(30, 28, 26))
        if key == '15':
            center_text(d, (w / 2, h * 0.47), c['num'], font(int(w * 0.62)), c['ink'])
            center_text(d, (w / 2, h * 0.80), c['label'], font(int(w * 0.24)), c['band'])
        else:
            center_text(d, (w / 2, h * 0.55), c['num'], font(int(w * 0.66)), c['ink'])
        # soft edge darkening so the card reads as paper under light
        arr = np.asarray(im).astype(np.float32)
        yy, xx = np.mgrid[0:h, 0:w]
        v = 1 - 0.06 * ((np.abs(xx / w - 0.5) * 2) ** 4 + (np.abs(yy / h - 0.5) * 2) ** 4)
        im = Image.fromarray(np.clip(arr * v[..., None], 0, 255).astype(np.uint8))
        p = os.path.join(out, f'cal_{key}.png')
        im.save(p)
        paths[f'cal_{key}'] = p
    return paths


def outside_view(out):
    """Late-afternoon Ghaziabad view: warm sky, low sun haze, apartment blocks and a neem tree, soft."""
    W, H = 2048, 1536
    yy = np.linspace(0, 1, H)[:, None]
    top = np.array([155, 190, 220], np.float32)
    mid = np.array([255, 214, 160], np.float32)
    low = np.array([255, 190, 120], np.float32)
    sky = np.where(yy < 0.55, top + (mid - top) * (yy / 0.55), mid + (low - mid) * ((yy - 0.55) / 0.45))
    a = np.repeat(sky[:, None, :], W, axis=1)
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8).reshape(H, W, 3))
    d = ImageDraw.Draw(im)
    rng = np.random.default_rng(4)
    x = 0
    while x < W:
        bw = int(rng.uniform(140, 320))
        bh = int(rng.uniform(380, 820))
        shade = int(rng.uniform(150, 190))
        col = (shade + 40, shade + 10, shade - 20)
        d.rectangle([x, H - bh, x + bw, H], fill=col)
        for wy in range(H - bh + 40, H - 40, 70):
            for wx in range(x + 20, x + bw - 30, 55):
                if rng.random() < 0.8:
                    lit = rng.random() < 0.15
                    d.rectangle([wx, wy, wx + 26, wy + 34], fill=(255, 225, 170) if lit else (col[0] - 35, col[1] - 35, col[2] - 30))
        x += bw + int(rng.uniform(10, 60))
    # neem tree foliage on the left
    for i in range(900):
        cx, cy = rng.normal(380, 220), rng.normal(520, 200)
        r = rng.uniform(18, 46)
        g = int(rng.uniform(70, 120))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(g - 20, g + 30, g - 40))
    im = im.filter(ImageFilter.GaussianBlur(5))
    p = os.path.join(out, 'outside.png')
    im.save(p)
    return {'outside': p}


# ------------------------------------------------------------------------------------------- phone
CYAN = (47, 227, 255)
YELLOW = tuple(int(C.YELLOW[i:i + 2], 16) for i in (1, 3, 5))
BLUE = tuple(int(C.BLUE[i:i + 2], 16) for i in (1, 3, 5))
ORANGE = tuple(int(C.ORANGE[i:i + 2], 16) for i in (1, 3, 5))


def phone_state(t):
    """What the screen shows at time t (s)."""
    s = {}
    s['sent'] = 1.0                                     # Meera's bubble "कल" is there from the start
    s['tap'] = math.exp(-((t - 0.10) / 0.06) ** 2)     # touch ripple at the tap
    s['think'] = 1.0 if t >= 0.1 else 0.0
    rate = 1.6 if t < 2.0 else (1.1 if t < 16.5 else 0.8)
    s['pulse_phase'] = (t - 0.1) * rate
    # uncertainty chips (mirror the calendar tabs)
    s['chip14'] = min(1, max(0, (t - 3.98) / 0.2)) * (1 - min(1, max(0, (t - 12.0) / 0.4)))
    s['chip16'] = min(1, max(0, (t - 4.92) / 0.2)) * (1 - min(1, max(0, (t - 12.0) / 0.4)))
    # 16.5-21.1 "uncertain": the orb alternates blue/orange, then a question mark (guess or ask)
    s['uncertain'] = min(1, max(0, (t - 16.6) / 0.3)) * (1 - min(1, max(0, (t - 21.3) / 0.4)))
    s['ask'] = min(1, max(0, (t - 20.0) / 0.25)) * (1 - min(1, max(0, (t - 21.3) / 0.4)))
    return s


def draw_phone(t, W=600, H=1306):
    st = phone_state(t)
    im = Image.new('RGB', (W, H), (12, 18, 38))
    d = ImageDraw.Draw(im, 'RGBA')
    # subtle top gradient + status bar dots (no text)
    for y in range(0, 160):
        a = int(40 * (1 - y / 160))
        d.line([(0, y), (W, y)], fill=(40, 60, 110, a))
    d.rounded_rectangle([W / 2 - 60, 26, W / 2 + 60, 40], radius=7, fill=(0, 0, 0, 255))
    # Meera's message bubble (right): कल in the ambiguous yellow
    bx0, by0, bx1, by1 = W * 0.42, H * 0.075, W * 0.92, H * 0.185
    d.rounded_rectangle([bx0, by0, bx1, by1], radius=46, fill=(36, 52, 92, 255))
    center_text(d, ((bx0 + bx1) / 2, (by0 + by1) / 2 + 4), 'कल', font(118), YELLOW)
    # tick marks (sent)
    for k in range(2):
        x = bx1 - 64 + k * 16
        d.line([(x, by1 - 26), (x + 8, by1 - 16), (x + 22, by1 - 38)], fill=(117, 216, 255, 255), width=5)
    # AI orb (left-centre) with cyan pulse
    ox, oy = W * 0.30, H * 0.315
    R = 74
    ph = st['pulse_phase']
    col = CYAN
    if st['uncertain'] > 0:
        k = 0.5 + 0.5 * math.sin(t * 2 * math.pi * 0.9)
        unc = st['uncertain']
        mixc = tuple(int(BLUE[i] * k + ORANGE[i] * (1 - k)) for i in range(3))
        col = tuple(int(CYAN[i] * (1 - unc) + mixc[i] * unc) for i in range(3))
    if st['think']:
        for j in range(3):
            f = (ph + j / 3) % 1.0
            r = R * (1.0 + 1.6 * f)
            a = int(200 * (1 - f) ** 1.6)
            d.ellipse([ox - r, oy - r, ox + r, oy + r], outline=col + (a,), width=int(10 * (1 - f) + 3))
    glow = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gl = 0.75 + 0.25 * math.sin(ph * 2 * math.pi)
    gd.ellipse([ox - R * 1.25, oy - R * 1.25, ox + R * 1.25, oy + R * 1.25], fill=col + (int(150 * gl),))
    glow = glow.filter(ImageFilter.GaussianBlur(26))
    im.paste(glow, (0, 0), glow)
    d = ImageDraw.Draw(im, 'RGBA')
    d.ellipse([ox - R, oy - R, ox + R, oy + R], fill=(14, 30, 58, 255), outline=col + (255,), width=8)
    # inner sparkle: 4-point star
    s_ = R * 0.42 * (0.9 + 0.1 * math.sin(ph * 6.28))
    d.polygon([(ox, oy - s_), (ox + s_ * 0.22, oy - s_ * 0.22), (ox + s_, oy), (ox + s_ * 0.22, oy + s_ * 0.22),
               (ox, oy + s_), (ox - s_ * 0.22, oy + s_ * 0.22), (ox - s_, oy), (ox - s_ * 0.22, oy - s_ * 0.22)], fill=col + (255,))
    # typing dots under the orb
    for k in range(3):
        a = 0.35 + 0.65 * max(0, math.sin((t * 3.2 - k * 0.35) * math.pi))
        x = ox - 40 + k * 40
        d.ellipse([x - 11, oy + R + 52 - 11, x + 11, oy + R + 52 + 11], fill=(200, 230, 255, int(255 * a)))
    # chips १४ ? / १६ ? (only digits and a question mark)
    for key, val, cx, colc in (('chip14', '१४?', W * 0.30, BLUE), ('chip16', '१६?', W * 0.70, ORANGE)):
        a = st[key]
        if a > 0:
            y = H * 0.50 + 30 * (1 - a)
            d.rounded_rectangle([cx - 104, y - 56, cx + 104, y + 56], radius=56, fill=(24, 36, 70, int(255 * a)), outline=colc + (int(255 * a),), width=6)
            center_text(d, (cx, y + 2), val, font(84), colc + (int(255 * a),))
    if st['ask'] > 0:
        a = st['ask']
        cx, cy = ox + R * 1.55, oy - R * 1.05
        d.ellipse([cx - 52, cy - 52, cx + 52, cy + 52], fill=(255, 255, 255, int(235 * a)))
        center_text(d, (cx, cy + 3), '?', font(80), (14, 30, 58, int(255 * a)))
    # shot 1: the two dates flip in opposite directions (split-flap): १४ rolls up, १६ rolls down
    if t < 2.05:
        a = min(1.0, max(0.0, (t - 0.25) / 0.2)) * (1 - min(1.0, max(0.0, (t - 1.9) / 0.15)))
        if a > 0:
            for val, cx, colc, sgn in (('१४', W * 0.30, BLUE, 1), ('१६', W * 0.70, ORANGE, -1)):
                ph_ = ((t - 0.25) * 1.9 + (0.5 if sgn < 0 else 0.0)) % 1.0
                sq = abs(math.cos(math.pi * ph_))
                y = H * 0.50 - sgn * 26 * math.sin(math.pi * ph_)
                card = Image.new('RGBA', (220, 128), (0, 0, 0, 0))
                cd = ImageDraw.Draw(card)
                cd.rounded_rectangle([4, 4, 216, 124], radius=26, fill=(24, 36, 70, 255), outline=colc + (255,), width=6)
                center_text(cd, (110, 66), val, font(88), colc + (255,))
                hh = max(2, int(128 * sq))
                card = card.resize((220, hh))
                ca = card.split()[-1].point(lambda v: int(v * a))
                card.putalpha(ca)
                im.paste(card, (int(cx - 110), int(y - hh / 2)), card)
        d = ImageDraw.Draw(im, 'RGBA')
    # tap ripple
    if st['tap'] > 0.01:
        a = st['tap']
        r = 40 + 80 * (1 - a)
        d.ellipse([W * 0.67 - r, H * 0.13 - r, W * 0.67 + r, H * 0.13 + r], outline=(255, 255, 255, int(160 * a)), width=6)
    return im


def phone_sequence(out):
    os.makedirs(os.path.join(out, 'phone'), exist_ok=True)
    first = None
    for f in range(1, C.FRAMES + 1):
        p = os.path.join(out, 'phone', f'phone_{f:04d}.png')
        if not os.path.exists(p):
            draw_phone((f - 1) / C.FPS).save(p, compress_level=3)
        first = first or p
    return {'phone_first': first}


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    paths = {}
    paths.update(calendar_cards(out))
    paths.update(outside_view(out))
    paths.update(phone_sequence(out))
    import json
    json.dump(paths, open(os.path.join(out, 'textures.json'), 'w'), indent=1)
    print(json.dumps(paths, indent=1))


if __name__ == '__main__':
    main()
