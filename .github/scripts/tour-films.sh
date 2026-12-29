#!/usr/bin/env bash
# The films of app-tour.py, made from the app's self-test clip: a long one (over 10 minutes, so it opens the native player by itself and
# is kept in «أكمل المشاهدة») as a file, as HLS and as DASH; the short clip; Arabic subtitles. All files in one flat folder: the page
# server serves by file name only.
# Usage: tour-films.sh <output dir>
set -euo pipefail
command -v ffmpeg > /dev/null || { sudo apt-get update -q && sudo apt-get install -y -q --no-install-recommends ffmpeg; }
CLIP="$(cd "$(dirname "$0")/../.." && pwd)/android/app/src/main/assets/selftest/clip360.mp4"
mkdir -p "$1"; cd "$1"
cp "$CLIP" clip360.mp4
ffmpeg -y -v error -stream_loop 79 -i clip360.mp4 -f lavfi -i "sine=frequency=440:duration=640" -map 0:v -map 1:a \
  -c:v copy -c:a aac -b:a 32k -shortest -movflags +faststart long.mp4
ffmpeg -y -v error -i long.mp4 -c copy -f hls -hls_time 8 -hls_playlist_type vod -hls_segment_filename 'hls-%03d.ts' -master_pl_name film.m3u8 hls-video.m3u8
ffmpeg -y -v error -i long.mp4 -c copy -f dash -seg_duration 8 -use_template 1 -use_timeline 0 -adaptation_sets "id=0,streams=v id=1,streams=a" film.mpd
{ echo WEBVTT; echo; for i in $(seq 0 5 595); do
    printf '%02d:%02d.500 --> %02d:%02d.000\nترجمة الجولة %d\n\n' $((i / 60)) $((i % 60)) $(((i + 4) / 60)) $(((i + 4) % 60)) "$i"
  done; } > tour.vtt
ls -la ./*.mp4 ./*.vtt ./*.m3u8 ./*.mpd; echo "$(ls | wc -l) files"; head -n 8 tour.vtt
