"""Lays the 16 narration takes on the 90 s timeline, decodes them into one voice stem, and writes
build/timeline.json: global word times, caption groups (word-by-word), and named cue times for the shots.

Gaps are dramatic beats (the picture plays a rewind, a slip, a flown backcloth in each one)."""
import json
import re
import subprocess
import sys

import numpy as np

sys.path.insert(0, str(__import__('pathlib').Path(__file__).parent))
from core import BUILD, FPS, font, text_width  # noqa: E402

FFMPEG = '/projects/sandbox/.bin/ffmpeg'
SR = 48000
DUR = 90.0
VO_START = 1.0                       # first word of line 1
# pause after each line (s): what the picture does in it is in shots.py
GAPS = [1.3, 1.8, 1.4, 1.7, 1.4, 1.6, 1.8, 1.6, 2.6, 2.0, 1.2, 2.0, 1.4, 1.6, 1.2]
END_CARD_DELAY = 0.45                # after the last word ("choose")


def decode(path):
    raw = subprocess.run([FFMPEG, '-v', 'error', '-i', str(path), '-af', 'aresample=48000:resampler=soxr:precision=28',
                          '-ac', '1', '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def norm_word(w):
    return re.sub(r"[^\w'-]", '', w).lower()


def build():
    meta = json.load(open(BUILD / 'vo' / 'tts.json'))
    lines = meta['lines']
    assert len(GAPS) == len(lines) - 1
    voice = np.zeros(int(DUR * SR), np.float32)
    words, out_lines = [], []
    t_first = VO_START
    # the script's own tokens, with their punctuation, so captions show the VO exactly as written
    for li, L in enumerate(lines):
        b = L['bounds']
        clip = decode(BUILD / 'vo' / f"l{L['i']:02d}.mp3")
        clip_start = t_first - b[0]['s']             # place the clip so its first word lands on t_first
        i0 = int(round(clip_start * SR))
        voice[i0:i0 + len(clip)] += clip[:max(0, len(voice) - i0)]
        toks = L['text'].split()
        # merge em-dash tokens into the previous word's punctuation
        disp = []
        for tok in toks:
            if tok in ('—', '-', '–') and disp:
                disp[-1] = disp[-1] + ' —'
            else:
                disp.append(tok)
        assert len(disp) == len(b), (L['text'], len(disp), len(b))
        for k, (bw, dw) in enumerate(zip(b, disp)):
            assert norm_word(dw.replace(' —', '')) == norm_word(bw['w']), (dw, bw['w'])
            words.append({'line': L['i'], 'k': k, 'w': dw, 's': round(clip_start + bw['s'], 4),
                          'e': round(clip_start + bw['e'], 4)})
        t_last = clip_start + b[-1]['e']
        out_lines.append({'i': L['i'], 'text': L['text'], 'clip_start': round(clip_start, 4),
                          's': round(t_first, 4), 'e': round(t_last, 4)})
        if li < len(GAPS):
            t_first = t_last + GAPS[li]
    # ---------------------------------------------------------------- onset correction (measured on the stem)
    # edge-tts reports each take's first word ~0.2 s before it is heard, and every boundary sits ~0.05 s early
    # (MP3 decoder delay). Use the measured acoustic onset for line-initial words and shift the rest by 0.05 s.
    hop = int(0.005 * SR)
    env = np.sqrt(np.convolve(voice ** 2, np.ones(hop * 2) / (hop * 2), mode='same'))[::hop]
    edb = 20 * np.log10(env + 1e-9)
    DEC = 0.05
    for w in words:
        if w['k'] == 0:
            a = int((w['s'] - 0.05) / 0.005)
            b = int((w['s'] + 0.5) / 0.005)
            k = int(np.argmax(edb[a:b] > -38))
            w['s_tts'] = w['s']
            w['s'] = round((a + k) * 0.005, 4)
        else:
            w['s_tts'] = w['s']
            w['s'] = round(w['s'] + DEC, 4)
        w['e'] = round(w['e'] + DEC, 4)
    for L in out_lines:
        lw = [w for w in words if w['line'] == L['i']]
        L['s'], L['e'] = lw[0]['s'], lw[-1]['e']
    end_card = round(out_lines[-1]['e'] + END_CARD_DELAY, 3)

    # ---------------------------------------------------------------- caption groups: phrase-aware, 1-4 words
    MAXW = 720                                       # px at the caption size (inside SAFE, clear of the buttons)
    FUNC = {'a', 'an', 'the', 'and', 'her', 'to', 'is', 'she', 'of', 'on', 'into', 'while', 'had', 'it', 'will',
            'this', 'could', 'but', 'or', 'then', 'all', 'up', 'every', 'not', 'let', 'trust', 'wake', 'take'}

    def gcost(g):
        txt = ' '.join(x['w'] for x in g)
        if text_width(txt, 'serif', 70, 700) > MAXW or len(g) > 4:
            return 1e9
        last = re.sub(r"[^\w'-]", '', g[-1]['w']).lower()
        c = 0.0
        if re.search(r'[.,:;]$|—$', g[-1]['w']):
            c -= 2.0                                   # ends on punctuation: a natural break
        elif last in FUNC:
            c += 4.0                                   # never strand "the", "her", "a" at a line end
        dur = g[-1]['e'] - g[0]['s']
        if dur < 0.45:
            c += 1.5                                   # too quick to read
        if len(g) == 1 and not re.search(r'[.,:;]$', g[-1]['w']):
            c += 2.5
        c += 0.6 * abs(len(g) - 3)                     # about three words a card
        for x, y in zip(g, g[1:]):                     # a pause inside a card splits it
            if y['s'] - x['e'] > 0.36 and not re.search(r'[,:;]$', x['w']):
                c += 3.0
        return c

    merged = []
    by_line = {}
    for w in words:
        by_line.setdefault(w['line'], []).append(w)
    for ln, ws in by_line.items():
        n = len(ws)
        best = [0.0] + [1e18] * n
        back = [0] * (n + 1)
        for j in range(1, n + 1):
            for i in range(max(0, j - 4), j):
                if i > 0 and not re.search(r'[.,:;]$|—$', ws[i - 1]['w']) is None and False:
                    pass
                c = best[i] + gcost(ws[i:j])
                # a card may not run across a full stop, comma or dash inside it
                if any(re.search(r'[.,:;]$|—$', x['w']) for x in ws[i:j - 1]):
                    c += 6.0
                if c < best[j]:
                    best[j], back[j] = c, i
        cuts, j = [], n
        while j > 0:
            cuts.append((back[j], j))
            j = back[j]
        for i, j in reversed(cuts):
            merged.append(ws[i:j])
    cap = []
    for gi, g in enumerate(merged):
        s = g[0]['s'] - 0.05
        nxt = merged[gi + 1][0]['s'] - 0.05 if gi + 1 < len(merged) else end_card
        e = min(g[-1]['e'] + 0.4, nxt)
        cap.append({'s': round(s, 3), 'e': round(e, 3), 'words': [{'w': x['w'], 's': x['s'], 'e': x['e']} for x in g]})

    tl = {'fps': FPS, 'duration': DUR, 'frames': int(DUR * FPS), 'voice': meta['voice'], 'rate': meta['rate'],
          'vo_start': VO_START, 'gaps': GAPS, 'end_card': end_card, 'lines': out_lines, 'words': words, 'captions': cap}
    json.dump(tl, open(BUILD / 'timeline.json', 'w'), indent=1)
    import soundfile as sf
    sf.write(str(BUILD / 'voice.wav'), voice, SR, subtype='FLOAT')
    print(f"VO {out_lines[0]['s']:.2f} -> {out_lines[-1]['e']:.2f} s, end card {end_card:.2f} s, {len(words)} words, "
          f"{len(cap)} caption groups, peak {np.abs(voice).max():.3f}")
    for L in out_lines:
        print(f"  L{L['i']:02d} {L['s']:6.2f}-{L['e']:6.2f}  {L['text']}")
    return tl


def cue(tl, line, word_index=0, edge='s'):
    """Time of a word: cue(tl, 3, 2) is line 3's third word start."""
    for w in tl['words']:
        if w['line'] == line and w['k'] == word_index:
            return w[edge]
    raise KeyError((line, word_index))


if __name__ == '__main__':
    tl = build()
    for c in tl['captions']:
        print(f"  {c['s']:6.2f}-{c['e']:6.2f}  {' '.join(w['w'] for w in c['words'])}")
