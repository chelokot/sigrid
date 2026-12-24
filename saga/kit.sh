#!/bin/bash
# kit.sh PROGRAM : puts the mask and every file it reads into one set of its own, so that work in this folder never touches the installed mask
set -e
HERE=$(dirname "$(readlink -f "$0")")
HOME_OF_KITS="$HOME/.cache/sigrid-native"
KIT="$HOME_OF_KITS/kits/$(date +%Y%m%d-%H%M%S)"
mkdir -p "$KIT/work/models/weights"
cp --reflink=auto "$1" "$KIT/sigrid"
cp -r --reflink=auto "$HERE/assets" "$KIT/assets"
cp -L --reflink=auto "$HERE"/work/models/weights/*.onnx "$KIT/work/models/weights/"
cp --reflink=auto "$HOME_OF_KITS"/run/*.so "$KIT/" 2>/dev/null || true
ln -sfn "$KIT" "$HOME_OF_KITS/kit.new"
mv -T "$HOME_OF_KITS/kit.new" "$HOME_OF_KITS/kit"
echo "$KIT"
