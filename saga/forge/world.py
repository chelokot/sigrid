import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOUGHS, HAVEN, OUT = os.path.join(HERE, "work/boughs"), os.path.join(HERE, "work/base/haven"), os.path.join(HERE, "assets/world")
os.makedirs(OUT, exist_ok=True)


def bough(number, side):
    image = np.asarray(Image.open(f"{BOUGHS}/fir_sapling_medium_c_{number}_{side}.png").convert("RGBA")).astype(float)
    if side == "low":
        image = image[:, ::-1]
    rows, columns = np.mgrid[:640, :512]
    x, y = columns - 256, 634 - rows
    spread = np.abs(x) - 0.92 * np.maximum(y, 0) - 26
    keep = np.clip(-spread / 12, 0, 1) * (y > 0)
    edge = np.clip(np.minimum.reduce([columns, 511 - columns, rows]) / 14, 0, 1)
    alpha = image[..., 3] / 255 * keep * edge
    solid = alpha > 0.5
    nearest = ndimage.distance_transform_edt(~solid, return_distances=False, return_indices=True)
    colour = image[..., :3][tuple(nearest)]
    if side == "top":
        colour = colour * 0.92 + 8
    else:
        colour = colour * [0.80, 0.95, 0.80]
    return np.dstack([np.where(solid[..., None], image[..., :3] if side == "low" else colour, colour), alpha * 255])


atlas = np.vstack([np.hstack([bough(n, side) for n in (0, 1, 2)]) for side in ("top", "low")])
atlas[:16, :16] = (52, 38, 28, 255)
Image.fromarray(atlas.clip(0, 255).astype(np.uint8)).save(f"{OUT}/boughs.webp", quality=88, method=6, exact=True)


def radiance(path):
    raw = open(path, "rb").read()
    at = raw.index(b"\n\n") + 2
    end = raw.index(b"\n", at)
    _, height, _, width = raw[at:end].split()
    height, width, at = int(height), int(width), end + 1
    out = np.empty((height, width, 4), np.uint8)
    data = np.frombuffer(raw, np.uint8)
    for row in range(height):
        at += 4
        for channel in range(4):
            column = 0
            while column < width:
                count = int(data[at])
                if count > 128:
                    out[row, column:column + count - 128, channel] = data[at + 1]
                    column += count - 128
                    at += 2
                else:
                    out[row, column:column + count, channel] = data[at + 1:at + 1 + count]
                    column += count
                    at += 1 + count
    return out[..., :3].astype(np.float32) * np.ldexp(1.0, out[..., 3].astype(int) - 136)[..., None]


for name, source in (("sky", "belfast_sunset_puresky"),):
    sky = radiance(f"{HAVEN}/sky/{source}.hdr")
    bright = sky.sum(2)
    peak = np.unravel_index(ndimage.uniform_filter(bright, 9).argmax(), bright.shape)
    print(source, sky.shape, "sun at azimuth", round(peak[1] / sky.shape[1], 4), "elevation", round(90 - 180 * peak[0] / sky.shape[0], 2), "median", np.median(sky[:1000], axis=(0, 1)).round(3))
    upper = sky[:1088]
    coded = (upper / (1 + upper)) ** (1 / 2.2)
    Image.fromarray((coded * 255 + 0.5).astype(np.uint8)).save(f"{OUT}/{name}.jpg", quality=92)

for name, source, size, maps in (("snow", "snow_02", 1024, ("nor_gl", "Displacement")), ("drift", "snow_field_aerial", 1024, ("nor_gl",)), ("rock", "rock_face_03", 1024, ("Diffuse", "nor_gl")), ("cliff", "cliff_side", 1024, ("Diffuse", "nor_gl")),
                                 ("planks", "weathered_planks", 1024, ("Diffuse", "nor_gl")), ("wall", "raw_plank_wall", 1024, ("Diffuse", "nor_gl")), ("bark", "pine_bark", 512, ("Diffuse", "nor_gl"))):
    for kind in maps:
        image = Image.open(f"{HAVEN}/{source}/{kind}.jpg").convert("L" if kind == "Displacement" else "RGB").resize((size, size), Image.LANCZOS)
        image.save(f"{OUT}/{name}_{kind.split('_')[0].lower()}.jpg", quality=86)
