#!/bin/bash
set -e
HERE="$(dirname "$(readlink -f "$0")")"
[ -f "$HERE/assets/sigrid.bin" ] || "$HERE/fetch.sh"
cd "$HERE/.."
PORT=8471
PAGE="http://127.0.0.1:$PORT/saga/web/index.html"
python3 -m http.server $PORT --bind 127.0.0.1 >/dev/null 2>&1 &
SERVER=$!
trap 'kill $SERVER' EXIT
sleep 0.5
if flatpak info com.google.Chrome >/dev/null 2>&1; then
  flatpak run com.google.Chrome --user-data-dir="$HOME/.cache/sigrid-chrome" --no-first-run --no-default-browser-check --ozone-platform=x11 --use-angle=vulkan --ignore-gpu-blocklist --start-fullscreen "$@" --app="$PAGE"
else
  echo "Open $PAGE in Chrome, Edge or Firefox. Ctrl+C stops the server."
  wait $SERVER
fi
