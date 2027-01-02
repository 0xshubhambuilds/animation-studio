# Why This Key Fits but Won't Turn (pin-tumbler padlock)

A 28 s SFX-only premium 3D mechanism reel for Gears Inside (IG) and Midnight Mechanics (YT). A red-handled key slides into
a brass padlock but cannot turn: one driver pin still straddles the shear line. The brass key lifts all five splits onto
the shear line, the plug turns, the cam pulls the bolt and the shackle springs open; a thumb presses it shut at 27.8 s.
No voice, no music, no subtitles. Labels only: KEY, PLUG, KEY PIN, DRIVER PIN, SPRING, SHEAR LINE, SHACKLE.

| | |
|---|---|
| Delivered to | Keybase only: `/keybase/private/shubhamsrock09/dusk-facts/2-january/padlock-pin-tumbler-gears-ig-midnight-yt.mp4` (not posted, no `-uploaded` rename) |
| File | 1080x1920, 30/1 fps, 840 frames, 28.000 s, H.264 High yuv420p BT.709 + AAC-LC 48 kHz stereo, 96,864,422 bytes |
| SHA-256 | `4a1f5ccc4eed39a8bcdd0e0308a7288429dca7f38024194d405a3fa79d0682fb` |
| Keybase read-back | same size and SHA-256 (`qa/keybase_verify.txt`) |
| Credits | ElevenLabs: 0 (every sound is synthesised in `src/sfx.py`; no ElevenLabs call). Kiro credits are not visible inside the sandbox. |

## QA (measured on the delivered MP4)

| Check | Result |
|---|---|
| Duration / size / fps | 28.000 s video, audio and container; 1080x1920; 30/1; 840 frames decoded |
| Picture scan | 0 black frames, no frozen runs of 10+ frames, minimum mean luma 39/255 |
| Longest silence | 0.13 s below -50 dBFS (10 ms RMS windows, at 24.05 s); 0.16 s below -45 dBFS; ffmpeg `silencedetect=-50dB:d=0.1` finds one 0.11 s stretch at 24.07 s |
| SFX coverage | 98.1 % of 10 ms windows above -50 dBFS; 98.8 % of 50 ms windows above -45 dBFS |
| Loudness | -17.5 LUFS integrated, true peak -2.3 dBTP (ebur128), no clipping |
| Hiss check | friction layers are built from tonal micro-impacts; energy above 10 kHz during slides is -58 to -63 dBFS (`qa/audio-spectrogram.png`) |
| Sync | 431 contact sounds are placed sample-exact at the contact times computed by `src/motion.py` (the same numbers that pose the picture). Decoded MP4 audio vs the placed mix: 0.0 ms offset at 5 check points. Measured onsets of 12 isolated hero contacts: -24.8 to +9.1 ms, inside one frame (33.3 ms) |
| Shear line | drawn from the 3D plug radius (R = 6.35 mm) projected every frame; camera locked on it from 2.95 to 16.4 s; all five splits land on it at 15.70 s (geometry: key-pin lengths solved from the brass key's contact model) |
| Frame 1 | full brass padlock in the left hand, shackle locked, red key entering from the right hand (`qa/first-last-frames.jpg`) |
| Final frame | padlock locked, thumb on the shackle (27.80 s click, 0.2 s hold) |

Found and fixed during QA: frames 206-211 (6.87-7.03 s) rendered the ghost housing as opaque black in one render chunk;
they were re-rendered and re-composited before the final encode, and every frame was re-scanned afterwards.

## Known limits

- Sound was checked by measurement and spectrogram only. Nobody has listened to it yet; the full watch/listen QA before upload still applies.
- Hands are the CC0 Blender Studio *Human Base Meshes* realistic hand, posed with a bone-heat armature and placed by a
  contact solver, with a procedural skin shader and added nails. They read as natural at phone size but are smoother than
  real skin in close-up. The left grip's fingers intersect the back of the body by up to about 1 mm where the body hides them.
- The exploded view is modest: the front and back cover plates separate 4.5 mm while the housing turns transparent.
- Render cost: Blender Cycles CPU at native 1080x1920, 12 samples (adaptive) + OpenImageDenoise, 3-subframe motion blur
  on 53 fast frames; about 5.1 h of render wall time on 8 cores. That is far above the 45-minute guardrail for scheduled
  batches; this single video was rendered under the brief's "quality over time, never downgrade" instruction.

## Folder

| Path | What |
|---|---|
| `src/lockgeo.py` | Dimensions, key bitting (correct `[3,7,4,8,2]`, wrong `[3,7,9,8,2]`) and the rolling-tip key/pin contact model |
| `src/motion.py` | The clock: keys, pins, springs, plug, cam, bolt, shackle, reveal, camera, labels as pure functions of t |
| `src/build_lock.py`, `src/b3d.py` | Procedural padlock: housing with real bores, exploding covers, plug, pins, springs, cam, bolt, shackle, keys, materials |
| `src/scene.py` | Studio light, world, camera, posing from `motion.state(t)`, Cycles settings |
| `src/armhand.py`, `src/hands2.py`, `src/handpose.py`, `src/handsolve.py`, `src/hands_final.py`, `src/build_hands.py`, `src/handrig.py`, `src/grip_search.py`, `src/grip_refine.py`, `src/hands.json` | Hand rig, nails, skin, pose/contact solver and the solved poses |
| `src/render.py`, `src/anchors_all.py` | Resumable frame renderer with sub-frame motion blur; 3D label anchors projected per frame |
| `src/composite.py` | Shear-line highlight, block/align accents, leader labels, vignette, grain |
| `src/sfx.py` | Synthesised soft mechanical SFX from the motion model, mix to -17.5 LUFS with a lookahead limiter |
| `src/encode_qa.py` | H.264/AAC encode and every measurement above |
| `src/deliver_keybase.sh` | Upload one file to Keybase and verify by read-back (paper key by name only, never printed) |
| `qa/` | `qa.json`, contact sheet (every 0.5 s + last frame), spectrogram, first/last frames, SFX event list, Keybase read-back |

## Rebuild

Python 3.11 with `bpy==5.0.1`, numpy, scipy, Pillow, soundfile, pyloudnorm; static ffmpeg 7; the CC0 Human Base Meshes
v1.4.1 bundle (`HBM_BLEND`). Scratch folder `PADLOCK_WORK` (default `/projects/sandbox/.work/padlock`).

```bash
cd episodes/2027-01-02-padlock-pin-tumbler/src
export PADLOCK_WORK=/projects/sandbox/.work/padlock && mkdir -p $PADLOCK_WORK && cp hands.json $PADLOCK_WORK/
python anchors_all.py                              # label anchors for all 840 frames
python render.py 0 839 --spp 12 --budget 1680      # repeat until all frames exist (resumable)
python composite.py 0 839
python sfx.py $PADLOCK_WORK/audio
python encode_qa.py $PADLOCK_WORK/deliver/padlock-pin-tumbler-gears-ig-midnight-yt.mp4
KEYBASE_BIN_DIR=/path/to/keybase/usr/bin bash deliver_keybase.sh \
  $PADLOCK_WORK/deliver/padlock-pin-tumbler-gears-ig-midnight-yt.mp4 dusk-facts/2-january/padlock-pin-tumbler-gears-ig-midnight-yt.mp4
```

`hands.json` is the solved hand placement; `handsolve.py`, `grip_search.py` and `grip_refine.py` regenerate it.
