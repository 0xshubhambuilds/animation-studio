"""Contact sheet of PNG frames/stills with time labels. usage: python sheet.py OUT.jpg COLS IMG1 IMG2 ..."""
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFont


def main():
    out, cols = sys.argv[1], int(sys.argv[2])
    files = sys.argv[3:]
    ims = [Image.open(f).convert('RGB') for f in files]
    w = 270
    h = int(ims[0].height * w / ims[0].width)
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * w, rows * (h + 22)), (20, 20, 24))
    d = ImageDraw.Draw(sheet)
    try:
        f = ImageFont.truetype('/usr/share/fonts/dejavu/DejaVuSans.ttf', 14)
    except OSError:
        f = ImageFont.load_default()
    for i, (im, fn) in enumerate(zip(ims, files)):
        x, y = (i % cols) * w, (i // cols) * (h + 22)
        sheet.paste(im.resize((w, h), Image.LANCZOS), (x, y + 22))
        m = re.search(r't(\d+\.\d+)', os.path.basename(fn)) or re.search(r'f(\d+)', os.path.basename(fn))
        label = os.path.basename(fn)[:-4] if not m else (f't={m.group(1)}s' if 't' in m.group(0) else f'f{m.group(1)}')
        d.text((x + 6, y + 3), label, fill=(230, 230, 230), font=f)
    sheet.save(out, quality=88)
    print(out, sheet.size)


if __name__ == '__main__':
    main()
