"""Assemble the final MP4 from the verified PNG chunks and the mastered mix.

python assemble.py
1. checks every chunk's done.json (render_chunks.py) and that frames 0..2699 are all present
2. encodes the picture once: x264 High, veryslow, tune animation, CRF 10, GOP 60, BT.709 tagged, yuv420p
3. encodes the master: AAC-LC 320 kb/s, 48 kHz stereo
4. muxes picture + audio with faststart (captions are burned in; the SRT is a sidecar)
5. writes the SRT and a word-level JSON next to the final file
Final: /projects/sandbox/deliver/dusk-yt-ep01-cancel.mp4
"""
import json, os, pathlib, subprocess, sys, time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FF = '/root/.cache/cancel/tools/bin/ffmpeg'
FP = '/root/.cache/cancel/tools/bin/ffprobe'
FR = pathlib.Path(os.environ.get('CANCEL_FRAMES', '/root/.cache/cancel/frames'))
WORK = pathlib.Path('/root/.cache/cancel/encode')
WORK.mkdir(parents=True, exist_ok=True)
DELIVER = ROOT.parent / 'deliver'
DELIVER.mkdir(exist_ok=True)
FINAL = DELIVER / 'dusk-yt-ep01-cancel.mp4'
FPS, TOTAL = 30, 2700

for k in range(9):
    d = FR / f'chunk{k}'
    if not (d / 'done.json').exists():
        sys.exit(f'chunk {k} is not verified: run render_chunks.py {k}')
missing = [n for n in range(TOTAL) if not (FR / f'chunk{n // 300}' / f'f{n:04d}.png').exists()]
if missing:
    sys.exit(f'missing frames: {missing[:5]}')

# ------------------------------------------------------------------ captions: SRT (phrase per cue) + words
words = json.load(open(ROOT / 'studio/src/episodes/cancel/words.json'))
byi = {w['i']: w for w in words}
groups = [[byi[i] for i in g['words']] for g in json.load(open(ROOT / 'studio/src/episodes/cancel/captions.json'))]


def ts(s):
    ms = int(round(s * 1000))
    return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}'


srt = []
for i, g in enumerate(groups):
    a = max(0, round(g[0]['s'] * FPS) - 3) / FPS
    nxt = (round(groups[i + 1][0]['s'] * FPS) - 3) / FPS if i + 1 < len(groups) else 1e9
    b = min(nxt, (round(g[-1]['e'] * FPS) + 9) / FPS)
    text = ' '.join(x['w'] + x['p'] for x in g).replace('—', ' —')
    srt.append(f'{i + 1}\n{ts(a)} --> {ts(b)}\n{text}\n')
srt_path = DELIVER / 'dusk-yt-ep01-cancel.srt'
srt_path.write_text('\n'.join(srt), encoding='utf-8')
json.dump([{'word': w['w'] + w['p'], 'start': w['s'], 'end': w['e']} for w in words], open(DELIVER / 'dusk-yt-ep01-cancel.words.json', 'w'), indent=0)

# ------------------------------------------------------------------ picture
VIDEO = WORK / 'video.mp4'
X264 = ['-c:v', 'libx264', '-profile:v', 'high', '-preset', 'veryslow', '-tune', 'animation', '-crf', '10', '-g', '60', '-keyint_min', '30',
        '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv']
newest_png = max((FR / f'chunk{k}' / 'done.json').stat().st_mtime for k in range(9))
if not VIDEO.exists() or VIDEO.stat().st_mtime < newest_png or '--reencode' in sys.argv:
    t0 = time.time()
    subprocess.run([FF, '-v', 'error', '-y', '-framerate', str(FPS), '-pattern_type', 'glob', '-i', str(FR / 'chunk*' / 'f*.png'),
                    '-vf', 'scale=out_color_matrix=bt709:out_range=tv:flags=lanczos+accurate_rnd+full_chroma_int,format=yuv420p', *X264, '-an', str(VIDEO)], check=True)
    print(f'picture encoded in {time.time() - t0:.0f} s')
else:
    print('picture is newer than every chunk: reusing it')

# ------------------------------------------------------------------ mux
MIX = HERE / 'build' / 'mix_master.wav'
# Captions are burned into the picture. The SRT ships as a sidecar (for the platform's caption upload) rather than as
# a soft track: ffmpeg's MP4 muxer always enables the first subtitle track, so players would draw it over the
# burned-in captions.
subprocess.run([FF, '-v', 'error', '-y', '-i', str(VIDEO), '-i', str(MIX),
                '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '320k', '-ar', '48000', '-ac', '2',
                '-metadata:s:a:0', 'language=eng',
                '-metadata', 'title=Dusk YT · Episode 1 · CANCEL', '-metadata', 'comment=1080x1920 30fps 90s, -14 LUFS',
                '-movflags', '+faststart', '-t', '90', str(FINAL)], check=True)
info = json.loads(subprocess.run([FP, '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(FINAL)], capture_output=True, text=True).stdout)
print(json.dumps({'file': str(FINAL), 'size': int(info['format']['size']), 'duration': info['format']['duration'],
                  'streams': [{k: s.get(k) for k in ('codec_type', 'codec_name', 'width', 'height', 'r_frame_rate', 'nb_frames', 'bit_rate', 'sample_rate', 'channels')} for s in info['streams']]}, indent=1))
