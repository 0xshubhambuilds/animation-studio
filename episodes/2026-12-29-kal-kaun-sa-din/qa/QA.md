# QA report: एआई सब जानता है? तो ‘कल’ कौन-सा दिन है?

All numbers below were measured on the delivered file, `hindi-premium-3d-dusk-ig-yt.mp4`, by `src/qa.py` and `src/transcribe.py` (Whisper large-v3). Raw output is in this folder.

## Delivery

| | |
|---|---|
| Keybase | `/keybase/private/shubhamsrock09/dusk-facts/29-december/hindi-premium-3d-dusk-ig-yt.mp4` |
| Size | 87,130,459 bytes |
| SHA-256 | `70ef59e8d238a42c56fcef77132bb89f4a94879a1c378935fae68bb435c93167` |
| Read-back check | Keybase copy read back: same size and SHA-256 (`keybase_verify.txt`) |
| Posted anywhere else | No |

## Container and streams (ffprobe)

| | Measured | Required |
|---|---|---|
| Video | H264 High, 1080x1920, yuv420p, BT.709, 24.7 Mb/s | H.264, 1080x1920 |
| Frame rate | 30/1 (avg 30/1) | 30 fps |
| Frames | 840 in the header, 840 decoded | 840 |
| Duration | 28.000 s (video 28.000 s, audio 28.000 s) | 28.000 s |
| Audio | AAC LC, 48000 Hz, 2 ch, 220 kb/s | AAC 48 kHz |

## Picture

- 840 frames decoded, 0 black frames, no frozen runs of 10+ frames, darkest frame mean luma 90.9.
- Motion spikes inside shots only at the designed calendar flips: 6.97, 7.00, 14.90, 14.93, 14.97, 15.00, 15.87, 15.90, 15.93, 15.97 s.
- Contact sheet every 0.5 s plus the last frame (`contact-sheet.jpg`) and both sides of every cut (`cuts-sheet.jpg`) reviewed for all 8 shots: cast and wardrobe match the bible in every shot; the calendar reads १४ blue / १५ आज / १६ orange, with blue on “धोए थे” (7.0, 14.9 s), orange on “धोऊँगा” (10.2, 15.9 s) and blue again on the punchline (24.8 s); Meera lets go of the sponge at 25.05 s and it lands in Kabir's palm at 25.3 s; the last frame is clean (caption only, no outro, watermark or CTA).
- Geometry check of every frame and its motion-blur subframes (`src/geomcheck.py`, `geomcheck_final.txt`): no garment spikes, no subframe jumps except the calendar flips and the phone leaving Meera's hand off-screen in shot 3. Remaining contacts are hidden: Meera's hands touching behind the phone (2.5-3.7 s), her right hand behind the calendar (23.2-24.0 s) and fingertips on the table as she lets go of the cup (blurred, 20.9-21.0 s).

### Found and fixed in this QA pass (`geomcheck_before_fix.txt`)

| Problem in the first render | Fix | Re-rendered |
|---|---|---|
| Meera's left forearm ran through her belly (hand poking out of the kurta) in shots 2, 4, 7 and 8: the phone's table spot was out of her left hand's reach and her idle hand rested 18 cm from her centre | She lowers the phone to her side and keeps it there; it is on the table from shot 3 (off-screen). Her idle left arm hangs at her side | shots 2, 4, 7, 8 |
| A 3 m streak across shot 8 (24.73 s): the T-shirt solidify used even offset, which shot one folded vertex out for a few subframes; motion blur smeared it | Garments solidify without even offset and with a 1.0 clamp | all affected frames |
| Kabir's hands sank 2-4 cm into the table (thumbs through the top) | Wrist 1.8 cm higher, flatter pitch, hand rolled 28° onto the little-finger side, thumb straight | shots 3, 4, 6, 7, 8 |
| Kabir's hand spun for half a frame at 6.05, 8.05 and 22.98 s (ghosted hand under motion blur): quaternion keys flipped sign | Quaternion keys kept on one hemisphere (hands, phone, sponge, camera) | yes |

