#!/bin/bash
set -e
[ -e /run/.containerenv ] && exec flatpak-spawn --host "$(readlink -f "$0")" "$@"
HERE=$(dirname "$(readlink -f "$0")")
MASK="$HOME/.cache/sigrid-native/run/sigrid"
[ -x "$MASK" ] || MASK="$HERE/native/target/release/sigrid"
[ -x "$MASK" ] || { echo "Build the mask first: see \"Setting it up\" in README.md"; exit 1; }
[ -f "$HERE/assets/mask/scene.bin" ] || "$HERE/fetch.sh" model mask
"$HERE/camera.sh"
LD_LIBRARY_PATH=$(dirname "$MASK"):$(printf '%s:' "$HOME"/.cache/sigrid-py/v/lib64/python3.*/site-packages/nvidia/*/lib) exec "$MASK" "$HERE" "$@"
