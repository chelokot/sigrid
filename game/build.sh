#!/bin/sh
set -e
cd "$(dirname "$0")"
godot --headless --path . --import
godot --headless --path . --script res://tools/bake.gd
for target in web:Web:index.html linux:Linux:sigrid.x86_64 windows:Windows:sigrid.exe; do
	folder=${target%%:*}; rest=${target#*:}; preset=${rest%%:*}; file=${rest#*:}
	mkdir -p "build/$folder"
	touch build/.gdignore
	godot --headless --path . --export-release "$preset" "build/$folder/$file"
done
