#!/bin/bash
set -e
cd "$(dirname "$0")/.."
FILM=/var/mnt/second/sigrid-film
OUT=$1; SIZE=$2; SAMPLES=$3; shift 3
rsync -az --delete --exclude work saga package.json server:$FILM/
for group in "$@"; do ssh server "podman exec --user chelokot -w $FILM dev nice node saga/render.mjs out/$OUT $SIZE $SAMPLES $group" & done
wait
rsync -az "server:$FILM/out/${OUT}_*.*" saga/work/
