# DUSK IG Series A, Episode 1: Rewind

A 90.0 s vertical episode for the 19:00 IST slot on 2026-12-27, in the locked IG Series A look: a hand-painted
theatre with a fixed proscenium arch, brass and wine palette, visible brush texture and warm practical light
(sconces, footlights, lamps, vanity bulbs, moonlight). It has not been posted anywhere.

| | |
|---|---|
| Final file | `dusk-ig-ep01-rewind.mp4`: 269,124,608 bytes, stored in `deliver/parts/` as 27 parts of at most 10,000,000 bytes |
| SHA-256 (full file) | `623d23823bdc62e38f7dbf816bd9cc6df1d7d5f0c52e8cc94720476bb20aec82` |
| Video | H.264 High L4.2, 1080x1920, 30 fps, 2,700 frames, yuv420p BT.709, 23.66 Mb/s average, closed 2 s GOPs |
| Audio | AAC-LC, 48 kHz stereo, 258 kb/s: **-14.0 LUFS integrated**, -1.4 dBTP true peak, 6.3 LU LRA |
| Container | MP4, moov atom at the front, no edit list, video and audio both start at 0.000 s |
| Captions | Burned in word by word (each word appears as it is spoken, the current word in brass). Sidecars: `captions.srt` (phrases), `captions-words.srt` (one word per cue) |
| Cover | `deliver/cover.jpg` (frame 0, the title card) |

## Reassemble

```bash
cd deliver
cat parts/dusk-ig-ep01-rewind.mp4.part* > dusk-ig-ep01-rewind.mp4
sha256sum -c SHA256SUMS.txt          # checks the full file and all 27 parts
```

On Windows, the `copy /b` line is in `deliver/manifest.json` under `reassemble.windows_cmd`.

## Script

- The voiceover is the brief's fallback, **verbatim, word for word** (145 words). Every branch was searched for a series
  bible or a Series A script for this episode, and none exists. The only "Rewind" script in the repo,
  `studio/src/episodes/rewind/episode.json`, is the YouTube What If proof clip: Pip, second person, 15-25 s. It is
  not a Series A script for Bea, so it did not override the fallback.
- Voice: Microsoft Edge neural voice `en-US-AndrewNeural` at -20 % rate through edge-tts, one take per sentence,
  with dramatic pauses between the sentences. No ElevenLabs key exists in the workspace, so the voice used 0
  ElevenLabs credits.
- The end card holds from 79.7 s to 90.0 s (10.3 s): "BEA, CHOOSE.", plaque **A — SAVE HER SISTER, WAKE AT 84.**,
  plaque **B — BREAK THE WATCH.**, "What would you do?", "Comment A or B", with the watch still ticking.

## How it was made

All picture and sound are original and made in code. No image model, video model, samples or stock were used.

- **Picture** (`src/`): `art.py` draws every set, prop and puppet piece as vector art (cairo). `paint.py` paints each
  one in an object-space painterly pass: layered brush strokes that follow the image's own edges, bristle streaks,
  a canvas weave and a faint impasto. The strokes are fixed to each object, so nothing boils from frame to frame.
  `shots.py` stages the 29 shots inside the proscenium. Each shot is a pure function of time, cut on the words.
  `render.py` composites each frame with 32 temporal samples (a 180-degree shutter that never crosses a cut),
  then adds the rewind look, curtain, proscenium, lights, captions, end card and grade.
- **The twins**: one cut-out profile rig. Bea wears wine with a brass ribbon and her sister wears ochre with a wine
  ribbon. Bea's hair goes from chestnut to grey to white across 13 painted head variants (17, 22, 27, 32, 45, 48,
  61 and 84), with expression swaps (neutral, wonder, sad, fierce, shock, asleep). Her sister stays seventeen.
- **The power's look**: on every rewind the shot's clock runs backwards and gets a brass grade, a ghost dial turning
  counter-clockwise, a ripple and motion echoes (a 4x longer shutter). It sounds like a backwards ratchet into a
  bell.
