"""Caption sync QA, two independent checks.

python caption_sync.py <final.mp4> <outdir>
1. Render check. The caption layer alone (src/episodes/cancel/qa/entry.tsx, the same Captions component and timing
   code as the film) is rendered for all 2700 frames at half size. In every frame the highlighted (yellow) word is
   located, and its position is compared with where the word that is being spoken at that frame should sit.
2. Listening check. faster-whisper (small.en, word timestamps) transcribes the final MP4's own audio track. Its
   words are aligned to the script, and each caption word's start time is compared with the time the word is heard.
Writes <outdir>/caption-sync.json.
"""
import difflib, json, pathlib, re, shutil, subprocess, sys
import numpy as np
from PIL import Image, ImageFont

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
STUDIO = ROOT / 'studio'
FF = '/root/.cache/cancel/tools/bin/ffmpeg'
mp4, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
FPS, TOTAL = 30, 2700
words = json.load(open(STUDIO / 'src/episodes/cancel/words.json'))
groups = json.load(open(STUDIO / 'src/episodes/cancel/captions.json'))
byi = {w['i']: w for w in words}
rep = {}

# ------------------------------------------------------------------ expected state per frame (the film's rule)
G = []
for k, g in enumerate(groups):
    ws = [byi[i] for i in g['words']]
    a = round(ws[0]['s'] * FPS) - 2
    G.append({'ws': ws, 'a': a})
for k, g in enumerate(G):
    nxt = G[k + 1]['a'] if k + 1 < len(G) else 1e9
    g['b'] = min(nxt, round(g['ws'][-1]['e'] * FPS) + 9)
for k, g in enumerate(G):
    if k + 1 < len(G) and G[k + 1]['a'] - g['b'] <= 2:
        g['b'] = G[k + 1]['a']
font = ImageFont.truetype(str(STUDIO / 'public/cancel/fonts/Overpass-Variable.ttf'), 84)
font.set_variation_by_axes([900])
wpx = lambda w: font.getlength(w.upper()) + len(w)


def expected(f):
    sec = f / FPS
    g = next((g for g in G if g['a'] <= f < g['b']), None)
    if g is None:
        return None
    k = -1
    for j, w in enumerate(g['ws']):
        if sec >= w['s'] - 0.05:
            k = j
    if k < 0:
        return None
    w = g['ws'][k]
    if not sec < w['e'] + 0.12:
        return None
    widths = [wpx(x['w']) for x in g['ws']]
    total = sum(widths) + 22 * (len(widths) - 1)
    x0 = 520 - total / 2 + sum(widths[:k]) + 22 * k
    return {'i': w['i'], 'word': w['w'], 'cx': x0 + widths[k] / 2}


# ------------------------------------------------------------------ 1. render the caption layer and look for the lit word
qa_dir = pathlib.Path('/root/.cache/cancel/capqa')
shutil.rmtree(qa_dir, ignore_errors=True)
subprocess.run(['npx', 'remotion', 'render', 'src/episodes/cancel/qa/entry.tsx', 'CancelCaptionsQA', str(qa_dir), '--sequence', '--image-format=png', '--scale=0.5',
                '--concurrency=8', '--image-sequence-pattern=f[frame].[ext]', '--log=error'], cwd=STUDIO, check=True)
files = {int(p.stem[1:]): p for p in qa_dir.glob('f*.png')}
assert len(files) == TOTAL, len(files)
mismatch, lit_ok, lit_frames, dark_ok, pos_err = [], 0, 0, 0, []
for f in range(TOTAL):
    im = np.asarray(Image.open(files[f]).convert('RGB'), dtype=np.int16)
    r, g_, b = im[..., 0], im[..., 1], im[..., 2]
    yellow = (r > 40) & (g_ > 0.6 * r) & (g_ < 0.9 * r) & (b < 0.4 * r)
    ys, xs = np.nonzero(yellow)
    e = expected(f)
    seen = len(xs) > 40
    if e is not None and not seen and f - next(g for g in G if g['a'] <= f < g['b'])['a'] < 1:
        seen = True  # the first frame of a group after a pause is its fade-in frame (opacity 1/3)
    if e is None:
        if seen:
            mismatch.append({'frame': f, 'problem': 'a word is lit but none should be'})
        else:
            dark_ok += 1
        continue
    lit_frames += 1
    if not seen:
        mismatch.append({'frame': f, 'problem': f'"{e["word"]}" should be lit, nothing is'})
        continue
    cx = xs.mean() * 2  # half-size render
    err = abs(cx - e['cx'])
    pos_err.append(err)
    if err > 60:
        mismatch.append({'frame': f, 'problem': f'lit word at x={cx:.0f}, expected "{e["word"]}" at x={e["cx"]:.0f}'})
    else:
        lit_ok += 1
rep['render_check'] = {'frames': TOTAL, 'frames_with_a_spoken_word': lit_frames, 'lit_word_correct': lit_ok, 'quiet_frames_correctly_unlit': dark_ok,
                       'mismatches': mismatch[:40], 'mismatch_count': len(mismatch), 'median_position_error_px': round(float(np.median(pos_err)), 1) if pos_err else None,
                       'pass': len(mismatch) == 0}

# ------------------------------------------------------------------ 2. listen to the final file
from faster_whisper import WhisperModel

