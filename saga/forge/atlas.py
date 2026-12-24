"""Second UV layout for the export: gear and mouth share procedural or folded coordinates in the game."""
import json
import sys

import numpy as np
import xatlas

TYPES = {"float32": np.float32, "uint8": np.uint8, "uint16": np.uint16, "uint32": np.uint32}
MOUTH = -0.5


def reader(assets):
    manifest = json.load(open(f"{assets}/sigrid.json"))
    data = np.memmap(f"{assets}/sigrid.bin", np.uint8)

    def array(name):
        entry = manifest["arrays"][name]
        count = int(np.prod(entry["shape"]))
        return np.frombuffer(data, TYPES[entry["type"]], count, entry["offset"]).reshape(entry["shape"])

    return manifest, array


def unfold(position, normal, index, size):
    atlas = xatlas.Atlas()
    atlas.add_mesh(position, index.astype(np.uint32), normal)
    charts, packing = xatlas.ChartOptions(), xatlas.PackOptions()
    charts.max_iterations = 2
    packing.resolution, packing.padding, packing.bilinear, packing.create_image = size, 4, True, False
    atlas.generate(charts, packing)
    source, faces, uv = atlas[0]
    return {"source": source.astype(np.uint32), "index": faces.astype(np.uint32), "uv": uv.astype(np.float32)}


def main(assets, out):
    _, array = reader(assets)
    parts = {"gear": unfold(array("gear.position"), array("gear.normal"), array("gear.index"), 4096)}
    index, inside = array("skin.index"), array("skin.scalp")[:, 0] < MOUTH
    parts["mouth"] = unfold(array("skin.position"), array("skin.normal"), index[inside[index].any(1)], 1024)
    table, blob = {}, b""
    for part, arrays in parts.items():
        for name, value in arrays.items():
            table[f"{part}.{name}"] = {"offset": len(blob), "type": value.dtype.name, "shape": value.shape}
            blob += value.tobytes()
        print(part, len(arrays["source"]), "vertices", len(arrays["index"]), "faces", arrays["uv"].min(0), arrays["uv"].max(0))
    json.dump(table, open(f"{out}/atlas.json", "w"))
    open(f"{out}/atlas.bin", "wb").write(blob)


if __name__ == "__main__":
    main(*sys.argv[1:])