635 of 840 frames were re-rendered. Shot 1 and shot 5 keep the first render: in shot 1 only a garment's inner shell changed (inside the body, and no transient shows in those frames), and a test re-render of a shot 5 frame differed from the old one only along the dupatta edge. The seams between old and new frames (69-72, 613-614, 625-626) show no pop.

## Audio

| | Measured | Required |
|---|---|---|
| Integrated loudness | -16.0 LUFS (LRA 2.1 LU) | -16 LUFS |
| True peak | -2.9 dBTP (sample peak -2.93 dBFS) | ≤ -1 dBTP |
| Clipped samples | 0 | 0 |
| Gaps ≥ 0.6 s below -50 dB | 0 | none |
| Clicks (sample jumps > 0.35) | 0 | none |
| Music / other voices | none / none | none |
| SFX under the VO | phone tap 0.1 s: 16.0 dB, calendar flick 4.0 s: 16.0 dB, calendar flick 5.0 s: 16.0 dB, calendar flick 7.0 s: 16.0 dB, calendar flick 10.2 s: 16.0 dB, whoosh 14.9 s: 16.0 dB, whoosh 15.9 s: 16.0 dB, chai cup 20.8 s: 16.0 dB, calendar flick 24.8 s: 16.0 dB (sponge: silent) | 14-18 dB |

### Cue timing (speech onset in the final mix)

| Cue | Onset | Ends | Line |
|---|---|---|---|
| 0.0 | 0.055 (+55 ms) | 1.565 | एआई ‘कल’ पर अटक गया! |
| 2.0 | 2.040 (+40 ms) | 3.480 | माँ ने सिर्फ़ ‘कल’ लिखा। |
| 3.9 | 3.945 (+45 ms) | 5.455 | बीता हुआ या आने वाला? |
| 5.8 | 5.845 (+45 ms) | 7.625 | “मैंने कल बर्तन धोए थे।” |
| 7.8 | 7.845 (+45 ms) | 9.050 | यानी बीता हुआ कल। |
| 9.2 | 9.245 (+45 ms) | 10.640 | “मैं कल बर्तन धोऊँगा।” |
| 10.8 | 10.845 (+45 ms) | 12.095 | यानी आने वाला कल। |
| 12.4 | 12.445 (+45 ms) | 14.055 | एआई पूरा वाक्य देखता है। |
| 14.2 | 14.245 (+45 ms) | 16.460 | सुराग हैं ‘धोए थे’ और ‘धोऊँगा’। |
| 16.5 | 16.540 (+40 ms) | 18.345 | असली समझदारी है कॉन्टेक्स्ट पकड़ना। |
| 18.5 | 18.545 (+45 ms) | 20.880 | वरना एआई अंदाज़ा लगाएगा या पूछेगा। |
| 21.1 | 21.145 (+45 ms) | 22.920 | बेटा बोला, “माँ, कल धोऊँगा।” |
| 23.0 | 23.040 (+40 ms) | 23.705 | माँ बोलीं, |
| 24.0 | 24.045 (+45 ms) | 25.840 | “ये तूने कल भी कहा था!” |
| 26.2 | 26.245 (+45 ms) | 27.605 | तुम्हारा ‘कल’ कब आएगा? |

The comeback starts at 24.045 s and ends at 25.84 s; the final question starts at 26.245 s, so the pause before it is 0.40 s.

## Transcription of the final MP4 (Whisper large-v3)

