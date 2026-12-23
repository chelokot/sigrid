from concurrent.futures import ThreadPoolExecutor

import numpy as np
from scipy import ndimage

from .tailor import smooth, unit


def resample(path, count):
    length = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    s = np.linspace(0, length[-1], count)
    return np.stack([np.interp(s, length, path[:, k]) for k in range(3)], -1)


def resample_all(paths, count):
    step = np.linalg.norm(np.diff(paths, axis=1), axis=2)
    length = np.concatenate([np.zeros((len(paths), 1)), np.cumsum(step, 1)], 1)
    out = np.empty((len(paths), count, 3), np.float32)
    for i in range(len(paths)):
        s = np.linspace(0, length[i, -1], count)
        for k in range(3):
            out[i, :, k] = np.interp(s, length[i], paths[i, :, k])
    return out


def spline(points, count):
    from scipy.interpolate import CubicSpline
    points = np.asarray(points, float)
    t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))])
    return resample(CubicSpline(t, points)(np.linspace(0, t[-1], count * 6)), count)


def frame_along(path, normal):
    tangent = unit(np.gradient(path, axis=0))
    side = unit(np.cross(tangent, normal))
    return tangent, side, np.cross(side, tangent)


def sample_surface(points, tris, mask, count, rng):
    a, b, c = points[tris[:, 0]], points[tris[:, 1]], points[tris[:, 2]]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1) * mask[tris].mean(1)
    pick = rng.choice(len(tris), count, p=area / area.sum())
    u, v = rng.random((2, count))
    flip = u + v > 1
    u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
    bary = np.stack([1 - u - v, u, v], 1)
    return (points[tris[pick]] * bary[..., None]).sum(1), tris[pick], bary


def braid(path, normal, radius, turns, per_lobe, points, rng, flat=0.62, loose=0.08):
    dense = len(path)
    _, side, top = frame_along(path, normal)
    s = np.linspace(0, 1, dense)
    out, owner = [], []
    for lobe in range(3):
        phase = 2 * np.pi * (turns * s + lobe / 3)
        centre = path + side * (radius * 0.60 * np.sin(phase))[:, None] + top * (radius * 0.40 * np.sin(2 * phase))[:, None]
        tangent = unit(np.gradient(centre, axis=0))
        a = unit(top - (top * tangent).sum(1, keepdims=True) * tangent)
        b = np.cross(tangent, a)
        r = np.sqrt(rng.random(per_lobe)) * (1 + loose * rng.standard_normal(per_lobe).clip(-1.5, 3))
        angle = rng.random(per_lobe) * 2 * np.pi
        spin = angle[:, None] + 1.6 * np.pi * s[None]
        size = radius * 0.56
        out.append(centre[None] + (r[:, None] * np.cos(spin) * size * flat * 1.15)[..., None] * a[None] + (r[:, None] * np.sin(spin) * size)[..., None] * b[None])
        owner.append(np.clip(1 - r, 0, 1))
    return np.concatenate(out), np.concatenate(owner)


def occlusion(groups, voxel=0.004, sigma=1.3, gain=0.75, core=None):
    everything = np.concatenate([g.reshape(-1, 3) for g in groups])
    origin = everything.min(0) - voxel * 6
    shape = np.ceil((everything.max(0) - origin) / voxel).astype(int) + 6
    density = np.zeros(shape, np.float32)
    index = ((everything - origin) / voxel).astype(int)
    np.add.at(density, tuple(index.T), 1)
    density = ndimage.gaussian_filter(density, sigma)
    scale = np.percentile(density[density > 0.05], 75)
    density = np.minimum(density / scale, 1.6)
    directions = unit(np.array([(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if (x, y, z) != (0, 0, 0)], float))
    result = []
    for g in groups:
        p = g.reshape(-1, 3)

        def seen(d):
            depth = np.zeros(len(p))
            for k in (1.5, 3, 5):
                depth += ndimage.map_coordinates(density, ((p + d * voxel * k - origin) / voxel).T, order=1, mode="constant")
                if core is not None:
                    depth += 2.5 * (core(p + d * voxel * k) < 0.0)
            return np.exp(-gain * depth) * (1.0 + 0.6 * d[2])
        with ThreadPoolExecutor(6) as pool:
            open_ = sum(pool.map(seen, directions))
        result.append((open_ / len(directions)).reshape(g.shape[:2]))
    return result
