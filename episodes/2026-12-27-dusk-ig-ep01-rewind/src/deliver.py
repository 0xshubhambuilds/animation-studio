"""Splits the delivered MP4 into parts of at most 10,000,000 bytes, hashes everything, writes the manifest, the
caption sidecars (word-level and phrase-level SRT), the cover frame, and checks that the parts reassemble to the
same SHA-256. Output: deliver/parts/, deliver/SHA256SUMS.txt, deliver/manifest.json"""
import hashlib
import json
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from core import BUILD, ROOT  # noqa: E402

FF, FP = '/projects/sandbox/.bin/ffmpeg', '/projects/sandbox/.bin/ffprobe'
NAME = 'dusk-ig-ep01-rewind.mp4'
DELIVER = ROOT / 'deliver'
PART = 10_000_000


def sha(path_or_bytes):
    h = hashlib.sha256()
    if isinstance(path_or_bytes, (bytes, bytearray)):
        h.update(path_or_bytes)
    else:
        with open(path_or_bytes, 'rb') as f:
            for b in iter(lambda: f.read(1 << 20), b''):
                h.update(b)
    return h.hexdigest()


def srt_time(t):
    ms = int(round(t * 1000))
    return f'{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}'


def main():
    mp4 = DELIVER / NAME
    parts_dir = DELIVER / 'parts'
    parts_dir.mkdir(parents=True, exist_ok=True)
    for old in parts_dir.glob('*.part*'):
        old.unlink()
    data = mp4.read_bytes()
    full = sha(data)
    parts = []
    for i in range(0, len(data), PART):
        k = i // PART + 1
        p = parts_dir / f'{NAME}.part{k:02d}'
        p.write_bytes(data[i:i + PART])
        parts.append({'file': f'parts/{p.name}', 'bytes': p.stat().st_size, 'sha256': sha(p)})
    # reassembly check from disk
    re = b''.join((DELIVER / x['file']).read_bytes() for x in parts)
    assert sha(re) == full and len(re) == len(data), 'reassembly mismatch'
    lines = [f'{full}  {NAME}'] + [f"{x['sha256']}  {x['file']}" for x in parts]
    (DELIVER / 'SHA256SUMS.txt').write_text('\n'.join(lines) + '\n')
    # captions sidecars
    tl = json.load(open(BUILD / 'timeline.json'))
    words = ''.join(f"{i + 1}\n{srt_time(w['s'])} --> {srt_time(max(w['e'], w['s'] + 0.2))}\n{w['w']}\n\n"
                    for i, w in enumerate(tl['words']))
    (DELIVER / 'captions-words.srt').write_text(words)
    groups = ''.join(f"{i + 1}\n{srt_time(g['s'])} --> {srt_time(g['e'])}\n{' '.join(w['w'] for w in g['words'])}\n\n"
                     for i, g in enumerate(tl['captions']))
    (DELIVER / 'captions.srt').write_text(groups)
    # cover: the title card (frame 0), 1080x1920 JPEG
    subprocess.run([FF, '-v', 'error', '-y', '-i', str(mp4), '-frames:v', '1', '-q:v', '2', str(DELIVER / 'cover.jpg')],
                   check=True)
    info = json.loads(subprocess.run([FP, '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(mp4)],
                                     capture_output=True, text=True).stdout)
    v = next(s for s in info['streams'] if s['codec_type'] == 'video')
    a = next(s for s in info['streams'] if s['codec_type'] == 'audio')
    man = {
        'title': 'DUSK IG Series A - Episode 1: Rewind',
        'slot': '2026-12-27 19:00 IST',
        'file': NAME, 'bytes': len(data), 'sha256': full,
        'duration_s': float(info['format']['duration']),
        'video': {'codec': v['codec_name'], 'profile': v['profile'], 'level': v['level'], 'width': v['width'],
                  'height': v['height'], 'fps': v['r_frame_rate'], 'frames': int(v['nb_frames']), 'pix_fmt': v['pix_fmt'],
                  'color': v.get('color_space'), 'bit_rate': int(v['bit_rate'])},
        'audio': {'codec': a['codec_name'], 'profile': a['profile'], 'sample_rate': int(a['sample_rate']),
                  'channels': a['channels'], 'bit_rate': int(a['bit_rate'])},
        'part_size_max_bytes': PART, 'parts': parts,
        'reassemble': {'posix': f'cat parts/{NAME}.part* > {NAME} && sha256sum -c SHA256SUMS.txt',
                       'windows_cmd': 'copy /b ' + '+'.join(x['file'].replace('/', '\\') for x in parts) + f' {NAME}'},
        'sidecars': ['captions.srt', 'captions-words.srt', 'cover.jpg'],
    }
    json.dump(man, open(DELIVER / 'manifest.json', 'w'), indent=1)
    print(f'{NAME}: {len(data):,} bytes sha256 {full}; {len(parts)} parts, largest {max(x["bytes"] for x in parts):,} bytes; '
          f'reassembly OK')


if __name__ == '__main__':
    main()
