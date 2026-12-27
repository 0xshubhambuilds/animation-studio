# Spec table: ek-din-teri-raahon-mein-voxel-premium.mp4

These values were measured on the delivered file with `ffprobe` and `qa.py`.

| Property | Value |
|---|---|
| File name | `ek-din-teri-raahon-mein-voxel-premium.mp4` |
| Size | 101,347,941 bytes |
| SHA-256 | `1e7b7b819580d9a80894b0938bc8cb32f9c200277593e872a1a4d1d1c5e7e110` |
| Container | MP4 (`mov,mp4,m4a,3gp,3g2,mj2`), faststart, duration 33.500000 s, overall bit rate 24,202,493 b/s |
| Video codec | H.264 High profile, level 4.2 |
| Resolution | 1080 x 1920 (9:16, rendered natively vertical) |
| Frame rate | 30/1, constant (`r_frame_rate` and `avg_frame_rate` are both 30/1) |
| Frames | 1005 (`nb_frames`, and 1005 frames decoded) |
| Pixel format and colour | yuv420p, 8-bit, BT.709 primaries, transfer and matrix, limited (tv) range |
| Video bit rate | 23,929,201 b/s |
| Video encoder | libx264, preset slow, CRF 16, tune film, keyint 60, min-keyint 30, scenecut off, closed GOP, aq-mode 3 |
| Audio | AAC-LC, 48,000 Hz, stereo, 263,942 b/s (256 kb/s target), 1572 packets, duration 33.500000 s |
| Loudness | -14.0 LUFS integrated, LRA 4.8 LU, true peak -1.4 dBTP, sample peak -1.5 dBFS |
| Loop | The last frame (f1004) matches the first (f0): mean absolute difference 0.92 levels, against a median of 9.67 between consecutive frames |
| Renderer | `vox`, a custom Rust voxel path tracer. It uses 12 samples per pixel, thin-lens depth of field, shutter motion blur, haze with aerial perspective, and a portal that links two scene spaces |
| Post | Intel Open Image Denoise, bloom, tonemap and grade, film grain 0.004, dither. Frames are written as 1080 x 1920 PNG masters |
| Cloth | Dupatta simulation, 46 x 8 particles (368), frames 129-916 |
| Music | Original synthesized instrumental: 12 bars at 85.97 BPM (santoor, bansuri-like flute, tanpura, strings, tabla) |
| Production | 1005 frames in 10 chunks of 100 frames (chunk 10 has 105). The chunks are joined by stream copy and muxed with the score |
