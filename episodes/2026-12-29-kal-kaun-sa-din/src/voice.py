"""Samay VO: one edge-tts take per caption phrase, then fitted to the cue sheet without changing a word.

Voice: hi-IN-MadhurNeural (the repo's free edge-tts route; see bible/sharma-home/voice.md for why this is "Samay").
1. Synthesize each phrase (rate chosen per phrase so the natural read is close to its window).
2. Trim the take to the speech, keep the service's word boundaries.
3. Time-warp with rubberband (pitch preserved, never chipmunk) piecewise so anchor words land on their cue
   (e.g. 'धोए' on the 7.0 s calendar flick) and the phrase ends before the next cue. Ratios are clamped.
4. Lay every phrase on the 28.000 s clock at 48 kHz -> build/vo.wav + build/words.json.

usage: python voice.py BUILD_DIR [--fresh]
"""
import asyncio, hashlib, inspect, json, os, subprocess, sys, time, pathlib
import numpy as np
import soundfile as sf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cues as C  # noqa: E402

FF = os.environ.get('FFMPEG', 'ffmpeg')
VOICE = 'hi-IN-MadhurNeural'
SR = 48000
BASE_RATE = 12          # % faster than the voice's default: energetic, conversational
PITCH = {13: '+4Hz'}    # the mother's comeback a touch brighter (affectionate sarcasm); everything else +0Hz
MAX_SQUEEZE, MAX_STRETCH = 0.84, 1.12   # rubberband tempo-ratio limits (duration out / in)


def _patched_communicate():
    """The repo's rewind episode patch: ask the service for the 96 kb/s stream instead of 48 kb/s."""
    import edge_tts.communicate as cm
    src = inspect.getsource(cm)
    if 'audio-24khz-48kbitrate-mono-mp3' in src:
        src = src.replace('audio-24khz-48kbitrate-mono-mp3', 'audio-24khz-96kbitrate-mono-mp3')
        exec(compile(src, cm.__file__, 'exec'), cm.__dict__)
        # edge-tts 7.x converts bytes to ticks with bits per second (older versions used bytes per second)
        cm.MP3_BITRATE_BPS = 96_000 if cm.MP3_BITRATE_BPS == 48_000 else 96_000 // 8
    return cm


CM = _patched_communicate()


# Pronunciation help for the TTS input only (captions and words are unchanged): spelled normally, Madhur
# swallows the 'ऊ' of धोऊँगा (Whisper hears "धोंगा"/"धोँगा"). With the vowel written twice he holds it, and
# Whisper large-v3 heard "धोऊंगा" in all four test contexts (incl. 1.12x stretch). See qa/voice-tests.md.
# 'माँ ने' read at speed is heard as one word ("माने"); the anusvara spelling (same sound) keeps the two apart.
SAY = {'धोऊँगा': 'धोऊँऊँगा', 'माँ': 'मां'}
QUOTES = str.maketrans('', '', '‘’“”"')


def tts_text(text, say=None):
    say = {**SAY, **(say or {})}
    out = []
    for w in text.split():
        core = w.translate(QUOTES)
        bare = core.rstrip('।!?,')
        tail = core[len(bare):]
        out.append(say.get(bare, bare) + tail)
    return ' '.join(out)


def merge_bounds(bounds, text, say=None):
    """Map the service's word boundaries back onto the caption words (undo SAY splits)."""
    say = {**SAY, **(say or {})}
    want = [w.translate(QUOTES).rstrip('।!?,') for w in text.split()]
    b = [x for x in bounds if x['w'].strip()]
    out, j = [], 0
    for w in want:
        parts = say.get(w, w).split()
        grp = b[j:j + len(parts)]
        if len(grp) != len(parts):
            raise SystemExit(f'boundary mismatch at {w}: {[x["w"] for x in b]}')
        out.append({'w': w, 's': grp[0]['s'], 'e': grp[-1]['e']})
        j += len(parts)
    return out


async def _take(text, rate, pitch):
    c = CM.Communicate(text, VOICE, rate=f'{rate:+d}%', pitch=pitch, boundary='WordBoundary')
    audio, b = bytearray(), []
    async for ch in c.stream():
        if ch['type'] == 'audio':
            audio += ch['data']
        elif ch['type'] == 'WordBoundary':
            b.append({'w': ch['text'], 's': ch['offset'] / 1e7, 'e': (ch['offset'] + ch['duration']) / 1e7})
    return bytes(audio), b


