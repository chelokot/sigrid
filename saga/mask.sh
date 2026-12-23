#!/bin/bash
set -e
[ -e /run/.containerenv ] && exec flatpak-spawn --host "$(readlink -f "$0")" "$@"
HERE=$(dirname "$(readlink -f "$0")")
DEVICE=/dev/video9
"$HERE/camera.sh"
python3 "$HERE/mask.py" $DEVICE &
SERVER=$!
trap 'kill $SERVER' EXIT
sleep 0.5
flatpak run com.google.Chrome --user-data-dir="$HOME/.cache/sigrid-mask" --no-first-run --no-default-browser-check --ozone-platform=x11 --use-angle=vulkan --ignore-gpu-blocklist --disable-renderer-backgrounding --disable-backgrounding-occluded-windows --disable-background-timer-throttling --window-size=1280,760 "$@" --app="http://127.0.0.1:8472/saga/web/index.html?mask"
