import sys
from pathlib import Path

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[1]
VIEWS = {"q": "gen/three_quarter_front_v2.png", "side": "gen/side_left_v2.png",
         "bq": "gen/three_quarter_back.png", "back": "ref_9.png"}


def read(path):
    image = cv2.imread(str(path))
    lab = cv2.cvtColor(cv2.GaussianBlur(image, (0, 0), 1.5), cv2.COLOR_BGR2LAB).astype(np.float32)
    lab *= [100 / 255, 1, 1]
    lab -= [0, 128, 128]
    foreground = cv2.morphologyEx((lab[:, :, 2] > 4).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    flood = np.pad(foreground, 1)
    cv2.floodFill(flood, None, (0, 0), 2)
    return image, lab, flood[1:-1, 1:-1] != 2


def compare(source, result):
    _, a, art = source
    _, b, render = result
    union = np.count_nonzero(art | render)
    both = art & render
    delta = np.linalg.norm(a[both] - b[both], axis=1)
    return np.array([100 * both.sum() / union, 100 * (delta < 10).sum() / union, delta.mean()])


if __name__ == "__main__":
    print("directory view silhouette-IoU% within-dE10% mean-dE")
    for folder in map(Path, sys.argv[1:]):
        scores = []
        for key, name in VIEWS.items():
            score = compare(read(ROOT / "references" / name), read(folder / (key + ".png")))
            scores.append(score)
            print(folder, key, *score.round(2))
        print(folder, "mean", *np.mean(scores, axis=0).round(2))
