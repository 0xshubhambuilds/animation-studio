"""Narration: edge-tts (Microsoft Edge neural voice, no key), one take per sentence, word boundaries kept.
Requests the service's 96 kbps MP3 stream instead of the library default (48 kbps)."""
import asyncio, json, re, sys, time, pathlib
import edge_tts, edge_tts.communicate as cm, edge_tts.constants as cc, inspect

FMT = 'audio-24khz-96kbitrate-mono-mp3'
src = inspect.getsource(cm).replace('audio-24khz-48kbitrate-mono-mp3', FMT)
exec(compile(src, cm.__file__, 'exec'), cm.__dict__)          # patch the requested stream format
cm.MP3_BITRATE_BPS = 96_000 // 8                                # keep multi-chunk offset maths consistent

VOICE, RATE = 'en-US-AndrewNeural', sys.argv[1] if len(sys.argv) > 1 else '-12%'
VO = ("Bea and her twin sister shared everything — one face, one birthday, one brass watch. Then Bea learned the watch "
      "could rewind ten seconds. A spilled cup, undone. A missed train, un-missed. But every rewind cost her a year. Not a "
      "year she lived — a year she skipped. Grey crept into her hair while her sister stayed seventeen. Bea rewound a fall, "
      "a fire, a phone call she wished she had never answered. Each time, the mirror kept the receipt. Tonight, on the "
      "theatre roof, her sister slips. Ten seconds is all Bea needs. But the watch is hungry, and this rewind is the big "
      "one: it will take her all the way to eighty-four. Save her sister, and wake up an old woman. Or break the watch, "
      "let the moment stand, and trust her sister to catch herself. The second hand is moving. Bea, choose.")
lines = [l.strip() for l in re.findall(r'[^.]+\.', VO)]
assert ' '.join(lines) == VO

out = pathlib.Path('build/vo')
async def take(text):
    c = cm.Communicate(text, VOICE, rate=RATE, boundary='WordBoundary')
    audio, b = bytearray(), []
    async for ch in c.stream():
        if ch['type'] == 'audio': audio += ch['data']
        elif ch['type'] == 'WordBoundary':
            b.append({'s': ch['offset'] / 1e7, 'e': (ch['offset'] + ch['duration']) / 1e7, 'w': ch['text']})
    return bytes(audio), b

meta = []
for i, text in enumerate(lines, 1):
    for k in range(8):
        try:
            a, b = asyncio.run(take(text))
            if a and b: break
        except Exception as e:
            print('  retry', i, type(e).__name__); time.sleep(2 + 2 * k)
    else:
        raise SystemExit(f'line {i} failed')
    (out / f'l{i:02d}.mp3').write_bytes(a)
    meta.append({'i': i, 'text': text, 'bounds': b})
    print(f"{i:2d} {b[-1]['e']:5.2f}s  {[x['w'] for x in b]}")
json.dump({'voice': VOICE, 'rate': RATE, 'format': FMT, 'vo': VO, 'lines': meta}, open(out / 'tts.json', 'w'), indent=1)
print('speech total', round(sum(m['bounds'][-1]['e'] - m['bounds'][0]['s'] for m in meta), 2), 's  words', len(VO.split()))
