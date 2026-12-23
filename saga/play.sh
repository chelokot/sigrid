#!/bin/bash
cd "$(dirname "$(readlink -f "$0")")/.."
PORT=8471
python3 -m http.server $PORT --bind 127.0.0.1 >/dev/null 2>&1 &
SERVER=$!
trap 'kill $SERVER' EXIT
sleep 0.5
flatpak run com.google.Chrome --user-data-dir="$HOME/.cache/sigrid-chrome" --no-first-run --no-default-browser-check --ozone-platform=x11 --use-angle=vulkan --ignore-gpu-blocklist --start-fullscreen "$@" --app="http://127.0.0.1:$PORT/saga/web/index.html"
