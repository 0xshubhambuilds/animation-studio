"""Deliverables: copy final MP4, split into numbered parts with a manifest (sizes, SHA-256, reassembly command),
verify reassembly, build the labelled contact sheet.

usage: PYTHONPATH=prod python deliver.py FINAL.mp4 EPISODE_DIR
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = '/projects/sandbox/.scratch'
NAME = 'ek-din-teri-raahon-mein-voxel-premium.mp4'
PART = 5_000_000


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def split(mp4, ep):
    pdir = os.path.join(ep, 'parts')
    os.makedirs(pdir, exist_ok=True)
    for f in os.listdir(pdir):
        os.remove(os.path.join(pdir, f))
    data = open(mp4, 'rb').read()
    parts = []
    for i in range(0, len(data), PART):
        fn = f'{NAME}.part{i // PART + 1:03d}'
        with open(os.path.join(pdir, fn), 'wb') as f:
            f.write(data[i:i + PART])
        parts.append({'file': fn, 'bytes': len(data[i:i + PART]), 'sha256': sha(os.path.join(pdir, fn))})
    full = sha(mp4)
    cmd = f'cat {NAME}.part??? > {NAME} && sha256sum {NAME}'
    # verify reassembly
    re_path = os.path.join(ROOT, 'ek', 'reassembled.mp4')
    subprocess.run(f'cd "{pdir}" && cat {NAME}.part??? > "{re_path}"', shell=True, check=True)
    re_sha = sha(re_path)
    man = {'file': NAME, 'bytes': len(data), 'sha256': full, 'part_size_bytes': PART, 'part_count': len(parts),
           'parts': parts, 'total_part_bytes': sum(p['bytes'] for p in parts), 'reassemble': cmd,
           'reassembly_verified': re_sha == full, 'reassembled_sha256': re_sha}
    json.dump(man, open(os.path.join(pdir, 'manifest.json'), 'w'), indent=1)
    lines = [f'# Parts manifest: {NAME}', '',
             f'- Original file: `{NAME}`, {len(data):,} bytes',
             f'- Original SHA-256: `{full}`',
             f'- Parts: {len(parts)} (each {PART:,} bytes except the last)',
             f'- Total size of all parts: {man["total_part_bytes"]:,} bytes', '',
             '| # | File | Bytes | SHA-256 |', '|---|---|---|---|']
    for k, p in enumerate(parts, 1):
        lines.append(f'| {k} | `{p["file"]}` | {p["bytes"]:,} | `{p["sha256"]}` |')
    lines += ['', '## Reassemble', '', 'Run this inside the `parts/` folder:', '', '```bash', cmd, '```', '',
              f'The printed hash must equal `{full}`.', '',
              f'Reassembly check: {"passed" if man["reassembly_verified"] else "FAILED"}. The parts were joined '
              f'with the command above and the result hashed to `{re_sha}`.', '']
    open(os.path.join(pdir, 'MANIFEST.md'), 'w').write('\n'.join(lines))
    os.remove(re_path)
    return man


def contact_sheet(ep):
    import timeline as TL
    picks = [(0, 'first frame 0:00.00'), (45, 'block-by-block build'), (128, 'girl assembles'),
             (232, 'dupatta cloth (wind)'), (285, 'the painting'), (318, 'morph midpoint'), (420, 'the bell'),
             (560, 'the ride'), (690, 'ride, wide'), (830, 'into the sunset'), (930, 'painting re-formed'),
             (1004, 'last frame 0:33.47')]
    W, H = 360, 640
    cols = 6
    rows = (len(picks) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * W, rows * (H + 34)), (14, 12, 16))
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype('/usr/share/fonts/dejavu/DejaVuSans.ttf', 17)
    except OSError:
        font = ImageFont.load_default()
    for k, (fi, label) in enumerate(picks):
        im = Image.open(f'{ROOT}/ek/render/f{fi:05d}.png').convert('RGB').resize((W, H), Image.LANCZOS)
        x, y = (k % cols) * W, (k // cols) * (H + 34)
        sheet.paste(im, (x, y))
        d.text((x + 8, y + H + 7), f'f{fi}  {fi / TL.FPS:5.2f}s  {label}', fill=(235, 225, 210), font=font)
    out = os.path.join(ep, 'contact-sheet.png')
    sheet.save(out)
    return out, picks


def main():
    mp4, ep = sys.argv[1], sys.argv[2]
    os.makedirs(ep, exist_ok=True)
    dst = os.path.join(ep, NAME)
    if os.path.abspath(mp4) != os.path.abspath(dst):
        shutil.copyfile(mp4, dst)
    man = split(dst, ep)
    cs, picks = contact_sheet(ep)
    print(json.dumps({'mp4': dst, 'sha256': man['sha256'], 'bytes': man['bytes'], 'parts': man['part_count'],
                      'reassembly_verified': man['reassembly_verified'], 'contact_sheet': cs}, indent=1))


if __name__ == '__main__':
    main()
