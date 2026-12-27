"""Checks every chunk manifest, concatenates the lossless chunks, encodes the delivery H.264 and muxes the mastered
audio. Writes deliver/<name>.mp4 and build/assemble.json.

Settings (from the benchmark): libx264 High, CRF 14, preset slow, tune film, aq-mode 3, keyint 60 (closed GOP),
VBV maxrate 24 Mb/s over a 1 s buffer (Instagram's Reels limit is 25 Mb/s VBR); AAC-LC 256 kb/s 48 kHz stereo;
faststart, no edit list (negative CTS offsets keep video at t=0), the AAC encoder's 1024-sample priming pre-compensated."""
import json
import pathlib
import subprocess
import sys
import time

import soundfile as sf

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from core import BUILD, ROOT  # noqa: E402

FF, FP = '/projects/sandbox/.bin/ffmpeg', '/projects/sandbox/.bin/ffprobe'
NAME = 'dusk-ig-ep01-rewind'
DELIVER = ROOT / 'deliver'
CH = BUILD / 'chunks'


def main():
    DELIVER.mkdir(exist_ok=True)
    mans = [json.load(open(CH / f'chunk_{k:03d}.json')) for k in range(18)]
    vers = {m['version'] for m in mans}
    assert len(vers) == 1, f'chunks at different versions: {vers}'
    assert all(m['verified'] for m in mans), 'unverified chunk'
    assert [m['frames'][0] for m in mans] == list(range(0, 2700, 150)) and mans[-1]['frames'][1] == 2700
    assert all(len(m['md5']) == m['frames'][1] - m['frames'][0] for m in mans)
    m, sr = sf.read(str(BUILD / 'master.wav'))
    sf.write(str(BUILD / 'master_mux.wav'), m[1024:], sr, subtype='FLOAT')
    lst = BUILD / 'concat.txt'
    lst.write_text(''.join(f"file '{CH / f'chunk_{k:03d}.mkv'}'\n" for k in range(18)))
    mp4 = DELIVER / f'{NAME}.mp4'
    t0 = time.time()
    cmd = [FF, '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(lst), '-i', str(BUILD / 'master_mux.wav'),
           '-map', '0:v:0', '-map', '1:a:0',
           '-vf', 'settb=1/30,setpts=N,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
           '-r', '30', '-c:v', 'libx264', '-preset', 'slow', '-tune', 'film', '-crf', '14', '-profile:v', 'high',
           '-level:v', '4.2', '-maxrate', '24M', '-bufsize', '24M',
           '-x264-params', 'keyint=60:min-keyint=30:scenecut=40:aq-mode=3:open-gop=0',
           '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-color_range', 'tv',
           '-c:a', 'aac', '-b:a', '256k', '-ar', '48000', '-ac', '2',
           '-use_editlist', '0', '-movflags', '+faststart+negative_cts_offsets', '-metadata', 'title=DUSK IG Series - Episode 1: Rewind',
           '-metadata:s:a:0', 'language=eng', '-t', '90.0', str(mp4)]
    subprocess.run(cmd, check=True)
    dt = time.time() - t0
    info = json.loads(subprocess.run([FP, '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(mp4)],
                                     capture_output=True, text=True).stdout)
    json.dump({'version': vers.pop(), 'encode_s': round(dt, 1), 'cmd': cmd, 'ffprobe': info},
              open(BUILD / 'assemble.json', 'w'), indent=1)
    v = next(s for s in info['streams'] if s['codec_type'] == 'video')
    a = next(s for s in info['streams'] if s['codec_type'] == 'audio')
    print(f"{mp4.name}: {int(info['format']['size']):,} bytes, {float(info['format']['duration']):.3f} s, "
          f"{v['codec_name']} {v['profile']} {v['width']}x{v['height']} {v['r_frame_rate']} {v['pix_fmt']} "
          f"{int(v['bit_rate']) / 1e6:.2f} Mb/s, frames {v.get('nb_frames')}; {a['codec_name']} {a['sample_rate']} Hz "
          f"{a['channels']} ch {int(a['bit_rate']) / 1e3:.0f} kb/s; encode {dt:.0f}s")


if __name__ == '__main__':
    main()
