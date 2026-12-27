#!/usr/bin/env bash
# Resumable final render: 1005 frames in numbered chunks of 100 frames (chunk10 = 900-1004).
# usage: render.sh BUDGET_SECONDS [first_chunk last_chunk]
# Renders missing frames (--skip) until the budget runs out; every chunk whose frames are all present is encoded
# to ek/chunks/chunkNN.mp4 (final encode settings, video only). Safe to re-run any number of times.
set -u
ROOT=/projects/sandbox/.scratch
BUDGET=${1:-1700}
C0=${2:-1}
C1=${3:-10}
END=$(( $(date +%s) + BUDGET ))
mkdir -p "$ROOT/ek/render" "$ROOT/ek/chunks" "$ROOT/ek/logs"
FF=$ROOT/bin/ffmpeg

chunk_range() { # chunk number -> "a b"
  local k=$1
  local a=$(( (k - 1) * 100 ))
  local b=$(( a + 99 ))
  if [ "$k" -eq 10 ]; then b=1004; fi
  echo "$a $b"
}

encode_chunk() {
  local k=$1 a=$2 b=$3
  local n=$(( b - a + 1 ))
  local out=$(printf "%s/ek/chunks/chunk%02d.mp4" "$ROOT" "$k")
  [ -f "$out" ] && return 0
  "$FF" -v error -y -framerate 30 -start_number "$a" -i "$ROOT/ek/render/f%05d.png" -frames:v "$n" \
    -vf "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p" \
    -c:v libx264 -preset slow -crf 16 -tune film -profile:v high -level:v 4.2 \
    -x264-params "keyint=60:min-keyint=30:scenecut=0:open-gop=0:aq-mode=3" \
    -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv \
    -an -movflags +faststart "$out.part.mp4" && mv "$out.part.mp4" "$out" && echo "encoded $(basename "$out") ($n frames)"
}

for k in $(seq "$C0" "$C1"); do
  read a b < <(chunk_range "$k")
  missing=0
  for f in $(seq "$a" "$b"); do
    [ -f "$(printf "%s/ek/render/f%05d.png" "$ROOT" "$f")" ] || missing=$((missing + 1))
  done
  if [ "$missing" -gt 0 ]; then
    left=$(( END - $(date +%s) ))
    if [ "$left" -le 30 ]; then echo "budget exhausted before chunk $k"; break; fi
    echo "chunk $k: frames $a-$b, $missing missing, ${left}s budget left"
    timeout "$left" "$ROOT/vox/target/release/vox" --models "$ROOT/ek/models.bin" --mats "$ROOT/ek/materials.json" \
      --frames "$ROOT/ek/frames" --out "$ROOT/ek/render" --from "$a" --to "$b" --spp 12 --w 1080 --h 1920 \
      --grain 0.004 --skip 2>> "$ROOT/ek/logs/render.log"
    rm -f "$ROOT"/ek/render/*.part
  fi
  missing=0
  for f in $(seq "$a" "$b"); do
    [ -f "$(printf "%s/ek/render/f%05d.png" "$ROOT" "$f")" ] || missing=$((missing + 1))
  done
  if [ "$missing" -eq 0 ]; then encode_chunk "$k" "$a" "$b"; else echo "chunk $k incomplete ($missing missing)"; break; fi
done
echo "rendered frames: $(ls "$ROOT/ek/render" | grep -c '\.png$') / 1005"
tail -1 "$ROOT/ek/logs/render.log" 2>/dev/null