- **Sound** (`src/audio.py`): an original music-box waltz in A minor at one beat per second (the watch's tick) over a
  string pad, with stings on the slip, the 84 and the end card. 30-odd synthesised effects are cued to the picture:
  ticks, ratchets, the cup and splash, the train, stair thuds, fire, the phone, lipstick, wind, a heartbeat, gears,
  the glass crack and the rail grip. Music and effects are ducked under the voice. The mix is mastered to -14 LUFS
  with a 4x-oversampled look-ahead limiter.

## Benchmark (run before the full render)

Measured at full resolution (1080x1920), not half resolution, on frames 300-419 (10.0-14.0 s): the second-hand
rewind, the cup, captions and macro detail, which is the heaviest path. The machine has 8 vCPUs (Xeon 8488C) and no
GPU. Raw numbers are in `qa/benchmark.json`.

| Temporal samples | s/frame (8 workers) | s/frame per worker | Projected full render |
|---|---|---|---|
| 6 | 0.092 | 0.74 | 4.1 min |
| 12 | 0.121 | 0.97 | 5.4 min |
| 16 | 0.150 | 1.20 | 6.8 min |
| 24 | 0.219 | 1.75 | 9.9 min |
| **32 (chosen)** | **0.271** | **2.17** | **12.2 min** |

The 32-sample setting won because the projection fitted with hours to spare, so no setting was lowered. The
convergence test compared fewer samples with 32 on the worst of 6 moving frames: 12 samples gave SSIM 0.9962 (50.4
dB) and 16 gave 0.9963 (51.7 dB).

The encode candidates were compared frame by frame with the lossless render over 120 frames:

| x264 slow, tune film | Mb/s | VMAF mean / min | SSIM | PSNR-Y |
|---|---|---|---|---|
| CRF 18 | 16.1 | 95.66 / 92.32 | 0.99815 | 42.62 |
| CRF 16 | 21.3 | 96.42 / 93.83 | 0.99882 | 43.96 |
| **CRF 14 (chosen, VBV 24 Mb/s)** | 27.9 uncapped | 97.04 / 94.98 | 0.99923 | 45.34 |
| CRF 12 | 37.0 | 97.54 / 95.78 | 0.99949 | 46.80 |

Against the repo's premium references:

| | Native resolution | Video bitrate | Bits per pixel | Audio | Loudness |
|---|---|---|---|---|---|
| zipper-sfx-only (2026-12-26) | 720x1280, upscaled | 5.32 Mb/s | 0.085 | 195 kb/s | -14.2 LUFS |
| otter-rock (2026-12-25) | 360x640 grid x3 | 4.56 Mb/s | 0.073 | 197 kb/s | -15.0 LUFS |
| **This episode** | **1080x1920** | **23.66 Mb/s** | **0.38** | **258 kb/s** | **-14.0 LUFS** |

The actual render took 888 s for all 2,700 frames (0.33 s/frame wall clock). It ran as 18 chunks of 150 frames, each
in the foreground and resumable, and each written losslessly (FFV1). Each chunk was verified by decoding every frame
and matching it md5-for-md5 with what was rendered. Details are in `qa/render-log.json`.

## QA of the delivered MP4, forward and backward

Raw results are in `qa/qa.json`.

| Check | Result | Evidence |
|---|---|---|
| Duration, size, fps, frames | PASS | 90.000 s, 1080x1920, 30/1, 2,700 frames |
| Loudness -14 LUFS | PASS | ebur128 on the final AAC: I = -14.0 LUFS, true peak -1.4 dBTP, LRA 6.3 LU |
| No silence gap | PASS | silencedetect (-50 dB, 1.5 s): none |
| Black frames | PASS | none. The darkest frame has a mean luma of 39.3/255 |
| Frozen frames | PASS | no run of 10 or more near-identical frames. The end card is animated (ticking watch, grain) |
| Forward pass | PASS | 2,700 frames decoded start to end. The median frame-to-frame change is 2.09/255 |
| Backward pass | PASS | The file was decoded again from the end, one 2 s GOP at a time (45 independent seeks), and walked end to start. All 2,700 frames are bit-identical to the forward decode. 28 planned cuts. 8 jumps fall outside a cut, and each is a designed event: the impact flash and crack (69.4 s), the 84 flash (62.0 s) and the backcloths whipping in (26.7 s). None are unexplained |
| Encode fidelity | PASS | VMAF mean 96.83 and min 93.73 over all 2,700 frames against the lossless render. SSIM 0.9988, PSNR-Y 44.6 dB |
| A/V sync | PASS | The decoded audio matches the master to 0.00 ms at 1 s, 45 s and 80 s |
| Caption sync | PASS | Whisper small.en on the delivered audio matched 138 of 145 words. Caption onsets vs heard onsets: median -15 ms, mean 80 ms, p90 144 ms, 84 % within 100 ms. The 7 misses are spelling only ("ten" heard as "10", "theatre" as "theater", "missed train" as "mistrain"). Whisper also repeated "Bea, choose" over the music-only end card, where the voice stem is silent (peak -64 dBFS) |
| Voice clarity | PASS | On every word, the voice is at least 6.2 dB above music plus effects (median 18.1 dB) |
| Safe margins | PASS | Every caption and end-card text box on every frame lies inside x 96-930, y 250-1500, clear of the Reels top bar, right-hand buttons and bottom caption strip |
| Contact sheets | PASS | `qa/contact-sheet-keyframes.jpg` has one key frame per beat (reviewed before the render; weak frames such as the spill, the fall, the phone, the mirror, the slip and the rail grip were restaged). `qa/contact-sheet-final.jpg` has a frame every 1 s plus the last frame, from the final MP4. `qa/contact-sheet-reverse.jpg` is the same, end to start |

## Known limits

- The voice is a free neural TTS. It is clear but flatter than a human or ElevenLabs read.
- The puppets are paper-theatre cut-outs: limbs pivot and faces swap between painted expressions instead of
  morphing.
- The average bitrate (23.66 Mb/s) is under Instagram's 25 Mb/s Reels limit, and the file (269 MB) is under the 300 MB
  API limit. Some single seconds peak at 31 Mb/s. If an API upload rejects that, re-encode with a tighter VBV
  (`src/assemble.py`, about 4 minutes).

## Reproduce

Requirements: Python 3.11 with numpy, scipy, opencv-python-headless, cairocffi, Pillow, soundfile, pyloudnorm,
edge-tts (and faster-whisper for QA), plus ffmpeg 7 with libvmaf. Fonts are bundled (`fonts/`, SIL OFL).

```bash
python src/tts.py -20%          # narration takes (the delivered takes are in vo/; edge-tts can vary run to run)
python src/timeline.py          # word times, caption groups
python src/assets.py            # paint every plate and puppet piece
python src/render.py contact    # key-frame contact sheet
python src/bench.py             # benchmark
SAMPLES=32 python src/render.py chunks 0 17
python src/audio.py             # score, effects, mix, master
python src/assemble.py && python src/qa.py && python src/deliver.py
```

## Delivery

Keybase was unavailable in this workspace: there is no `keybase` binary, no Keybase config and no credentials. No
credentials were invented. The episode is delivered as this branch and its pull request. The Twilight and Midnight
held videos are not in this repo or workspace, and nothing outside this folder was touched.
