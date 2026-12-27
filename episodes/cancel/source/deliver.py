"""Split the final MP4 for transfer, hash it, verify the reassembly and write the manifest.

python deliver.py <final.mp4> <episode dir in the repo>
Parts are at most 10,000,000 bytes (10 MB decimal, 9.54 MiB), so every part is under 10 MB by either convention.
Writes <dir>/parts/<name>.partNN, <dir>/SHA256SUMS.txt and <dir>/manifest.json, then rebuilds the file from the parts
and checks that its sha256 matches the original.
"""
import hashlib, json, pathlib, subprocess, sys, time

FP = '/root/.cache/cancel/tools/bin/ffprobe'
mp4, ep = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
PART = 10_000_000
parts_dir = ep / 'parts'
parts_dir.mkdir(parents=True, exist_ok=True)
for old in parts_dir.glob(mp4.name + '.part*'):
    old.unlink()
data = mp4.read_bytes()
sha = lambda b: hashlib.sha256(b).hexdigest()
full = sha(data)
parts = []
for k, i in enumerate(range(0, len(data), PART)):
    name = f'{mp4.name}.part{k + 1:02d}'
    chunk = data[i:i + PART]
    (parts_dir / name).write_bytes(chunk)
    parts.append({'file': f'parts/{name}', 'bytes': len(chunk), 'sha256': sha(chunk)})
rebuilt = b''.join((ep / p['file']).read_bytes() for p in parts)
assert sha(rebuilt) == full, 'REASSEMBLY HASH MISMATCH'
(ep / 'SHA256SUMS.txt').write_text(f'{full}  {mp4.name}\n' + ''.join(f"{p['sha256']}  {p['file']}\n" for p in parts))
info = json.loads(subprocess.run([FP, '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(mp4)], capture_output=True, text=True).stdout)
v = [s for s in info['streams'] if s['codec_type'] == 'video'][0]
a = [s for s in info['streams'] if s['codec_type'] == 'audio'][0]
names = ' '.join(p['file'] for p in parts)
manifest = {
    'title': 'Dusk YT series B, Episode 1: CANCEL',
    'slot': '2026-12-27 19:00 IST',
    'file': mp4.name, 'bytes': len(data), 'sha256': full,
    'duration_s': float(info['format']['duration']),
    'video': {'codec': v['codec_name'], 'profile': v.get('profile'), 'width': v['width'], 'height': v['height'], 'fps': v['r_frame_rate'], 'frames': int(v['nb_frames']),
              'pix_fmt': v['pix_fmt'], 'bit_rate': int(v['bit_rate']), 'color': f"{v.get('color_space')}/{v.get('color_primaries')}/{v.get('color_transfer')}"},
    'audio': {'codec': a['codec_name'], 'sample_rate': int(a['sample_rate']), 'channels': a['channels'], 'bit_rate': int(a['bit_rate'])},
    'part_size_max_bytes': PART, 'parts': parts,
    'reassemble': {'posix': f'cat {names} > {mp4.name} && sha256sum -c SHA256SUMS.txt',
                   'windows_cmd': f"copy /b {'+'.join(p['file'].replace('/', chr(92)) for p in parts)} {mp4.name}"},
    'reassembly_verified': True, 'written': time.strftime('%Y-%m-%d %H:%M:%S %Z'),
}
json.dump(manifest, open(ep / 'manifest.json', 'w'), indent=1)
print(json.dumps({k: manifest[k] for k in ('file', 'bytes', 'sha256', 'duration_s')}, indent=1))
print(len(parts), 'parts, largest', max(p['bytes'] for p in parts), 'bytes; reassembly sha256 matches')