def _legacy_take(cache, text, rate, pitch):
    """Earlier runs named cache files with Python's per-process salted hash(), so they never hit. Reuse the
    newest take with the same parameters (the one the current vo.wav was built from)."""
    best = None
    for js in cache.glob('*.json'):
        if len(js.stem) != 12:
            continue
        try:
            m = json.loads(js.read_text())
        except Exception:
            continue
        if (m.get('text'), m.get('rate'), m.get('pitch'), m.get('voice')) == (text, rate, pitch, VOICE):
            mp3 = js.with_suffix('.mp3')
            if mp3.exists() and (best is None or js.stat().st_mtime > best[0]):
                best = (js.stat().st_mtime, mp3, js)
    return best


def take(text, rate, pitch, cache):
    key = hashlib.sha1(json.dumps([text, rate, pitch, VOICE], ensure_ascii=False).encode()).hexdigest()[:16]
    mp3, js = cache / f'{key}.mp3', cache / f'{key}.json'
    if mp3.exists() and js.exists():
        return mp3, json.loads(js.read_text())
    old = _legacy_take(cache, text, rate, pitch)
    if old:
        mp3.write_bytes(old[1].read_bytes())
        js.write_text(old[2].read_text())
        return mp3, json.loads(js.read_text())
    for k in range(8):
        try:
            a, b = asyncio.run(_take(text, rate, pitch))
            if a and b:
                break
        except Exception as e:  # the service drops connections now and then
            print('   retry', k, type(e).__name__)
        time.sleep(2 + 2 * k)
    else:
        raise SystemExit(f'TTS failed: {text}')
    mp3.write_bytes(a)
    meta = {'text': text, 'rate': rate, 'pitch': pitch, 'voice': VOICE, 'bounds': b}
    js.write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    return mp3, meta


def decode(mp3):
    p = subprocess.run([FF, '-v', 'error', '-i', str(mp3), '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'],
                       capture_output=True, check=True)
    return np.frombuffer(p.stdout, np.float32).copy()


