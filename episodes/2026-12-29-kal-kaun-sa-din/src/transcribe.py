"""Transcribe a WAV/MP4 with faster-whisper large-v3 (Hindi) and check it word by word against the script.

usage: python transcribe.py MEDIA OUT_JSON [--model large-v3]

Two passes, each covering the whole 28 s:
  * per phrase: each of the 15 caption cues on its own (no cross-line context) -> OUT.phrases.json
  * per line:   each of the brief's 8 timed VO lines, with word timestamps -> OUT_JSON (every script word with
                the onset Whisper heard, absolute time in the file)
A single 28 s pass is not used: with no pause longer than ~0.45 s Whisper's long-form decoding collapsed after
~17 s and invented words, which says nothing about the audio.

Matching: spelling variants Whisper writes for the same spoken word are normalised (nukta, chandrabindu vs
anusvara, ZWJ, 'AI' for 'एआई', dropped candra); a heard word counts when it is >= 0.75 similar to the script
word. Word boundaries Whisper moves are matched too: one script word heard as two ("धो उंगा") or two script words
heard as one ("माने" for "माँ ने": same sounds, Whisper picks either spelling depending on the context window).
Those cases are labelled 'split' / 'merged' in the report.
"""
import json, os, re, subprocess, sys, unicodedata, difflib, pathlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cues as C  # noqa: E402

FF = os.environ.get('FFMPEG', 'ffmpeg')
SIM = 0.75


def norm(w):
    w = unicodedata.normalize('NFC', w)
    w = re.sub(r'[\u200c\u200d‘’“”"\'!?,।.\-–—:;]', '', w).strip().lower()
    w = w.replace('ai', 'एआई').replace('a.i', 'एआई')
    w = w.replace('\u093c', '')                 # nukta: फ़ == फ
    w = w.replace('\u0901', '\u0902')           # chandrabindu == anusvara
    w = w.replace('ॉ', 'ो')                     # कॉ ~ को (Whisper often drops the candra)
    return w


def sim(a, b):
    return difflib.SequenceMatcher(a=a, b=b).ratio()


