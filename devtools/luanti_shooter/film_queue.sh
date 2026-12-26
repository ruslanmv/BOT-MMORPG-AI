#!/usr/bin/env bash
# Film a list of games one after the other and make each file small at once (raw films fill the disk).
#   film_queue.sh OUT_DIR < list      list: one game per line: MAP SEED SECONDS ai|colour-blind|random
# About 6 minutes per 80 seconds of film on 4 CPU cores without a graphics card.
HERE="$(cd "$(dirname "$0")" && pwd)"
O="$(realpath -m "$1")"
small() {
  for f in "$O"/*.mp4; do
    b="${f%.mp4}"
    [ -e "$f" ] && [ ! -e "$b.small" ] || continue
    ffmpeg -v error -y -i "$f" -c:v libx264 -preset veryfast -crf 19 -pix_fmt yuv420p "$b.tmp.mkv" </dev/null &&
      ffmpeg -v error -y -i "$b.tmp.mkv" -c copy "$f" </dev/null && rm -- "$b.tmp.mkv" && : >"$b.small"
  done
}
while read -r map seed seconds player; do
  "$HERE/film_hd.sh" "$O" "$map" "$seed" "$seconds" 1920x1080 0.25 "$player" 161 </dev/null
  small
done
echo ALLDONE
