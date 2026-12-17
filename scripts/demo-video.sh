#!/bin/sh
set -eu
output="${1:-demo.mp4}"
ffmpeg -hide_banner -loglevel error -y \
  -f lavfi -i 'color=c=0x172554:s=640x360:r=30:d=4' \
  -f lavfi -i 'color=c=0x0b3b35:s=640x360:r=30:d=4' \
  -f lavfi -i 'color=c=0xf4a261:s=110x110:r=30:d=4' \
  -f lavfi -i 'color=c=0xd9f99d:s=80x130:r=30:d=4' \
  -f lavfi -i 'anullsrc=r=48000:cl=stereo:d=8' \
  -filter_complex "[0:v][2:v]overlay=x='40+t*95':y=120[a];[1:v][3:v]overlay=x=280:y='200-t*38'[b];[a][b]concat=n=2:v=1:a=0[v]" \
  -map '[v]' -map 4:a -c:v libx264 -pix_fmt yuv420p -c:a aac -movflags +faststart "$output"
