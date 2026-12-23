import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.ndimage import maximum_filter1d

from clip import ROOT, Model

GRAVITY, FREE = 9.81, 0.6
DRIVERS = {"braid": ("head", "braid_0", "neck_01", "spine_03", "upperarm_l", "lowerarm_l", "hand_l"), "lock": ("head", "neck_01", "lockl_0", "lockr_0")}
LIMBS = ("pelvis", "spine_01", "spine_03", "neck_01", "head", "clavicle_l", "clavicle_r", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l", "hand_r", "index_02_l", "index_02_r", "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r", "ball_l", "ball_r")
LEVER, POP, SEEN, FLUTTER = 0.18, 0.004, 0.003, 0.010


def bend(path, time):
    near, far = np.diff(time)[:-1], np.diff(time)[1:]
    shape = (-1,) + (1,) * (path.ndim - 1)
    return 2 * ((path[2:] - path[1:-1]) / far.reshape(shape) - (path[1:-1] - path[:-2]) / near.reshape(shape)) / (near + far).reshape(shape)


def runs(frames):
    frames = np.asarray(frames)
    parts = np.split(frames, np.flatnonzero(np.diff(frames) > 1) + 1) if len(frames) else []
    return " ".join(f"{p[0]}-{p[-1]}" if len(p) > 1 else str(p[0]) for p in parts[:8]) + (f" and {len(parts) - 8} more" if len(parts) > 8 else "")


def inspect(name):
    model = Model()
    raw = np.memmap(ROOT / f"work/clip/{name}.f32", np.float32, "r").reshape(-1, model.size)
    count, found = len(model.names), []
    bones = np.array(raw[:, :count * 16], float).reshape(-1, count, 4, 4).transpose(0, 1, 3, 2)
    place = lambda names: bones[:, [model.names.index(n) for n in names]][..., :3, 3]
    tail = np.array(raw[:, -(10 + len(model.morphs)):], float)
    time = tail[:, 5]
    parts = {kind: place([n for n in model.names if n.startswith(kind)]) for kind in ("braid", "lock")}
    at = count * 16
    for cloth, size, _, _ in model.info:
        parts[cloth] = np.array(raw[:, at:at + size * 3], float).reshape(len(raw), size, 3)[:, ::5]
        at += size * 3
    for kind, path in parts.items():
        if np.isnan(path[0, 0, 0]):
            continue
        if kind not in ("braid", "lock"):
            hips = np.linalg.inv(bones[:, model.names.index("pelvis")])
            turn = np.diff(np.einsum("fij,fvj->fvi", hips[:, :3, :3], path) + hips[:, None, :3, 3], 2, axis=0)
            size = np.linalg.norm(turn, axis=2)
            shiver = np.percentile(np.where((turn[1:] * turn[:-1]).sum(2) < 0, np.minimum(size[1:], size[:-1]), 0), 97, axis=1)
            bad = np.flatnonzero(shiver > FLUTTER) + 1
            found.append((len(bad) / len(raw), f"{name:7s}{kind:8s} shivers in {len(bad):3d} of {len(raw)} frames, median {1000 * np.median(shiver):4.1f} mm, worst {1000 * shiver.max():5.1f} mm; frames {runs(bad)}"))
            continue
        force = np.linalg.norm(bend(path, time), axis=2)
        driver = maximum_filter1d(np.linalg.norm(bend(place(DRIVERS[kind]), time), axis=2).max(1), 9)
        shift = np.percentile(np.linalg.norm(np.diff(path, 2, axis=0), axis=2), 97, axis=1)
        excess = np.where(shift > SEEN, np.percentile(force, 97, axis=1) / GRAVITY - FREE - 1.5 * driver / GRAVITY, 0)
        bad = np.flatnonzero(excess > 0) + 1
        if not len(bad):
            continue
        found.append((len(bad) / len(raw), f"{name:7s}{kind:8s} moves without a cause in {len(bad):3d} of {len(raw)} frames, up to {excess.max():5.1f} g and {1000 * shift[bad - 1].max():5.1f} mm per frame; frames {runs(bad)}"))
    parent = [model.parent[model.names.index(n)] for n in LIMBS]
    for limb, up in zip(LIMBS, parent):
        k = model.names.index(limb)
        turn = np.linalg.inv(bones[:, up])[:, :3, :3] @ bones[:, k, :3, :3] if limb != "pelvis" else bones[:, k, :3, :3]
        tip = np.concatenate([turn[..., 0], turn[..., 1]], 1) * LEVER
        jolt = np.linalg.norm(np.diff(tip, 2, axis=0), axis=1)
        around = np.pad(jolt, 2, mode="edge")
        bad = np.flatnonzero((jolt > POP) & (jolt > 2.5 * np.maximum(around[:-4], around[4:]))) + 1
        if len(bad):
            found.append((len(bad) / len(raw), f"{name:7s}{limb:11s} pops in {len(bad):2d} frames, {1000 * jolt[bad - 1].max():5.1f} mm against the usual {1000 * np.median(jolt):4.1f}; frames {runs(bad)}"))
    face = tail[:, 6:]
    for k, label in enumerate(["eye_l x", "eye_l y", "eye_r x", "eye_r y", *model.morphs]):
        if label.startswith("eye") or label in ("blink", "squint"):
            continue
        jolt = np.abs(np.diff(face[:, k], 2))
        bad = np.flatnonzero(jolt > 0.05) + 1
        if len(bad):
            found.append((len(bad) / len(raw), f"{name:7s}{label:11s} face shape snaps by {jolt.max():.2f}; frames {runs(bad)}"))
    return found


if __name__ == "__main__":
    with ProcessPoolExecutor(int(sys.argv[2])) as pool:
        rows = [row for found in pool.map(inspect, sys.argv[1].split(",")) for row in found]
    for _, text in sorted(rows, reverse=True):
        print(text)
