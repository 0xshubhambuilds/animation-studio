"""Places the verbatim narration on the 90 s timeline.

One edge-tts take (en-US-AndrewNeural, rate -12%, 24 kHz) is cut only inside its true-silence gaps between lines
and each line is moved to its beat time, so every word keeps the take's own prosody. Word times come from the
service's word boundaries; the first word after each pause is snapped to the measured audio onset.
Writes ../../../studio/public/cancel/voice.wav (48 kHz) and ../../../studio/src/episodes/cancel/words.json + lines.json.
"""
import json, pathlib, subprocess, sys
import numpy as np, soundfile as sf

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FF = '/root/.cache/cancel/tools/bin/ffmpeg'
SR = 48000
TOTAL = 90.0
# line -> (first word index, last word index, target start of the first word, seconds)
LINES = [
    (0, 8, 0.80), (9, 21, 6.00), (22, 28, 10.90), (29, 36, 13.50), (37, 44, 17.80), (45, 48, 22.90),
    (49, 57, 26.30), (58, 68, 30.70), (69, 79, 36.20), (80, 87, 42.90), (88, 97, 45.80), (98, 114, 50.00),
    (115, 128, 56.50), (129, 132, 63.20), (133, 136, 66.30), (137, 138, 69.60),
]
SCRIPT = ("Sol's little brother got a card that cancels powers. Tap it on a hero, and the hero is just a person again. "
          "At first it was a party trick: a strongman who could not lift a chair, a flyer who had to take the bus. "
          "Then the city noticed. Every hero Sol's brother cancelled left a shadow behind — a shadow with the power, "
          "and no one holding the leash. The shadows started collecting in the underpass, trading powers like cards. "
          "Tonight they are coming up the station stairs, and the card is burning a hole in his pocket. "
          "He can stay on the platform, keep the card, and let the city handle its own heroes. "
          "Or step into the shadow, cancel himself, and take every stolen power with him. "
          "The train is arriving. The shadows are smiling. Brother, choose.")

raw = subprocess.run([FF, '-v', 'error', '-i', str(HERE / 'voice_take.mp3'), '-af', 'aresample=48000:resampler=soxr:precision=28',
                      '-ac', '1', '-f', 'f32le', '-'], capture_output=True, check=True).stdout
x = np.frombuffer(raw, np.float32).astype(np.float64)
b = json.load(open(HERE / 'voice_take_boundaries.json'))
assert len(b) == 139, len(b)
# script tokens with the punctuation that follows them (captions show the words verbatim)
import re
tok = [(m.group(0), m.end()) for m in re.finditer(r"[\w'’]+", SCRIPT)]
assert len(tok) == 139 and [t[0] for t in tok] == [w for _, _, w in b], 'boundaries do not match the script'

hop = 48  # 1 ms
env = np.sqrt(np.convolve(x ** 2, np.ones(240) / 240, mode='same'))[::hop]
db = 20 * np.log10(env + 1e-12)
THR = -50.0

def quietest(a, c):
    i0, i1 = int(a * 1000), int(c * 1000)
    return (i0 + int(np.argmin(db[i0:i1]))) / 1000.0

def onset_after(t):
    i = int(t * 1000)
    j = i + int(np.argmax(db[i:] > THR))
    return j / 1000.0

def offset_before(t):
    i = int(t * 1000)
    seg = db[:i]
    j = int(np.nonzero(seg > THR)[0][-1])
    return j / 1000.0

cuts = [0.0]
for (a0, a1, _), (n0, _, _) in zip(LINES, LINES[1:]):
    e, s = b[a1][1], b[n0][0]
    c = quietest(e + 0.02, s + 0.12)
    assert db[int(c * 1000)] < -60, f'gap {a1}->{n0} not silent ({db[int(c*1000)]:.1f} dB)'
    cuts.append(c)
cuts.append(len(x) / SR)

out = np.zeros(int(TOTAL * SR))
words, lines = [], []
fade = int(0.004 * SR)
for k, (a0, a1, T) in enumerate(LINES):
    c0, c1 = cuts[k], cuts[k + 1]
    shift = T - b[a0][0]
    seg = x[int(c0 * SR):int(c1 * SR)].copy()
    seg[:fade] *= np.linspace(0, 1, fade); seg[-fade:] *= np.linspace(1, 0, fade)
    p = int(round((c0 + shift) * SR))
    assert p >= 0 and (not lines or c0 + shift >= lines[-1]['audio_end_take_placed'] - 1e-6), f'line {k} overlaps'
    out[p:p + len(seg)] += seg
    on = onset_after(c0 + 0.005) + shift
    off = offset_before(c1 - 0.005) + shift
    for i in range(a0, a1 + 1):
        s, e, w = b[i]
        s, e = s + shift, e + shift
        if i == a0:
            s = on - 0.02
        if i == a1:
            e = max(e, off + 0.02)
        nxt = SCRIPT[tok[i][1]: tok[i + 1][1] - len(tok[i + 1][0])] if i + 1 < len(tok) else SCRIPT[tok[i][1]:]
        words.append({'i': i, 'w': w, 'p': nxt.strip(), 's': round(s, 3), 'e': round(e, 3), 'line': k, '_shift': shift})
    lines.append({'line': k, 'first': a0, 'last': a1, 's': round(on - 0.02, 3), 'e': round(off + 0.02, 3),
                  'text': ' '.join(t[0] for t in tok[a0:a1 + 1]), 'audio_end_take_placed': c1 + shift})
# words after an internal pause (> 0.18 s): snap to the measured onset as well
for wa, wb in zip(words, words[1:]):
    if wa['line'] == wb['line'] and wb['s'] - wa['e'] > 0.18:
        sh = wb['_shift']
        # in take time: the quietest point of the pause, then the first sound after it (a word's tail can run
        # 50-80 ms past its boundary, so searching straight after the previous word would catch that tail)
        qa, qb = wa['e'] - sh, b[wb['i']][0] + 0.12
        c = quietest(qa + 0.02, qb)
        wb['s'] = round(onset_after(c) + sh - 0.02, 3)
for L in lines:
    L.pop('audio_end_take_placed')
for w in words:
    w.pop('_shift')
peak = np.abs(out).max()
sf.write(ROOT / 'studio' / 'public' / 'cancel' / 'voice.wav', out.astype(np.float32), SR, subtype='PCM_24')
ep = ROOT / 'studio' / 'src' / 'episodes' / 'cancel'
json.dump(words, open(ep / 'words.json', 'w'), indent=0)
json.dump(lines, open(ep / 'lines.json', 'w'), indent=1)
print(f'voice.wav {len(out)/SR:.3f} s, peak {20*np.log10(peak):.2f} dBFS, {len(words)} words')
for L in lines:
    print(f"L{L['line']+1:02d} {L['s']:6.2f}-{L['e']:6.2f}  {L['text']}")
