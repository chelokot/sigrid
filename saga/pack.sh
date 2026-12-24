#!/bin/bash
set -e
cd "$(dirname "$(readlink -f "$0")")"
MODELS=work/models
LICENCES=$MODELS/weights/licences
mkdir -p packs "$LICENCES"
cp "$MODELS/FAH/WEIGHTS_LICENSE" "$LICENCES/FAH-weights.txt"
cp "$MODELS/FAH/NOTICE" "$LICENCES/FAH-notice.txt"
cp "$MODELS/FAH/third_party_licenses/DINOv3-License.md" "$LICENCES/DINOv3.md"
cp "$MODELS/InstantHMR/LICENSE-SAM" "$LICENCES/InstantHMR-SAM.txt"
cp "$MODELS/InstantHMR/LICENSE" "$LICENCES/InstantHMR-Apache-2.0.txt"
cp "$MODELS/google-gnm/LICENSE" "$LICENCES/GNM-Apache-2.0.txt"
{ echo "things.onnx: D-FINE-S trained on Objects365, https://github.com/Peterande/D-FINE, Apache License 2.0, converted to ONNX in half precision"; cat "$MODELS/google-gnm/LICENSE"; } > "$LICENCES/D-FINE-Apache-2.0.txt"
pack() { tar c --owner=0 --group=0 --numeric-owner --sort=name "${@:2}" | gzip -6 > "packs/$1"; }
pack sigrid-model.tar.gz --exclude=assets/mask assets &
pack sigrid-mask.tar.gz assets/mask "$MODELS"/weights/{glr16,hands16,palms16,instanthmr-medium-fit1,mhr-body,tongue,things}.onnx "$LICENCES" &
wait
three=$(grep three- packs.sha256)
{ (cd packs && sha256sum sigrid-model.tar.gz sigrid-mask.tar.gz); echo "$three"; } | tee packs.sha256
