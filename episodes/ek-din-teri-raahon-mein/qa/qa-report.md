# QA report: ek-din-teri-raahon-mein-voxel-premium.mp4

**Verdict: pass.** No confirmed defect remains in the final MP4. The checked file is 101,347,941 bytes with SHA-256
`1e7b7b819580d9a80894b0938bc8cb32f9c200277593e872a1a4d1d1c5e7e110`, the same file that is split into `parts/`.

Three scripts produced the raw results in this folder:

- `qa.py` wrote `qa.json`: specs, loudness, frame statistics, the loop, the audio seam, cloth and ride motion.
- `qa_deep.py` wrote `qa_deep.json`: a forward and backward frame-by-frame pass, plus a comparison of every decoded frame with its rendered master PNG.
- `audio_check.py` wrote `audio_check.json`: the decoded audio against the master score.

The scripts are in `../source/`.

## 1. Container and decode

| Check | Result |
|---|---|
| `ffprobe` | 1080 x 1920, 30/1 fps, 1005 frames, 33.500000 s, H.264 High 4.2, AAC-LC 48 kHz stereo. The full list is in `spec-table.md` |
| Strict decode: `ffmpeg -v error -xerror -err_detect explode -i FILE -map 0 -f null -` | Exit code 0, and nothing on stderr |
| Faststart | The top-level boxes are `ftyp`, `moov`, `free`, `mdat`, so the index comes before the media data |
| Chunks | All 10 chunk files decode with 0 errors. Chunks 01 to 09 have 100 frames each, and chunk 10 has 105 |

## 2. Picture, frame by frame (forward and backward)

| Check | Result |
|---|---|
| Frames decoded | 1005. The video was decoded twice: in grayscale for these passes, and in RGB for section 6. Frame differences were computed forward and again backward, and the two passes agree |
| Single-frame pops (a frame unlike both neighbours while the neighbours agree) | None |
| Motion spikes (frame-to-frame MAD over 6 and over 3 times its local median) | None |
| Black, blank (flat) and frozen frames | None |
| Frame-to-frame MAD (8-bit levels) | Median 9.67, p95 21.13, maximum 28.46 at f248 (8.27 s, while the camera circles behind her in the wind) |
| Mean luma range | 28.52 to 109.16 |
| Clipping | At most 0.99% of a frame is blown to white (f323, the morph glow). Crushed black is at most 0.009% |

## 3. Chunk seams

| Seam | MAD | Local median MAD | Ratio | Luma step |
|---|---|---|---|---|
| f99 / f100 | 15.987 | 15.629 | 1.02x | +0.53% |
| f199 / f200 | 7.266 | 7.391 | 0.98x | -1.69% |
| f299 / f300 | 8.944 | 8.938 | 1.00x | -0.29% |
| f399 / f400 | 11.447 | 11.887 | 0.96x | +0.06% |
| f499 / f500 | 6.007 | 5.622 | 1.07x | -0.32% |
| f599 / f600 | 6.396 | 6.704 | 0.95x | -1.02% |
| f699 / f700 | 12.568 | 12.525 | 1.00x | +0.33% |
| f799 / f800 | 8.763 | 8.709 | 1.01x | +2.39% |
| f899 / f900 | 8.697 | 7.845 | 1.11x | -1.41% |

## 4. The fixed defects, measured on the final MP4

The first-cut values come from the first-cut master PNGs. The final values come from frames decoded from the
delivered MP4.

| Defect | Frames | First cut | Final |
|---|---|---|---|
| Exposure jump entering the world | f357 | +21.30% mean luma in one frame | +0.60%. The largest step in f352-362 is +1.10% |
| Exposure drop leaving the world | f850 | -15.06% | -0.27%. The largest step in f845-855 is -0.29% |
| Camera whip, sit to ride | f452-455 | About 3 m of camera travel in 4 frames. The camera's distance to the nearest surface jumped from 0.28 m to 0.82 m at f454-455 | MAD 9.84-10.86 over f448-458, with no spike. The distance to the nearest surface changes smoothly (0.68 m, then 0.65 m) and stays at least 0.43 m over f430-470. This was re-measured on the final scene files |
| Dupatta jolt from the walk | f373-374 | Heading snaps of 12, 10 and 19 degrees (f345, f372, f392). A lunge from 1.0 to 3.4 m/s at f372-373 threw the cloth, and it was still flaring at f388-394 | The walk peaks at 1.44 m/s, 2.5 m/s² and 7.2 degrees per frame. MAD 9.07-12.05 over f369-378, with no spike. The dupatta hangs naturally at f388-394 (`walk-before-after.png`) |
| Haze step at the portal | f294-356, f616-657, f849-910 | The whole ray through the portal was hazed with the far space's settings | Each piece of the ray is hazed by its own space. Over f291-297, where the portal opens, the luma steps stay within 1.36%. Frames that never look through the portal are bit-identical to the old renderer (f100 and f602 were re-rendered and compared) |
| Bare beige canvas | f911-912 | The canvas showed for 2 frames as the painting re-formed | Continuous. Luma steps over f906-915 stay within 1.23%, and MAD is 6.49-9.76 |

