"""Contact sheet: labelled thumbnails of PNG stills or of frames pulled from an MP4.
python sheet.py stills <dir> <out.jpg> <cols>         (uses every fNNNN.png in dir, in order)
python sheet.py video <mp4> <out.jpg> <cols> <f1> <f2> ...  (frames decoded from the video)
"""
import json, pathlib, subprocess, sys
from PIL import Image, ImageDraw, ImageFont
HERE = pathlib.Path(__file__).resolve().parent
FF = '/root/.cache/cancel/tools/bin/ffmpeg'
FONT = str(HERE.parents[2] / 'studio/public/cancel/fonts/Overpass-Variable.ttf')
mode, src, out, cols = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
beats = json.load(open(HERE / 'beats.json')) if (HERE / 'beats.json').exists() else []
def beat(f):
    for b in beats:
        if b['a'] <= f < b['b']:
            return b['id'] + '  ' + b['beat']
    return ''
items = []
if mode == 'stills':
    for p in sorted(pathlib.Path(src).glob('f*.png')):
        items.append((int(p.stem[1:]), Image.open(p).convert('RGB')))
else:
    for f in map(int, sys.argv[5:]):
        raw = subprocess.run([FF, '-v', 'error', '-i', src, '-vf', f'select=eq(n\\,{f})', '-vframes', '1', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True).stdout
        items.append((f, Image.frombytes('RGB', (1080, 1920), raw)))
cw, ch = 270, 480
rows = (len(items) + cols - 1) // cols
pad, lab = 10, 64
sheet = Image.new('RGB', (cols * (cw + pad) + pad, rows * (ch + lab + pad) + pad), (16, 22, 40))
d = ImageDraw.Draw(sheet)
f1 = ImageFont.truetype(FONT, 22); f1.set_variation_by_axes([800])
f2 = ImageFont.truetype(FONT, 17); f2.set_variation_by_axes([600])
for k, (f, im) in enumerate(items):
    x = pad + (k % cols) * (cw + pad); y = pad + (k // cols) * (ch + lab + pad)
    sheet.paste(im.resize((cw, ch), Image.LANCZOS), (x, y))
    d.text((x + 4, y + ch + 4), f'f{f:04d}  {f/30:05.2f}s', font=f1, fill=(255, 214, 80))
    d.text((x + 4, y + ch + 32), beat(f)[:34], font=f2, fill=(230, 236, 250))
sheet.save(out, quality=92)
print(out, sheet.size)