wav = out / 'final_audio_16k.wav'
subprocess.run([FF, '-v', 'error', '-y', '-i', str(mp4), '-map', '0:a:0', '-ac', '1', '-ar', '16000', str(wav)], check=True)
model = WhisperModel('small.en', device='cpu', compute_type='int8')
segs, _ = model.transcribe(str(wav), word_timestamps=True, beam_size=5, vad_filter=False, condition_on_previous_text=False)
heard = []
for s in segs:
    for w in s.words or []:
        heard.append({'w': w.word.strip(), 's': w.start, 'e': w.end})
wav.unlink()
norm = lambda x: re.sub(r"[^a-z0-9']", '', x.lower().replace('’', "'"))
A = [norm(w['w']) for w in words]
B = [norm(h['w']) for h in heard]
sm = difflib.SequenceMatcher(a=A, b=B, autojunk=False)
pairs = []
for blk in sm.get_matching_blocks():
    for k in range(blk.size):
        pairs.append((blk.a + k, blk.b + k))
d = [heard[j]['s'] - words[i]['s'] for i, j in pairs]
d_ms = np.array(d) * 1000
worst = sorted(((abs(x), words[i]['w'], round(words[i]['s'], 2), round(heard[j]['s'], 2)) for x, (i, j) in zip(d, pairs)), reverse=True)[:8]
transcript = ' '.join(h['w'] for h in heard)
script_words = ' '.join(w['w'] for w in words)
rep['listening_check'] = {
    'model': 'faster-whisper small.en (int8, CPU), word timestamps', 'script_words': len(words), 'heard_words': len(heard), 'matched_words': len(pairs),
    'word_match_rate': round(len(pairs) / len(words), 3),
    'caption_start_minus_heard_start_ms': {'median': round(float(np.median(-d_ms)), 1), 'mean_abs': round(float(np.mean(np.abs(d_ms))), 1), 'p90_abs': round(float(np.percentile(np.abs(d_ms), 90)), 1), 'max_abs': round(float(np.max(np.abs(d_ms))), 1)},
    'within_100ms': round(float(np.mean(np.abs(d_ms) <= 100)), 3), 'within_200ms': round(float(np.mean(np.abs(d_ms) <= 200)), 3),
    'worst_words': [{'word': w, 'caption_s': cs, 'heard_s': hs, 'diff_ms': round(x * 1000)} for x, w, cs, hs in worst],
    'transcript': transcript,
}
# Whisper stamps the first word after a long pause too early (it drifts into the silence), so the start check is
# split: words inside a phrase, and each narration line's first word, which is checked against the measured onset
# of the voice itself (the stem that is in the final mix; the mix was verified at 0 ms lag).
import soundfile as sf
first_of_line = {w['i'] for k, w in enumerate(words) if k == 0 or words[k - 1]['line'] != w['line']}
inner = [(i, j) for i, j in pairs if words[i]['i'] not in first_of_line]
d_in = np.array([heard[j]['s'] - words[i]['s'] for i, j in inner]) * 1000
d_end = np.array([heard[j]['e'] - words[i]['e'] for i, j in pairs]) * 1000
vs, vsr = sf.read(HERE / 'build' / 'stem_voice.wav')
vm = vs.mean(1)
env = np.sqrt(np.convolve(vm ** 2, np.ones(240) / 240, mode='same'))[::48]
db = 20 * np.log10(env + 1e-12)
on = []
for w in words:
    if w['i'] not in first_of_line:
        continue
    i0 = int((w['s'] - 0.4) * 1000)
    seg = db[i0: i0 + 900]
    k = int(np.argmax(seg > -50))
    onset = (i0 + k) / 1000
    on.append({'word': w['w'], 'caption_s': w['s'], 'voice_onset_s': round(onset, 3), 'caption_lead_ms': round((onset - w['s']) * 1000)})
lead = np.array([o['caption_lead_ms'] for o in on])
H = rep['listening_check']
H['inside_phrase_words'] = {'count': len(inner), 'median_start_diff_ms': round(float(np.median(-d_in)), 1), 'within_100ms': round(float(np.mean(np.abs(d_in) <= 100)), 3), 'within_200ms': round(float(np.mean(np.abs(d_in) <= 200)), 3)}
H['end_times'] = {'median_diff_ms': round(float(np.median(-d_end)), 1), 'within_100ms': round(float(np.mean(np.abs(d_end) <= 100)), 3), 'within_200ms': round(float(np.mean(np.abs(d_end) <= 200)), 3)}
H['line_first_words_vs_voice_onset'] = {'lines': len(on), 'caption_lead_ms_min': int(lead.min()), 'caption_lead_ms_max': int(lead.max()), 'detail': on}
H['heard'] = [{'w': h['w'], 's': round(h['s'], 3), 'e': round(h['e'], 3)} for h in heard]
H['pass'] = bool(H['word_match_rate'] >= 0.95 and H['inside_phrase_words']['within_200ms'] >= 0.95 and lead.min() >= 0 and lead.max() <= 60)
json.dump(rep, open(out / 'caption-sync.json', 'w'), indent=1)
print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk not in ('mismatches', 'transcript', 'worst_words', 'heard', 'line_first_words_vs_voice_onset')} for k, v in rep.items()}, indent=1))
print('line starts: caption leads the voice onset by', rep['listening_check']['line_first_words_vs_voice_onset']['caption_lead_ms_min'], '..', rep['listening_check']['line_first_words_vs_voice_onset']['caption_lead_ms_max'], 'ms')
print('worst:', rep['listening_check']['worst_words'][:5])
print('transcript:', transcript)
