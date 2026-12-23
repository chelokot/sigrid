#!/bin/bash
HERE=$(dirname "$(readlink -f "$0")")
[ -e /run/.containerenv ] && exec flatpak-spawn --host "$HERE/record.sh" "$@"
exec python3 "$HERE/record.py" "$HERE/work/me/$(date +%Y%m%d-%H%M%S)"
