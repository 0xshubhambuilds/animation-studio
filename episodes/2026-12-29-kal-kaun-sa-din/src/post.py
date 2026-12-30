"""Post: upscale the 900x1600 renders to 1080x1920 (Lanczos + light sharpen), add a gentle grade/grain, burn in
the Hindi captions (Noto Sans Devanagari Bold, white, dark-navy outline, colour-coded कल words), encode.

usage:
  python post.py captions OUT_DIR            # caption PNGs (one per cue) + caption_boxes.json
  python post.py compose FRAMES OUT_DIR CAPS_DIR   # 840 final PNG frames (skips frames not rendered yet)
  python post.py encode OUT_DIR AUDIO.wav OUT.mp4
"""
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cues as C  # noqa: E402

FONT = os.path.join(os.path.dirname(HERE), 'fonts', 'NotoSansDevanagari-Bold.ttf')
W, H = 1080, 1920
SAFE = dict(top=180, bottom=360, left=100, right=160)
FF = os.environ.get('FFMPEG', 'ffmpeg')


def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def caption_box(text_runs, size):
    f = ImageFont.truetype(FONT, size, layout_engine=ImageFont.Layout.RAQM)
    return f


def layout_lines(words, f, maxw):
    """Greedy wrap into at most 2 balanced lines (by measured width)."""
    def width(ws):
        return f.getlength(' '.join(ws), language='hi')
    if width(words) <= maxw:
        return [words]
    best = None
    for k in range(1, len(words)):
        a, b = words[:k], words[k:]
        wa, wb = width(a), width(b)
        if max(wa, wb) <= maxw:
            score = abs(wa - wb)
            if best is None or score < best[0]:
                best = (score, [a, b])
    return best[1] if best else None


