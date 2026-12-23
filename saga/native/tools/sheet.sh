#!/bin/bash

mkdir -p work/looks
SEE="[0]scale=480:270,format=yuv444p[a];[1]vflip,scale=480:270,format=yuv444p[b];[a][b]vstack"; WIDTH_=4
[ "$1" = face ] && { shift; WIDTH_=8; SEE="[0]crop=340:340:460:290,scale=240:240,format=yuv444p[a];[1]vflip,crop=360:360:433:170,scale=240:240,format=yuv444p[b];[a][b]vstack"; }
one() {
  local name=$1 base=$2; shift 2
  local tmp=$(mktemp -d) n=0
  $CARGO_TARGET_DIR/lab/examples/act work/sights/$name.bin $tmp/out.raw $base "$@" || return
  for k in "$@"; do ln -s $PWD/work/me/frames/$(printf %05d $((base+k))).jpg $tmp/$(printf %03d $n).jpg; n=$((n+1)); done
  ffmpeg -v error -y -f image2 -i $tmp/%03d.jpg -f rawvideo -pix_fmt rgba -s 1280x720 -i $tmp/out.raw -filter_complex "$SEE,tile=${WIDTH_}x$(( (n+WIDTH_-1)/WIDTH_ ))" -frames:v 1 -q:v 3 work/looks/$name.jpg
  rm -r $tmp
}
for job in "$@"; do one $job & done; wait
