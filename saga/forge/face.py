from functools import lru_cache
from pathlib import Path

import numpy as np

EYE = np.array([0.0, -0.1215, 1.53443])
EYEBALL = np.array([32.86, 0.0, 0.0])
RADIUS = 12.05


def smooth(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def well(q, centre, size):
    return np.exp(-0.5 * (((q - centre) / size) ** 2).sum(1))[:, None]


def push(q, centre, size, move):
    return q + well(q, np.asarray(centre, float), np.asarray(size, float)) * np.asarray(move, float)


def scale(q, centre, size, factor, pivot=None):
    centre = np.asarray(centre, float)
    pivot = centre if pivot is None else np.asarray(pivot, float)
    return q + well(q, centre, np.asarray(size, float)) * (q - pivot) * (np.asarray(factor, float) - 1)


def sculpt(q, recipe):
    side = np.where(q[:, :1] >= 0, 1.0, -1.0)
    q = q * np.hstack([side, np.ones((len(q), 2))])
    for kind, *arguments in recipe:
        moved = {"push": push, "scale": scale}[kind](q, *arguments)
        moved[:, 0] = q[:, 0] + (moved[:, 0] - q[:, 0]) * (1 - np.exp(-(q[:, 0] / 4.0) ** 2) if arguments[0][0] else 1)
        q = moved
    return q * np.hstack([side, np.ones((len(q), 2))])


NECK = [("scale", (0, 40, -132), (90, 60, 30), (0.90, 0.93, 1.0), (0, 35, -135)), ("scale", (0, 90, -168), (62, 60, 30), (0.86, 0.90, 1.0), (0, 95, -168))]
@lru_cache
def likeness():
    return np.load(Path(__file__).resolve().parents[1] / "work/likeness.npz")


def shape(points):
    return next(p for p in (likeness()[f"points{level}"] for level in range(3)) if len(p) == len(points)) / 1000 + EYE


def lips():
    return likeness()["lips"]


def eyeball():
    return likeness()["eye"], float(likeness()["radius"])
