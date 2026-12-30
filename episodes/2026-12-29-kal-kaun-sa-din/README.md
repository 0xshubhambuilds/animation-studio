# एआई सब जानता है? तो ‘कल’ कौन-सा दिन है?

A 28 s premium 3D Hindi reel for Dusk (IG + YT). Topic: Hindi uses one word, ‘कल’, for both yesterday and tomorrow,
and an AI tells them apart from the verb tense around it (“धोए थे” vs “धोऊँगा”). Bare ‘कल’ stays ambiguous, so the
AI has to guess or ask. Cast and set come from the locked series bible in [`bible/sharma-home/`](../../bible/sharma-home/).

| | |
|---|---|
| Delivered to | Keybase only: `/keybase/private/shubhamsrock09/dusk-facts/29-december/hindi-premium-3d-dusk-ig-yt.mp4` (not posted anywhere) |
| File | 1080x1920, 30 fps, 840 frames, 28.000 s, H.264 High + AAC-LC 48 kHz stereo, 87,130,459 bytes |
| SHA-256 | `70ef59e8d238a42c56fcef77132bb89f4a94879a1c378935fae68bb435c93167` |
| Voice | Samay = edge-tts `hi-IN-MadhurNeural` (no Samay voice is reachable here; see the bible's `voice.md`) |
| QA | [`qa/QA.md`](qa/QA.md): probe, picture, geometry, audio, cue timing, transcription, captions |

## Folder

| Path | What |
|---|---|
| `src/cues.py` | The clock: 15 VO/caption phrases, colour roles, SFX times, 8 shot windows |
| `src/voice.py` | Samay VO: one edge-tts take per phrase (or per chunk), fitted to the cues without changing a word |
| `src/audio.py` | Synthesized soft SFX 16 dB under the VO; master to -16 LUFS, true peak ≤ -1.2 dBTP |
| `src/textures.py` | Devanagari textures for the calendar cards and the phone screen |
| `src/b3d/` | Blender scene: cast, wardrobe, rig, face, Sharma Home set, staging, shots and the bake |
| `src/render.py` | Build + bake the scene, render stills or frames (resumable, time-budgeted) |
| `src/post.py` | Caption PNGs, compositing (upscale, vignette, grain, captions), H.264/AAC encode |
| `src/qa.py`, `src/transcribe.py`, `src/geomcheck.py`, `src/motioncheck.py`, `src/sheet.py` | QA tools |
| `src/deliver_keybase.sh` | Upload one file to Keybase and verify it by read-back (secrets by name only) |
| `fonts/` | Noto Sans Devanagari Bold (SIL OFL) for the captions |
| `qa/` | QA report and evidence for the delivered file |

## Rebuild

Python 3.11 with `bpy==5.0.1`, `edge-tts`, `faster-whisper`, `pyloudnorm`, `soundfile`, `scipy`, `Pillow` (with raqm),
a static ffmpeg 7 with librubberband, and the CC0 Blender Studio *Human Base Meshes* v1.4.0 bundle (`HBM_BLEND`).
`KAL_WORK` is the scratch folder (default `/projects/sandbox/.work/ep`); nothing large is written into the repo.

```bash
cd episodes/2026-12-29-kal-kaun-sa-din/src
W=${KAL_WORK:-/projects/sandbox/.work/ep}
python voice.py $W/build                      # vo.wav + words.json (TTS takes are cached in build/tts)
python audio.py $W/build                      # mix_master.wav, stems, audio_report.json
python textures.py $W/tex
python post.py captions $W/caps
python render.py build                        # scene.blend with the baked animation and lip-sync
python render.py frames 1 60 --res 900x1600 --spp 12 --budget 1700
python render.py frames 61 840 --res 900x1600 --spp 10 --budget 1700   # repeat until all frames exist
python geomcheck.py $W/geom.jsonl 1 840 && python geomcheck.py --summary $W/geom.jsonl
python post.py compose $W/frames $W/final_frames $W/caps
python post.py encode $W/final_frames $W/build/mix_master.wav $W/deliver/hindi-premium-3d-dusk-ig-yt.mp4
python qa.py $W/deliver/hindi-premium-3d-dusk-ig-yt.mp4 $W/qa $W/build $W/caps
python transcribe.py $W/deliver/hindi-premium-3d-dusk-ig-yt.mp4 $W/qa/final_transcript.json
KEYBASE_BIN_DIR=/path/to/keybase/usr/bin bash deliver_keybase.sh \
  $W/deliver/hindi-premium-3d-dusk-ig-yt.mp4 dusk-facts/29-december/hindi-premium-3d-dusk-ig-yt.mp4
```

Rendering is about 25 s a frame on 8 CPU cores (Cycles, OpenImageDenoise), so about 6 hours for all 840 frames.
`deliver_keybase.sh` reads the paper key from `KEYBASE_PAPER_KEY` and pipes it to `keybase oneshot` on stdin; it
never prints, logs or stores it, refuses to overwrite, and `VERIFY_ONLY=1` re-checks an existing upload.
