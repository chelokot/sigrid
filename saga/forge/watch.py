import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

WIDTH, HEIGHT, CELL = 640, 360, 8


def frames(path):
    pipe = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", str(path), "-vf", f"scale={WIDTH}:{HEIGHT}:flags=area", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE)
    while len(data := pipe.stdout.read(WIDTH * HEIGHT * 3)) == WIDTH * HEIGHT * 3:
        yield np.frombuffer(data, np.uint8).reshape(HEIGHT, WIDTH, 3)


def jerks(pictures):
    flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    grey = [cv2.cvtColor(picture, cv2.COLOR_BGR2GRAY) for picture in pictures]
    grid = np.stack(np.meshgrid(np.arange(WIDTH), np.arange(HEIGHT)), 2).astype(np.float32)
    blur = lambda field: cv2.GaussianBlur(field, (0, 0), CELL * 0.75)
    for before, now, after in zip(grey, grey[1:], grey[2:]):
        ways = [flow.calc(now, other, None) for other in (before, after)]
        lost = sum(np.abs(blur(cv2.remap(other, grid + way, None, cv2.INTER_LINEAR).astype(np.float32) - now)) for other, way in zip((before, after), ways))
        detail = blur(np.hypot(cv2.Sobel(now, cv2.CV_32F, 1, 0), cv2.Sobel(now, cv2.CV_32F, 0, 1)))
        trust = np.exp(-(lost / 4) ** 2) * np.clip((detail - 12) / 30, 0, 1)
        bend = sum(ways)
        bend -= np.median(bend[::4, ::4], axis=(0, 1))
        jerk = np.hypot(*(blur(bend[..., k]) for k in (0, 1))) * trust
        jerk[:4 * CELL] = jerk[-4 * CELL:] = jerk[:, :4 * CELL] = jerk[:, -4 * CELL:] = 0
        yield jerk[CELL // 2::CELL, CELL // 2::CELL]


def inspect(path):
    cv2.setNumThreads(1)
    pictures = list(frames(path))
    jerk = np.array(list(jerks(pictures)))
    restless, worst = np.sqrt((jerk ** 2).mean(0)), jerk.max((1, 2))
    spots = [np.unravel_index(jerk[f].argmax(), jerk[f].shape) for f in range(len(jerk))]
    peaks = sorted(np.argsort(-worst)[:6])
    home = tuple(int(k * CELL) for k in np.unravel_index(restless.argmax(), restless.shape)[::-1])
    report = f"{path.stem:12s} restless {restless.max():5.2f} px at {home}, peaks " + ", ".join(f"{f + 1}: {worst[f]:.1f} px at {spots[f][1] * CELL},{spots[f][0] * CELL}" for f in peaks)
    heat = cv2.resize(np.clip(restless / 3, 0, 1).astype(np.float32), (WIDTH, HEIGHT))[..., None]
    tile = (pictures[len(pictures) // 2] * 0.6 * (1 - heat) + heat * np.array([20, 40, 255])).astype(np.uint8)
    return report, cv2.putText(tile, f"{path.stem} {restless.max():.2f}", (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)


def main(target, paths):
    with ProcessPoolExecutor(4) as pool:
        tiles = []
        for report, tile in pool.map(inspect, map(Path, paths)):
            print(report, flush=True)
            tiles.append(tile)
    tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % 3)
    cv2.imwrite(target, np.vstack([np.hstack(tiles[k:k + 3]) for k in range(0, len(tiles), 3)]))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
