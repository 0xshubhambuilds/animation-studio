"""Caption groups for the burned-in word-by-word captions, split by measured width so every group is one line.

python captions.py   ->  ../../../studio/src/episodes/cancel/captions.json
A group breaks at sentence punctuation, at a narration line change, or when the next word would push the line past
MAXW pixels at the caption size (Overpass Black 84 px, letter-spacing 1, 22 px word gap).
"""
import json, pathlib
from PIL import ImageFont
HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
MAXW, SIZE, GAP = 800, 84, 22
font = ImageFont.truetype(str(ROOT / 'studio/public/cancel/fonts/Overpass-Variable.ttf'), SIZE)
font.set_variation_by_axes([900])
words = json.load(open(ROOT / 'studio/src/episodes/cancel/words.json'))
wd = lambda w: font.getlength(w.upper()) + len(w)
groups, cur = [], []
for w in words:
    if cur:
        width = sum(wd(x['w']) for x in cur + [w]) + GAP * len(cur)
        if width > MAXW or cur[-1]['line'] != w['line'] or len(cur) >= 5:
            groups.append(cur); cur = []
    cur.append(w)
    if any(c in w['p'] for c in '.,:;—!?'):
        groups.append(cur); cur = []
if cur:
    groups.append(cur)
out = [{'words': [x['i'] for x in g], 'width_px': round(sum(wd(x['w']) for x in g) + GAP * (len(g) - 1)), 'text': ' '.join(x['w'] for x in g)} for g in groups]
json.dump(out, open(ROOT / 'studio/src/episodes/cancel/captions.json', 'w'), indent=0)
print(len(out), 'groups; widest', max(g['width_px'] for g in out), 'px:', max(out, key=lambda g: g['width_px'])['text'])
