#!/bin/bash
set -e
cd "$(dirname "$(readlink -f "$0")")"
bring() {
  local sum name
  read -r sum name < <(grep " $1" packs.sha256)
  intact() { [ -f "packs/$name" ] && (cd packs && echo "$sum  $name" | sha256sum --status -c -); }
  intact || curl -fL --retry 3 --create-dirs "$2/$name" -o "packs/$name"
  intact || { echo "packs/$name does not match packs.sha256: update the repository and run again"; exit 1; }
  tar xzf "packs/$name" -C "$3" "${@:4}"
}
for pack in "${@:-model}"; do
  bring "sigrid-$pack" https://github.com/chelokot/sigrid/releases/download/assets-3 .
done
if [ ! -d ../node_modules/three ]; then
  mkdir -p ../node_modules/three
  bring three https://registry.npmjs.org/three/- ../node_modules/three --strip-components=1
fi
