#!/usr/bin/env bash
# Encode the rendered animation frames to an mp4 + contact sheet.
set -uo pipefail

OUT="${OUT_DIR:-render_out}"
echo "== files =="
ls -la "$OUT" || true
ls -la "$OUT/anim" 2>/dev/null | tail -5 || true

if compgen -G "$OUT/anim/frame_*.png" > /dev/null; then
  N=$(ls "$OUT"/anim/frame_*.png | wc -l)
  echo "frames: $N"
  SRC="$OUT/anim/frame_%04d.png"
  if [ "$N" -lt 10 ]; then
    FR=6
  else
    FR=24
  fi
  ffmpeg -y -hide_banner -loglevel error -framerate "$FR" -i "$SRC" \
    -vf "scale=iw*2:ih*2:flags=lanczos" \
    -c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p -movflags +faststart \
    "$OUT/chaotianmen_rain.mp4" && echo "mp4 ok" || echo "mp4 failed"
  ffmpeg -y -hide_banner -loglevel error -framerate "$FR" -i "$SRC" \
    -vf "select='not(mod(n\,6))',scale=480:-1,tile=4x3" -frames:v 1 \
    "$OUT/contact_sheet.png" && echo "sheet ok" || echo "sheet failed"
else
  echo "no animation frames to encode"
fi

# 2x upscaled stills (easier to look at on a phone)
if compgen -G "$OUT/still_*.png" > /dev/null; then
  mkdir -p "$OUT/stills_2x"
  for f in "$OUT"/still_*.png; do
    ffmpeg -y -hide_banner -loglevel error -i "$f" \
      -vf "scale=iw*2:ih*2:flags=lanczos" "$OUT/stills_2x/$(basename "$f")" || true
  done
  ls -la "$OUT/stills_2x" || true
fi