- Phrase by phrase (15 cue windows, no shared context): **71/71** script words heard.
- Line by line (the brief's 8 timed lines, contiguous 0-28 s, word timestamps): **71/71**.
- Spelling variants Whisper uses for the same sounds are accepted: AI/एआई, यानि, है/हैं, धोऊंगा/धोओंगा, मा for माँ, अंडाजा, समुझदारी, कॉंटेक्स्ट.
- Word boundaries Whisper moves are reported, not hidden: “माँ ने” comes out as one word “माने” in the phrase and line windows (and as “मा ने” when the first two lines are transcribed together); Kabir's “धोऊँगा” comes out as “धो उंगा” or “धोँगा”. A one-off A/B of five slower or respelled takes of the “माँ ने” phrase flipped between the two spellings with the context window in every case, so the take was kept.

| Cue | Script | Heard |
|---|---|---|
| 0.0 | एआई ‘कल’ पर अटक गया! | AI कल पर अटक गया. |
| 2.0 | माँ ने सिर्फ़ ‘कल’ लिखा। | माने सिर्फ कल लिखा |
| 3.9 | बीता हुआ या आने वाला? | बीता हुआ या आने वाला |
| 5.8 | “मैंने कल बर्तन धोए थे।” | मैंने कल बर्तन धोए थे |
| 7.8 | यानी बीता हुआ कल। | यानि बीता हुआ कल |
| 9.2 | “मैं कल बर्तन धोऊँगा।” | मैं कल बर्तन धोऊंगा. |
| 10.8 | यानी आने वाला कल। | यानि आने वाला कल |
| 12.4 | एआई पूरा वाक्य देखता है। | AI पूरा वाक्य देखता है. |
| 14.2 | सुराग हैं ‘धोए थे’ और ‘धोऊँगा’। | सुराग है धोए थे और धोओंगा |
| 16.5 | असली समझदारी है कॉन्टेक्स्ट पकड़ना। | असली समुझदारी है कॉंटेक्स्ट पकड़ना |
| 18.5 | वरना एआई अंदाज़ा लगाएगा या पूछेगा। | वरना एआई अंडाजा लगाएगा या पूछेगा. |
| 21.1 | बेटा बोला, “माँ, कल धोऊँगा।” | बेटा बोला मा कल धो उंगा |
| 23.0 | माँ बोलीं, | मा बोली |
| 24.0 | “ये तूने कल भी कहा था!” | ये तूने कल भी कहा था |
| 26.2 | तुम्हारा ‘कल’ कब आएगा? | तुम्हारा कल कब आएगा? |

## Captions

- 15 cues, text identical to the script (71 words), cue times identical to the cue sheet, at most 2 lines.
- Required spellings present: माँ ×3, धोऊँगा ×3, कॉन्टेक्स्ट ×1, अंदाज़ा ×1, आएगा ×1.
- Every caption box is inside the safe area (top 180, bottom 360, left 100, right 160 px): [248,1265-763,1497], [280,1265-739,1497], [278,1265-743,1497] … (all 15 in `qa.json`).
- Noto Sans Devanagari Bold, white with a dark-navy outline; कल #FFDD6B, past #75D8FF, future #FFB279. Each cue fades in over 0.08 s and out over 0.06 s, so there is one blank frame between back-to-back captions.

## Known compromises

- **Voice:** no "Samay" voice is reachable from this sandbox (none is defined in the repo, and the ElevenLabs Samay voices need a key that does not exist here). Samay = edge-tts `hi-IN-MadhurNeural`, the repo's established Hindi route and the closest match to the earlier Hindi reel's narrator (speaker similarity 0.845). See `bible/sharma-home/voice.md`.
- **TTS spelling hints** (input only, captions unchanged): धोऊँगा is sent as धोऊँऊँगा and माँ as मां.
- **Render:** Cycles CPU at 900x1600, 10 samples (12 in shot 1) with OpenImageDenoise, Lanczos-upscaled to 1080x1920. Full resolution at 16 samples would have taken about 13 hours.
- **Characters** are stylized CC0 Blender Studio base meshes with a procedural rig and wardrobe. The kurta's sleeve and neckline edges are slightly ragged up close, and Meera's left arm is mostly hidden by the dupatta in the two-shots.
- Captions sit just inside the bottom safe line, so in shot 2 they cover the lower half of the calendar for 3.9-5.8 s.
