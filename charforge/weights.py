import numpy as np


def chain(verts, path, bones, parent):
    path = np.asarray(path, float)
    cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    nearest = np.linalg.norm(verts[:, None] - path[None], axis=2).argmin(1)
    t = np.clip(cum[nearest] / (cum[-1] / len(bones)) - 0.5, -1.0, len(bones) - 1.0)
    lower = np.floor(t).astype(int)
    frac = t - lower
    names = [parent] + list(bones)
    w = np.zeros((len(verts), len(names)))
    w[np.arange(len(verts)), lower + 1] = 1 - frac
    w[np.arange(len(verts)), np.minimum(lower + 2, len(bones))] += frac
    return names, w