def align(script, heard):
    """script: list of words; heard: list of (word, onset or None). Returns one row per script word:
    {'script', 'heard', 's', 'match'} with match in equal / close / split / merged / missing."""
    sw = [norm(w) for w in script]
    hw = [norm(h[0]) for h in heard]
    rows = [None] * len(sw)
    sm = difflib.SequenceMatcher(a=sw, b=hw, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            for d in range(i2 - i1):
                rows[i1 + d] = dict(script=script[i1 + d], heard=heard[j1 + d][0], s=heard[j1 + d][1], match='equal')
            continue
        i, j = i1, j1
        while i < i2:
            best = None
            if j < j2:
                best = ('close', sim(sw[i], hw[j]), 1, 1)
            if j + 1 < j2:
                r = sim(sw[i], hw[j] + hw[j + 1])
                if r > (best[1] if best else 0):
                    best = ('split', r, 1, 2)
            if i + 1 < i2 and j < j2:
                r = sim(sw[i] + sw[i + 1], hw[j])
                if r > (best[1] if best else 0):
                    best = ('merged', r, 2, 1)
            if best and best[1] >= SIM:
                kind, r, ni, nj = best
                text = ' '.join(h[0] for h in heard[j:j + nj])
                for d in range(ni):
                    rows[i + d] = dict(script=script[i + d], heard=text, s=heard[j][1], match=kind)
                i += ni
                j += nj
            else:
                rows[i] = dict(script=script[i], heard=None, s=None, match='missing')
                i += 1
    return rows


def window(x, sr, t0, t1, path):
    import numpy as np
    import soundfile as sf
    a, b = max(0, int(t0 * sr)), min(len(x), int(t1 * sr))
    pad = np.zeros(int(0.3 * sr), np.float32)
    sf.write(path, np.concatenate([pad, x[a:b], pad]), sr)


def per_phrase(m, x, sr, tmp):
    """Each caption cue on its own (no cross-line context)."""
    res = []
    for i, p in enumerate(C.PHRASES):
        window(x, sr, p['t0'] - 0.03, p['t1'] + 0.03, tmp)
        segs, _ = m.transcribe(str(tmp), language='hi', beam_size=5, condition_on_previous_text=False)
        heard = ' '.join(s.text.strip() for s in segs)
        rows = align(p['text'].split(), [(w, None) for w in heard.split() if norm(w)])
        ok = sum(r['match'] != 'missing' for r in rows)
        res.append({'i': i, 'window': [p['t0'], p['t1']], 'script': p['text'], 'heard': heard, 'words': len(rows),
                    'matched': ok, 'boundary_moves': [r for r in rows if r['match'] in ('split', 'merged')]})
        print(f'  p{i:02d} {p["t0"]:5.2f}-{p["t1"]:5.2f} {ok}/{len(rows)}  script: {p["text"]}  |  heard: {heard}')
    print(f'per-phrase total: {sum(r["matched"] for r in res)}/{sum(r["words"] for r in res)}')
    return res


def per_line(m, x, sr, tmp):
    """The brief's 8 timed lines (contiguous 0-28 s), word timestamps -> every script word with its heard onset."""
    rows_all, segs_all = [], []
    for li, (t0, t1) in enumerate(C.LINES):
        phr = [(i, p) for i, p in enumerate(C.PHRASES) if t0 - 1e-6 <= p['t0'] < t1 - 1e-6]
        script = [(i, k, w) for i, p in phr for k, w in enumerate(p['text'].split())]
        window(x, sr, t0 - 0.03, t1 + 0.03, tmp)
        segs, _ = m.transcribe(str(tmp), language='hi', beam_size=5, word_timestamps=True,
                               condition_on_previous_text=False)
        heard = []
        off = t0 - 0.03 - 0.3
        for s in segs:
            segs_all.append({'line': li, 'start': round(s.start + off, 2), 'end': round(s.end + off, 2), 'text': s.text.strip()})
            for w in (s.words or []):
                if norm(w.word):
                    heard.append((w.word.strip(), round(w.start + off, 3)))
        rows = align([w for _, _, w in script], heard)
        for (i, k, w), r in zip(script, rows):
            r.update(line=li, phrase=i, k=k)
            rows_all.append(r)
        ok = sum(r['match'] != 'missing' for r in rows)
        print(f'  line {li} {t0:5.2f}-{t1:5.2f} {ok}/{len(rows)}  heard: {" ".join(h[0] for h in heard)}')
    matched = sum(r['match'] != 'missing' for r in rows_all)
    print(f'per-line total: {matched}/{len(rows_all)}')
    return rows_all, segs_all, matched


def main():
    import soundfile as sf
    media, out = sys.argv[1], pathlib.Path(sys.argv[2])
    model = sys.argv[sys.argv.index('--model') + 1] if '--model' in sys.argv else 'large-v3'
    wav = out.with_suffix('.16k.wav')
    subprocess.run([FF, '-v', 'error', '-y', '-i', media, '-map', '0:a:0', '-ac', '1', '-ar', '16000', str(wav)], check=True)
    from faster_whisper import WhisperModel
    m = WhisperModel(model, device='cpu', compute_type='int8', cpu_threads=int(os.environ.get('WHISPER_THREADS', 8)),
                     download_root=os.environ.get('WHISPER_DIR', '/projects/sandbox/.work/models'))
    x, sr = sf.read(str(wav), dtype='float32')
    tmp = out.parent / f'{out.stem}.win.wav'
    phrases = per_phrase(m, x, sr, tmp)
    out.with_suffix('.phrases.json').write_text(json.dumps(phrases, ensure_ascii=False, indent=1))
    rows, segs, matched = per_line(m, x, sr, tmp)
    tmp.unlink(missing_ok=True)
    res = {'model': model, 'language': 'hi', 'script_words': len(rows), 'matched_words_per_line': matched,
           'matched_words_per_phrase': sum(p['matched'] for p in phrases), 'segments': segs, 'rows': rows}
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1))
    for r in rows:
        if r['match'] not in ('equal', 'close'):
            print('  NOTE', r)


if __name__ == '__main__':
    main()