These windows were also checked at the edges of the re-rendered ranges, and nothing changes abruptly where new
frames meet old ones:

| Edge | Window | MAD | Largest luma step |
|---|---|---|---|
| f601 / f602, f615 / f616, f657 / f658 | f600-603, f614-617, f656-659 | 6.37-22.46 (22 is the fast ride, the same as its neighbours) | -1.02% at f600 |
| f825 / f826 | f824-827 | 5.72-5.89 | +0.97% at f825 |

`defect-frames.png` shows 6 consecutive frames around each fix, all decoded from the final MP4. They were
reviewed by eye, and none shows a pop, flash, whip, jolt or blank canvas.

## 5. Loop

| Check | Result |
|---|---|
| f1004 against f0 | MAD 0.919, against a median of 9.67 between consecutive frames (ratio 0.095) |
| Mean luma, f1004 / f0 | 109.03 / 109.01 |
| Audio across the loop point | The decoded sample step at the seam is 0.0449. The median step is 0.0102 and the p99 is 0.0747, so there is no click |

## 6. Decoded frames against the rendered masters

| Check | Result |
|---|---|
| PSNR, all 1005 frames | Median 39.19 dB, minimum 34.87 dB at f311. f311 and f313 are the only frames below 35 dB |
| f311 by eye | This is the morph midpoint, full of small flying tiles plus film grain, which is the hardest content for the encoder. A 2x side-by-side crop of its worst 360 px window shows no blocking or smearing |
| Frame order | 41 frames at chunk seams and re-render edges were compared with their own master and their neighbours' masters. Each one matches its own master best, so there are no dropped, duplicated or shifted frames, and the picture stays on the score's timing |

## 7. Audio

| Check | Result |
|---|---|
| Loudness | -14.0 LUFS integrated, LRA 4.8 LU, true peak -1.4 dBTP, sample peak -1.5 dBFS |
| Offset against the master score | 0 samples (0.0 ms) |
| Decoded against master | SNR 36.0 dB. The 50 ms envelope correlation is 0.99999, with a maximum difference of 0.22 dB |
| Dropouts | No silent run longer than 10 ms |
| Clipped samples | 0 |
| Length | 1,608,000 master samples. The decoded stream has 1,608,704 samples (AAC end padding), and the stream duration is 33.500000 s |

## 8. Motion data

| Check | Result |
|---|---|
| Cloth (368 particles, f129-916) | The highest particle speed is 4.74 m/s. The largest frame-to-frame change of the median speed is 6.41 m/s², and no frame is without motion |
| Ride (f460-848) | The bike travels 44.26 m, at up to 4.15 m/s (mean 3.42). The camera peaks at 6.4 m/s and 5.21 m/s² |

## 9. Reviewed and left unchanged

These items were looked at, judged to be content rather than defects, and left as they are:

- **Luma ramps:** f225-226 (-5.7%, -6.0%), f326-329 (-6.0% to -10.6% per frame as the morph glow fades), f378 (-5.4%), f627 and f631 (+7.1%, +6.4%), f721 (-5.8%), and f786-787 (+5.7%, +6.4%).
  - Each is a smooth change over several frames, with every neighbouring frame moving the same way.
  - None is a single-frame pop.
  - All of them are in the first cut too.
  - At f378 the drop is concentrated in the top-right of the frame, where the tree canopy moves into view, and it continues over f376-379.
- **Cloth spike:** one cloth sample reaches 7.89 m/s at a shutter sub-sample (f455.75), as she lands on the carrier. This comes from the original simulation, and the frames around it show no jolt (row 4 of `defect-frames.png`).
- **f311 and f313:** see section 6.

## 10. Delivery

- `parts/SHA256SUMS.txt` lists the joined file and all 21 parts. `parts/manifest.json` and `parts/MANIFEST.md` give the per-part sizes and hashes.
- The parts were joined and the result matched the SHA-256 above. This was done twice: when they were created, and again in a fresh clone of this branch.
