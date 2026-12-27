# Dusk YT series B, Episode 1: CANCEL

Planned slot: 19:00 IST, 27 Dec 2026. This is a private review copy and has not been posted or published anywhere.
Working title: "Everyone Got a Superpower Except You. Yours Cancels Theirs."

| | |
|---|---|
| File | `dusk-yt-ep01-cancel.mp4`, stored here as 12 parts of at most 10,000,000 bytes each (`deliver/parts/`) |
| Size | 110,513,761 bytes |
| SHA-256 | `97fa3eb43fc311c33e92a46c15e5cc0dc38e3e15ff3c8bb1f607e86a49513104` |
| Video | H.264 High, 1080 x 1920 (9:16, native vertical), 30/1 fps, 2700 frames, yuv420p, BT.709 tagged, 9.49 Mb/s |
| Duration | 90.000 s |
| Audio | AAC-LC, 48 kHz stereo, 320 kb/s. Measured from the MP4: -14.0 LUFS integrated, -1.2 dBTP true peak, LRA 6.6 LU |
| Captions | Word-by-word captions burned into the picture. Sidecar files: `deliver/dusk-yt-ep01-cancel.srt` (58 cues) and `.words.json` (139 words) |
| Contact sheet | `contact-sheet.jpg`: one frame per beat, taken from the final MP4 |
| Credits | 0 ElevenLabs credits, and no other paid service was used |

Keybase was not available: the workspace has no `keybase` client and no Keybase credentials. The parts, checksums
and manifest are delivered through this branch instead.

## Reassemble

```bash
cd episodes/cancel/deliver
cat parts/dusk-yt-ep01-cancel.mp4.part{01..12} > dusk-yt-ep01-cancel.mp4
sha256sum -c SHA256SUMS.txt        # checks the whole file and all 12 parts
```

On Windows (cmd), run the `copy /b ...` line given in `deliver/manifest.json` under `reassemble.windows_cmd`.

## What is in it

- **Voiceover.** The fallback voiceover, used verbatim and word for word: 139 words, 16 lines. No series bible or
  "Cancel" script exists on any branch or in the workspace, so the fallback applied. The voice is one edge-tts take
  (`en-US-AndrewNeural`, rate -12%, the 96 kb/s stream). `source/place_voice.py` cuts that take only inside its
  silent gaps between lines and places each line on its beat. The words are not re-synthesized or time-stretched,
  and narration runs from 0.96 s to 70.75 s.
- **Pacing for 90 s.** Each line gets a visual beat. A wordless cliffhanger follows from 71.3 s: the train pulls in,
  the doors open, he looks at the doors, then at the shadows, then at the card. The end card runs from 77.5 s to
  90.0 s with `BROTHER, CHOOSE.`, `A — STAY ON THE PLATFORM`, `B — STEP INTO THE SHADOW`, `COMMENT A OR B` and the
  line `EPISODE 2 GOES WHERE YOU SEND HIM`.
- **Look (series B, locked).** A bright civic city in clean daylight: transit cards, line badges, wayfinding, yellow
  tactile paving, bus and metro. It uses crisp flat shapes with soft shading (gradients, contact shadows, a white
  sun rim) in a blue / yellow / white palette. The night scenes keep that palette: deep blue sky, white station
  light and yellow signs. The shadows are the only dark element. Nothing comes from the brass/wine IG style.
  Everything is drawn natively at 1080 x 1920, with no crops of a landscape render.
- **Cast.** Sol (the older sister: yellow rain jacket, bob) and her little brother (blue hoodie), plus Volt, the
  strongman, the flyer and the shadows. All are costumes on the studio's one rig, so no character drifts between
  shots. The faces use the rig's expressions plus three added here: strain, determined and sad.
- **Sound.** All of it is synthesized in `source/make_audio.py` with seeded randomness: an original score at
  112 bpm (bright, then tense, then night, then outro), 122 effect events cued to the picture, and ambiences per
  location. It also reuses four clips from the repo's starter library (laugh, dizzy, gasp, power_down). The score
  ducks under the voice, effects land in the pauses after their words, and the master uses a look-ahead true-peak
  limiter.
- **Fonts.** Overpass (signage, captions) and Public Sans, both SIL OFL, both local files in `studio/public/cancel/fonts`.

## Benchmark (step 1)

**Render speed.** Measured on two representative 90-frame segments at full 1080 x 1920 PNG (Remotion, Chrome
headless, concurrency 8, an 8-core CPU, no GPU):

| Segment | Full res | Half res (540 x 960) |
|---|---|---|
| S02, day concourse (skyline, glass wall, two characters) | 0.193 s/frame (5.18 fps) | 0.077 s/frame |
| S15, night platform (shadows with aura, light ribbons) | 0.266 s/frame (3.76 fps) | 0.089 s/frame |

The projection was 2700 frames x about 0.23 s, roughly 10.5 minutes. The first full pass took about 10 minutes of
render time (16:11 to 16:40 IST, including fix-and-re-render of four chunks). Every later pass also stayed at full
quality. `qa/render-log.txt` has every chunk.

**Encode quality.** This was measured against the repo's existing premium standard on the same two segments, with
VMAF, PSNR and SSIM computed against a lossless reference of the same frames (`qa/benchmark-encode.json`):

