#!/bin/bash
set -e
cd "$(dirname "$0")/work"
TITLE=$1; OUT=$2; shift 2
for name in eyes craft boots walk run leap axe orbit play fire aurora; do
  for take in "$@"; do [ -f "${take}_$name.mkv" ] && echo "file '$PWD/${take}_$name.mkv'" && break; done
done > film.txt
cat film.txt
ffmpeg -v error -y -f concat -safe 0 -i film.txt -loop 1 -framerate 30 -i "$TITLE" -i score.wav \
  -filter_complex "[1:v]fade=in:st=50.3:d=0.9:alpha=1,fade=out:st=53.1:d=1.0:alpha=1[t];[0:v]scale=in_range=pc:out_range=tv:in_color_matrix=bt601:out_color_matrix=bt709,format=yuv420p[p];[p][t]overlay=enable='gte(t,50.2)':shortest=1,format=yuv420p[v]" \
  -map "[v]" -map 2:a -t 54.2 -r 30 -c:v libx264 -preset medium -crf 20 -profile:v high -threads 8 -color_range tv -colorspace bt709 -color_primaries bt709 -color_trc bt709 -af volume=-2dB -c:a aac -b:a 256k -bsf:v h264_metadata=video_full_range_flag=0:colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1 -movflags +faststart "$OUT"