def render_caption(i, ph):
    words = ph['text'].split()
    cols = {k: rgb(c) for k, c in C.COLOURS.get(i, [])}
    maxw = W - SAFE['left'] - SAFE['right'] - 48
    size = 84
    while True:
        f = ImageFont.truetype(FONT, size, layout_engine=ImageFont.Layout.RAQM)
        lines = layout_lines(words, f, maxw)
        if lines is not None:
            break
        size -= 4
    stroke = max(6, size // 11)
    asc, desc = f.getmetrics()
    line_h = int((asc + desc) * 1.06)
    img = Image.new('RGBA', (W, line_h * len(lines) + 2 * stroke + 40), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    navy = rgb(C.NAVY)
    boxes = []
    k = 0
    y = stroke + 10
    for ln in lines:
        full = ' '.join(ln)
        lw = f.getlength(full, language='hi')
        x0 = SAFE['left'] + (maxw - lw) / 2 + 24
        x = x0
        space = f.getlength(' ', language='hi')
        for w in ln:
            col = cols.get(k, rgb(C.WHITE))
            d.text((x, y), w, font=f, fill=col + (255,), stroke_width=stroke, stroke_fill=navy + (255,), language='hi')
            bb = d.textbbox((x, y), w, font=f, stroke_width=stroke, language='hi')
            boxes.append(bb)
            x += f.getlength(w, language='hi') + space
            k += 1
        y += line_h
    # soft drop shadow for depth on bright frames
    sh = Image.new('RGBA', img.size, (0, 0, 0, 0))
    sh.paste((8, 12, 30, 150), (0, 0), img.split()[-1])
    sh = sh.filter(ImageFilter.GaussianBlur(6))
    out = Image.new('RGBA', img.size, (0, 0, 0, 0))
    out.alpha_composite(sh, (0, 5))
    out.alpha_composite(img)
    bbox = out.getbbox()
    return out, size, len(lines), boxes, bbox


def captions(outdir):
    os.makedirs(outdir, exist_ok=True)
    meta = []
    for i, ph in enumerate(C.PHRASES):
        im, size, nl, boxes, bbox = render_caption(i, ph)
        # bottom of the caption block sits just inside the bottom safe line (clear of the calendar)
        y_bottom = H - SAFE['bottom'] - 12
        y = y_bottom - im.height
        p = os.path.join(outdir, f'cap_{i:02d}.png')
        im.save(p)
        meta.append({'i': i, 't0': ph['t0'], 't1': ph['t1'], 'text': ph['text'], 'png': p, 'y': y, 'size': size,
                     'lines': nl, 'bbox_abs': [bbox[0], bbox[1] + y, bbox[2], bbox[3] + y]})
        bx = meta[-1]['bbox_abs']
        ok = bx[0] >= SAFE['left'] and bx[2] <= W - SAFE['right'] and bx[1] >= SAFE['top'] and bx[3] <= H - SAFE['bottom']
        meta[-1]['inside_safe'] = bool(ok)
        print(f"cap {i:2d} size {size} lines {nl} bbox {bx} safe={'OK' if ok else 'FAIL'}  {ph['text']}")
    json.dump(meta, open(os.path.join(outdir, 'captions.json'), 'w'), ensure_ascii=False, indent=1)
    return meta


def cap_alpha(t, t0, t1, fade=0.08):
    if t < t0 or t >= t1:
        return 0.0
    a = min(1.0, (t - t0) / fade)
    if t1 < C.DUR - 0.01:
        a = min(a, (t1 - t) / 0.06) if t1 - t < 0.06 else a
    return max(0.0, min(1.0, a))


def compose(frames_dir, outdir, capdir):
    os.makedirs(outdir, exist_ok=True)
    meta = json.load(open(os.path.join(capdir, 'captions.json')))
    caps = [(m, Image.open(m['png']).convert('RGBA')) for m in meta]
    yy, xx = np.mgrid[0:H, 0:W]
    vig = 1 - 0.16 * (((xx - W / 2) / (W / 2)) ** 2 * 0.6 + ((yy - H * 0.46) / (H / 2)) ** 2 * 0.8) ** 1.2
    vig = np.clip(vig, 0.78, 1.0).astype(np.float32)[..., None]
    missing = []
    for f in range(1, C.FRAMES + 1):
        out = os.path.join(outdir, f'f{f:04d}.png')
        if os.path.exists(out):
            continue
        src_path = os.path.join(frames_dir, f'f{f:04d}.png')
        if not os.path.exists(src_path):      # not rendered yet: compose what exists, the rest on the next run
            missing.append(f)
            continue
        rng = np.random.default_rng(3 + f)    # grain seeded per frame, so re-composing a subset is reproducible
        t = (f - 1) / C.FPS
        src = Image.open(src_path)
        arr16 = np.asarray(src).astype(np.float32)
        scale = 65535.0 if arr16.max() > 255 else 255.0
        im = Image.fromarray(np.clip(arr16 / scale * 255.0 + 0.5, 0, 255).astype(np.uint8))
        if im.size != (W, H):
            im = im.resize((W, H), Image.LANCZOS)
            im = im.filter(ImageFilter.UnsharpMask(radius=1.2, percent=35, threshold=2))
        a = np.asarray(im).astype(np.float32)
        a = a * vig
        g = rng.normal(0, 2.2, (H // 2, W // 2, 1)).astype(np.float32)
        g = np.repeat(np.repeat(g, 2, 0), 2, 1)
        a = np.clip(a + g, 0, 255).astype(np.uint8)
        im = Image.fromarray(a).convert('RGBA')
        for m, cim in caps:
            al = cap_alpha(t, m['t0'], m['t1'])
            if al > 0:
                c = cim if al >= 0.999 else Image.fromarray((np.asarray(cim) * np.array([1, 1, 1, al])).astype(np.uint8))
                im.alpha_composite(c, (0, m['y']))
        im.convert('RGB').save(out, compress_level=2)
        if f % 120 == 0:
            print('composed', f, flush=True)
    if missing:
        print(f'not rendered yet, skipped: {len(missing)} frames ({missing[0]}..{missing[-1]})')


def encode(outdir, audio, mp4):
    cmd = [FF, '-hide_banner', '-loglevel', 'error', '-y', '-framerate', '30', '-start_number', '1',
           '-i', os.path.join(outdir, 'f%04d.png'), '-i', audio,
           '-map', '0:v', '-map', '1:a', '-c:v', 'libx264', '-preset', 'slow', '-crf', '15', '-tune', 'animation',
           '-profile:v', 'high', '-level', '4.2', '-pix_fmt', 'yuv420p', '-g', '60', '-keyint_min', '60',
           '-maxrate', '24M', '-bufsize', '48M',
           '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv',
           '-c:a', 'aac', '-b:a', '256k', '-ar', '48000', '-ac', '2',
           '-frames:v', str(C.FRAMES), '-t', f'{C.DUR:.3f}', '-movflags', '+faststart',
           '-metadata', 'title=AI aur kal (Hindi premium 3D) - Dusk',
           mp4]
    subprocess.run(cmd, check=True)
    print('encoded', mp4)


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'captions':
        captions(sys.argv[2])
    elif cmd == 'compose':
        compose(sys.argv[2], sys.argv[3], sys.argv[4])
    elif cmd == 'encode':
        encode(sys.argv[2], sys.argv[3], sys.argv[4])