def speech_span(x, thr_db=-42):
    win = int(0.01 * SR)
    n = len(x) // win
    rms = np.sqrt(np.mean(x[:n * win].reshape(n, win) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms + 1e-9)
    on = np.where(db > thr_db)[0]
    return (on[0] * win, (on[-1] + 1) * win) if len(on) else (0, len(x))


def rubber(x, ratio):
    """Change duration by `ratio` (out/in) with pitch preserved (librubberband via ffmpeg)."""
    if abs(ratio - 1) < 0.004:
        return x
    tempo = 1.0 / ratio
    p = subprocess.run([FF, '-v', 'error', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', '-',
                        # crisp transients + short window kept consonants intact in the Whisper A/B test
                        '-af', f'rubberband=tempo={tempo:.5f}:pitch=1:transients=crisp:detector=compound:'
                               f'phase=laminar:window=short:formant=preserved:pitchq=quality',
                        '-f', 'f32le', '-'], input=x.astype(np.float32).tobytes(), capture_output=True, check=True)
    return np.frombuffer(p.stdout, np.float32).copy()


def fade(x, ms=6):
    n = min(len(x) // 2, int(ms * SR / 1000))
    if n > 0:
        r = np.linspace(0, 1, n, dtype=np.float32)
        x[:n] *= r
        x[-n:] *= r[::-1]
    return x


def fit_phrase(i, ph, x, bounds, t_next):
    """Return (audio placed from its start time, start time, word list with final times)."""
    s0, s1 = speech_span(x)
    x = x[s0:s1].copy()
    off = s0 / SR
    words = [{'w': b['w'], 's': max(0.0, b['s'] - off), 'e': max(0.0, b['e'] - off)} for b in bounds]
    words = [w for w in words if w['w'].strip()]
    dur = len(x) / SR
    lead = 0.04 if i else 0.05
    start = ph['t0'] + lead
    gap = ph.get('gap', 0.30 if i == 13 else (0.14 if i in (2, 6, 10, 12) else 0.10))
    end_limit = min(ph['t1'], t_next) - gap
    # knots: (source time, target time). start knot, anchors, end knot
    knots = [(0.0, start)]
    for wi, target in ph.get('anchors', []):
        if wi < len(words):
            knots.append((words[wi]['s'], target))
    natural_end = start + dur
    tgt_end = min(natural_end, end_limit) if natural_end > end_limit else natural_end
    if len(knots) > 1:
        # keep the tail at natural speed unless it would overrun
        last_src, last_tgt = knots[-1]
        tail = (dur - last_src)
        tgt_end = min(last_tgt + tail, end_limit)
    knots.append((dur, tgt_end))
    pieces, out_words = [], []
    for (a_src, a_tgt), (b_src, b_tgt) in zip(knots, knots[1:]):
        seg = x[int(a_src * SR):int(b_src * SR)]
        if len(seg) == 0:
            continue
        ratio = (b_tgt - a_tgt) / (b_src - a_src)
        r = float(np.clip(ratio, MAX_SQUEEZE, MAX_STRETCH))
        pieces.append((a_src, b_src, a_tgt, r, rubber(seg, r)))
    # stitch with short crossfades, time from the first knot
    y = np.zeros(int((ph['t1'] - start + 1.0) * SR), np.float32)
    cur = 0
    seg_map = []
    for a_src, b_src, a_tgt, r, seg in pieces:
        seg = fade(seg.copy(), 4)
        y[cur:cur + len(seg)] += seg[:max(0, len(y) - cur)]
        seg_map.append((a_src, b_src, start + cur / SR, r))
        cur += len(seg)
    y = y[:cur]

    def remap(t):
        for a_src, b_src, a_out, r in seg_map:
            if t <= b_src + 1e-6:
                return a_out + (t - a_src) * r
        a_src, b_src, a_out, r = seg_map[-1]
        return a_out + (t - a_src) * r
    for w in words:
        out_words.append({'w': w['w'], 's': round(remap(w['s']), 3), 'e': round(remap(w['e']), 3)})
    ratios = [round(p[3], 3) for p in pieces]
    return y, start, out_words, ratios


def main():
    build = pathlib.Path(sys.argv[1]); build.mkdir(parents=True, exist_ok=True)
    cache = build / 'tts'; cache.mkdir(exist_ok=True)
    fresh = '--fresh' in sys.argv
    if fresh:
        for f in cache.glob('*'):
            f.unlink()
    master = np.zeros(int(C.DUR * SR), np.float32)
    all_words, report = [], []
    for i, ph in enumerate(C.PHRASES):
        text = tts_text(ph['text'], ph.get('say'))
        pitch = PITCH.get(i, '+0Hz')
        t_next = C.PHRASES[i + 1]['t0'] if i + 1 < len(C.PHRASES) else C.DUR
        gap = 0.30 if i == 13 else (0.14 if i in (2, 6, 10, 12) else 0.10)
        avail = min(ph['t1'], t_next) - ph['t0'] - 0.04 - gap
        cap = ph['text'].split()
        if ph.get('chunks'):
            # explicit takes: each chunk is its own TTS call. Anchors are met by the length of the pause
            # before a chunk (min 70 ms), not by stretching, so the words keep their natural read. If the
            # phrase still overruns, only a chunk marked squeeze=True (narration) is tightened.
            anchors = dict(ph.get('anchors', []))
            start0 = ph['t0'] + (0.04 if i else 0.05)
            limit = min(ph['t1'], t_next) - ph.get('gap', gap) - start0
            rate = [c.get('rate', BASE_RATE) for c in ph['chunks']]
            takes = []
            for ch in ph['chunks']:
                sub = ' '.join(cap[ch['w'][0]:ch['w'][1]])
                mp3, meta = take(tts_text(sub, ch.get('say')), ch.get('rate', BASE_RATE), ch.get('pitch', pitch), cache)
                xc = decode(mp3)
                c0, c1 = speech_span(xc)
                bnd = [{'w': b['w'], 's': b['s'] - c0 / SR, 'e': b['e'] - c0 / SR}
                       for b in merge_bounds(meta['bounds'], sub, ch.get('say'))]
                takes.append([fade(xc[c0:c1].copy(), 5), bnd])

            def assemble():
                xs, bounds = [], []
                for ci, (ch, (xc, bnd)) in enumerate(zip(ph['chunks'], takes)):
                    cur = sum(len(v) for v in xs) / SR
                    if ci:
                        pause = 0.07
                        for k in range(ch['w'][0], ch['w'][1]):
                            if k in anchors:
                                pause = max(0.07, anchors[k] - start0 - cur - bnd[k - ch['w'][0]]['s'])
                                break
                        xs.append(np.zeros(int(pause * SR), np.float32))
                        cur += len(xs[-1]) / SR
                    bounds += [{'w': b['w'], 's': cur + b['s'], 'e': cur + b['e']} for b in bnd]
                    xs.append(xc)
                return np.concatenate(xs), bounds
            x, bounds = assemble()
            over = len(x) / SR - limit
            sq = [ci for ci, ch in enumerate(ph['chunks']) if ch.get('squeeze')]
            if over > 0.005 and sq:
                xc, bnd = takes[sq[0]]
                r = max(MAX_SQUEEZE, (len(xc) / SR - over) / (len(xc) / SR))
                takes[sq[0]] = [rubber(xc, r), [{'w': b['w'], 's': b['s'] * r, 'e': b['e'] * r} for b in bnd]]
                x, bounds = assemble()
                print(f'   phrase {i}: narration chunk {sq[0]} tightened x{r:.3f}')
            if ph.get('stretch'):
                r = float(np.clip(ph['stretch'], MAX_SQUEEZE, MAX_STRETCH))
                x = rubber(x, r)
                bounds = [{'w': b['w'], 's': b['s'] * r, 'e': b['e'] * r} for b in bounds]
            nat = len(x) / SR
            # first-chunk anchors still use the time-warp; later ones are already placed
            first = range(ph['chunks'][0]['w'][0], ph['chunks'][0]['w'][1])
            ph = {**ph, 'anchors': [(k, t) for k, t in ph.get('anchors', []) if k in first]}
        else:
            # pass 1 at the base rate, measure, then pick the rate that fits the window (never slower than 0%);
            # a phrase can fix its rate instead ('rate' in cues.PHRASES)
            mp3, meta = take(text, ph.get('rate', BASE_RATE), pitch, cache)
            x = decode(mp3)
            s0, s1 = speech_span(x)
            nat = (s1 - s0) / SR
            rate = ph.get('rate', BASE_RATE)
            if 'rate' not in ph and (nat > avail * 1.02 or nat < avail * 0.80):
                want = nat / (avail * (0.97 if nat > avail else 0.90))
                rate = int(np.clip(round((1 + BASE_RATE / 100) * want * 100 - 100), 0, 45))
                if rate != BASE_RATE:
                    mp3, meta = take(text, rate, pitch, cache)
                    x = decode(mp3)
            bounds = merge_bounds(meta['bounds'], ph['text'], ph.get('say'))
        y, start, wds, ratios = fit_phrase(i, ph, x, bounds, t_next)
        a = int(round(start * SR))
        n = min(len(y), len(master) - a)
        master[a:a + n] += y[:n]
        cap_words = ph['text'].split()
        if len(wds) != len(cap_words):
            print(f'   WARNING phrase {i}: {len(wds)} boundaries vs {len(cap_words)} words: {[w["w"] for w in wds]}')
        for k, w in enumerate(wds):
            w.update({'phrase': i, 'k': k, 'caption_word': cap_words[k] if k < len(cap_words) else None})
        all_words += wds
        end = start + len(y) / SR
        report.append({'i': i, 'text': ph['text'], 'tts_text': text, 'rate': rate, 'pitch': pitch,
                       'natural_s': round(nat, 3), 'window': [ph['t0'], ph['t1']], 'start': round(start, 3),
                       'end': round(end, 3), 'ratios': ratios, 'words': [(w['w'], w['s']) for w in wds]})
        rtxt = '/'.join(f'{r:+d}' for r in rate) if isinstance(rate, list) else f'{rate:+d}'
        print(f'{i:2d} [{ph["t0"]:5.2f}-{ph["t1"]:5.2f}] rate {rtxt:>7s}% nat {nat:4.2f}s -> {start:5.2f}-{end:5.2f}  '
              f'ratios {ratios}  {ph["text"]}')
    peak = float(np.max(np.abs(master)))
    master *= (0.5 / peak) if peak > 0 else 1.0
    sf.write(build / 'vo.wav', master, SR, subtype='FLOAT')
    (build / 'words.json').write_text(json.dumps(all_words, ensure_ascii=False, indent=1))
    (build / 'vo_report.json').write_text(json.dumps({'voice': VOICE, 'base_rate': BASE_RATE, 'sr': SR,
                                                      'phrases': report}, ensure_ascii=False, indent=1))
    print('words', len(all_words), 'of', sum(len(p['text'].split()) for p in C.PHRASES))


if __name__ == '__main__':
    main()
