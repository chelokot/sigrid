#!/bin/bash
set -e
cd "$(dirname "$(readlink -f "$0")")"
RELEASE=https://github.com/chelokot/sigrid/releases/download/assets-1
grep -E " sigrid-(model|${1:-model})\.tar\.gz$" packs.sha256 | while read -r SUM NAME; do
  [ -f "packs/$NAME" ] || curl -fL --retry 3 --create-dirs "$RELEASE/$NAME" -o "packs/$NAME"
  (cd packs && echo "$SUM  $NAME" | sha256sum -c -) || { echo "packs/$NAME is damaged: delete it and run again"; exit 1; }
  tar xzf "packs/$NAME"
done
[ -d ../node_modules/three ] || npm --prefix .. ci --omit=dev
