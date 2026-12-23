#!/bin/bash
set -e
cd "$(dirname "$0")/.."
LAB=/var/mnt/second/sigrid-saga
OUT=$1; SHOTS=$2; SIZE=${3:-1280x720}
ID=$(basename "$SHOTS")
ssh server "mkdir -p $LAB/saga/work $LAB/node_modules $LAB/out"
rsync -az --delete --exclude work saga/ server:$LAB/saga/
rsync -az "$SHOTS" server:$LAB/saga/work/
rsync -az package.json server:$LAB/
[ -n "$FULL" ] && rsync -az node_modules/three node_modules/playwright node_modules/playwright-core server:$LAB/node_modules/
NAME=$(basename "$OUT")
ssh server "podman exec --user chelokot -w $LAB dev timeout ${LIMIT:-100} node saga/shot.mjs out/$NAME saga/work/$ID $SIZE"
rsync -az "server:$LAB/out/${NAME}_*" "$(dirname "$OUT")/"
