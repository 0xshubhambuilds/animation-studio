#!/usr/bin/env bash
# Assemble the numbered chunk files + the synthesized score into the final MP4 (video stream copied, no re-encode).
# usage: assemble.sh OUT.mp4 SCORE.wav
set -euo pipefail
ROOT=/projects/sandbox/.scratch
FF=$ROOT/bin/ffmpeg
OUT=$1
WAV=$2
LIST=$ROOT/ek/chunks/concat.txt
: > "$LIST"
for k in $(seq 1 10); do
  f=$(printf "%s/ek/chunks/chunk%02d.mp4" "$ROOT" "$k")
  [ -f "$f" ] || { echo "missing $f"; exit 1; }
  echo "file '$f'" >> "$LIST"
done
"$FF" -v error -y -f concat -safe 0 -i "$LIST" -c copy "$ROOT/ek/video_concat.mp4"
"$FF" -v error -y -i "$ROOT/ek/video_concat.mp4" -i "$WAV" -map 0:v:0 -map 1:a:0 -c:v copy \
  -c:a aac -b:a 256k -ar 48000 -ac 2 -t 33.5 \
  -metadata title="Ek Din Teri Raahon Mein" \
  -metadata comment="Original voxel short; music is an original synthesized instrumental. Local file, not published." \
  -movflags +faststart "$OUT"
echo "wrote $OUT ($(stat -c %s "$OUT") bytes)"
