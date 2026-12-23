#!/bin/bash
set -e
[ -e /run/.containerenv ] && exec flatpak-spawn --host "$(readlink -f "$0")" "$@"
HERE=$(dirname "$(readlink -f "$0")")
"$HERE/camera.sh"
LD_LIBRARY_PATH=$(printf '%s:' "$HOME"/.cache/sigrid-py/v/lib64/python3.12/site-packages/nvidia/*/lib) exec "$HOME/.cache/sigrid-native/run/sigrid" "$HERE" "$@"