| Setting | Day VMAF / PSNR | Night VMAF / PSNR | kb/s (day / night) |
|---|---|---|---|
| otter-rock standard: CRF 17, preset medium | 97.30 / 47.4 dB | 98.94 / 46.6 dB | 5,810 / 8,029 |
| zipper standard: CRF 23, preset slow | 95.58 / 43.9 dB | 97.74 / 43.2 dB | 2,578 / 3,335 |
| CRF 14, slower, tune animation | 97.99 / 50.2 dB | 99.34 / 49.1 dB | 7,082 / 9,751 |
| CRF 12, slower, tune animation | 98.18 / 51.2 dB | 99.44 / 50.0 dB | 9,212 / 12,841 |
| **CRF 10, veryslow, tune animation (chosen)** | **98.32 / 52.1 dB** | **99.50 / 50.8 dB** | 11,474 / 16,161 |

The chosen setting beats both repo standards on every metric. The whole film averages 9.49 Mb/s. Resolution, frame
rate and the lossless PNG intermediate were never reduced.

## Process

1. Benchmark (above).
2. Contact sheet and self-review before the full render. The review found and fixed these frames: the flyer drawn
   twice after he boards; the strongman's hands not reaching the chair (IK added); the leash floating and its
   handle leaving the frame; the card's glyph overlapping CANCEL; hook frame 0 being blank; the pocket glow too
   faint; end-card lines past the safe area; captions wrapping to two lines (they are now split by measured width);
   and captions blinking off between groups inside a sentence.
3. Chunked foreground render: 9 chunks of 300 frames to lossless PNG. `source/render_chunks.py` decodes and checks
   every frame of a chunk (count, 1080 x 1920, not blank, not frozen, sha256) before marking it `done.json`, so the
   render resumes at the first unverified chunk. A chunk that failed review was re-rendered at full quality.
   `qa/chunk-verification.jsonl` records the final state of each chunk.
4. Assembly (`source/assemble.py`): one x264 pass over all 2700 PNGs, then the AAC master and the mux.

## QA, forward and backward, on the final MP4

| Check | Result | Evidence |
|---|---|---|
| Resolution, fps, duration, frames | PASS | ffprobe: 1080 x 1920, 30/1, 90.000 s, 2700 frames counted |
| Loudness -14 LUFS | PASS | ebur128 on the MP4: I -14.0 LUFS, true peak -1.2 dBTP. loudnorm reads -14.06 / -1.18 |
| A/V alignment | PASS | Both streams start at 0.000. The decoded AAC against the master WAV shows 0.0 ms lag |
| Black frames | PASS | None in a forward or backward scan of all 2700 frames, and none from ffmpeg blackdetect. Darkest frame has mean luma 42 |
| Frozen frames | PASS | No identical neighbours in either direction, none from ffmpeg freezedetect (-60 dB, 0.5 s), and no near-still run over 1 s |
| Continuity | PASS (reviewed) | `qa/qa-sheet-cuts.jpg` shows both sides of all 22 cuts. Forward and reversed sheets: `qa/qa-sheet-forward.jpg`, `qa/qa-sheet-backward.jpg` |
| Caption sync, render | PASS | The caption layer alone, rendered for all 2700 frames: on all 1258 frames with a spoken word, the right word is lit (median position error 2.9 px). All 1442 quiet frames are unlit |
| Caption sync, listening | PASS | faster-whisper small.en on the MP4's audio matched 135 of 139 words. Within phrases, 97.5% of caption starts fall within 200 ms of the heard word (median -33 ms). Each line's first caption appears 20 to 33 ms before the voice's measured onset |
| Words clear of music and effects | PASS (5 short words noted) | Speech band, 139 words: median voice margin 17.4 dB. Five short function words ("it", "the", "a") sit 0.3 to 3.0 dB over the bed |
| Safe margins | PASS | Captions in x 100..940 (widest group 777 px), y 1318..1422. End-card text in x 90..940, y about 294..1460 |
| Split parts and hashes | PASS | 12 parts of at most 10,000,000 bytes. Reassembly matches the full-file sha256 |

Caveat on the listening check: Whisper puts the first word after a long pause up to 1.8 s early (inside the
silence), so line starts are checked against the measured onset of the voice stem instead.

## Re-render

Requirements: Node 18+, the studio's npm install, ffmpeg/ffprobe, and Python 3.11 with numpy, scipy, pillow,
soundfile, pyloudnorm and edge-tts (faster-whisper only for the listening check).

```bash
cd studio && npm ci && npx remotion browser ensure
S=../episodes/cancel/source
python $S/place_voice.py               # voice.wav + words.json from the committed take (voice_take.mp3)
python $S/captions.py                  # caption groups by measured width
python $S/make_audio.py                # score, effects, mix, -14 LUFS master
python $S/render_chunks.py 0 1 2 3 4 5 6 7 8
python $S/assemble.py && python $S/qa.py ../deliver/dusk-yt-ep01-cancel.mp4 /tmp/qa
python $S/caption_sync.py ../deliver/dusk-yt-ep01-cancel.mp4 /tmp/qa
python $S/deliver.py ../deliver/dusk-yt-ep01-cancel.mp4 ../episodes/cancel/deliver
```

The scripts look for ffmpeg in `/root/.cache/cancel/tools/bin`; edit `FF`/`FP` at the top of each one if yours is
elsewhere.

## Notes before posting

- The voice comes from Microsoft's Edge read-aloud service through edge-tts, the same free route the repo's
  Moon and gravity episodes use. It needs no account and costs no credits. Check its terms for a monetized
  channel. A licensed TTS can replace it without touching the picture if its word timings feed `place_voice.py`.
- This was mixed by measurement, not by ear. Listen once on a phone before the slot.
