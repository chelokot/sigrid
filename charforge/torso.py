import numpy as np

from . import human, rig
from .mesher import _set_vertices, _vertices, vertex_normals


def _bell(offset, span):
    return np.exp(-np.square(offset / span))


def soften_arms(body, names, weights):
    co = _vertices(body)
    upper = weights[:, [i for i, name in enumerate(names) if name.startswith(("upperarm", "arm_jiggle"))]].sum(1)
    lower = weights[:, [i for i, name in enumerate(names) if name.startswith("lowerarm")]].sum(1)
    amount = np.clip((upper + 0.48 * lower) * (np.abs(co[:, 0]) - 0.155) / 0.072, 0, 1)
    relief = human._relief(body, co, 2)
    normals = vertex_normals(body)
    projection = np.sum(relief * normals, axis=1)
    gain = 0.0042 * upper + 0.0016 * lower - np.clip(0.52 * projection, -0.002, 0.002)
    _set_vertices(body, co + normals * (gain * amount)[:, None])


def sculpt(body, frames):
    co = _vertices(body)
    names, weights = rig.read_weights(body)
    x, y, z = co.T
    lateral = np.abs(x)
    waist = z - frames.frame("torso").head[2] - 0.195
    chest = z - frames.frame("breast_l").tail[2]
    delta = np.zeros_like(co)

    trunk = weights[:, [i for i, name in enumerate(names) if name.startswith(("spine", "pelvis"))]].sum(1)
    delta[:, 0] += 0.062 * x * _bell(waist, 0.093) * trunk

    front = trunk * np.clip((-y - 0.11) / 0.055, 0, 1)
    rectus = _bell(lateral - 0.033, 0.029)
    arch = waist - 0.24 * lateral
    rows = _bell(arch, 0.023) + _bell(arch - 0.059, 0.023) - 0.39 * _bell(arch - 0.029, 0.014)
    alba = _bell(x, 0.012) * _bell(waist - 0.012, 0.091)
    oblique = _bell(lateral - 0.084 - 0.19 * waist, 0.027) * _bell(waist - 0.04, 0.067)
    rib = _bell(waist - 0.096 + 0.75 * lateral, 0.019) * _bell(lateral - 0.067, 0.033)
    navel = _bell(x, 0.009) * _bell(waist + 0.047, 0.012)
    delta[:, 1] -= front * (0.009 * rectus * rows + 0.01 * oblique - 0.009 * rib - 0.004 * alba - 0.008 * navel)

    back = trunk * np.clip((y + 0.055) / 0.04, 0, 1)
    spine = _bell(x, 0.015) * _bell(chest - 0.023, 0.214)
    erectors = _bell(lateral - 0.026, 0.021) * _bell(waist - 0.086, 0.156)
    scapula = _bell(lateral - 0.087, 0.05) * _bell(chest - 0.037 - 0.32 * lateral, 0.057)
    ridge = _bell(chest - 0.102 + 0.36 * (lateral - 0.075), 0.019) * _bell(lateral - 0.075, 0.053)
    delta[:, 1] += back * (0.014 * scapula - 0.006 * ridge + 0.006 * erectors - 0.014 * spine)

    left = weights[:, names.index("breast_l")]
    right = weights[:, names.index("breast_r")]
    centre = _bell(chest, 0.056) * _bell(x, 0.053) * _bell(y + 0.205, 0.06)
    delta[:, 0] += 0.009 * centre * np.tanh(x / 0.011 + 12 * (left - right))
    delta[:, 1] += 0.006 * (left + right) + 0.004 * centre + 0.0015 * weights[:, names.index("nippleTip")]
    delta[:, 2] += 0.004 * (left + right)

    fold = _bell(chest + 0.068, 0.018) * _bell(lateral - 0.083, 0.06) * _bell(y + 0.175, 0.06)
    for _ in range(2):
        delta -= human._relief(body, co + delta, 1) * (0.61 * fold + 0.18 * centre)[:, None]

    for side in ("l", "r"):
        for segment in ("upperarm", "lowerarm"):
            bone = f"{segment}_{side}"
            weight = weights[:, names.index(bone)]
            frame = frames.frame(bone)
            along = (co - frame.head) @ frame.along
            t = along / np.linalg.norm(frame.tail - frame.head)
            radial = co - frame.head - along[:, None] * frame.along
            depth = radial @ frame.front
            if segment == "upperarm":
                deltoid = _bell(t - 0.13 + 1.4 * np.abs(depth), 0.12)
                biceps = _bell(t - 0.53, 0.19) * _bell(depth - 0.054, 0.034)
                groove = _bell(t - 0.5, 0.22) * _bell(depth + 0.014 - 0.07 * (t - 0.5), 0.02)
                taper = 0.123 * _bell(t - 0.45, 0.25) + 0.058 * _bell(t - 0.73, 0.13)
                taper += 0.068 * groove - 0.046 * deltoid - 0.053 * biceps
                delta -= (0.116 * weight * depth * _bell(t - 0.5, 0.29))[:, None] * frame.front
            else:
                taper = 0.108 * _bell(t - 0.68, 0.26) + 0.044 * _bell(t - 0.34, 0.13)
            delta -= radial * (weight * taper)[:, None]

    arm = weights[:, names.index("upperarm_l")] + weights[:, names.index("upperarm_r")]
    underarm = _bell(lateral - 0.164, 0.044) * _bell(y + 0.039, 0.082) * _bell(z - 1.4, 0.049)
    delta[:, 0] += 0.008 * np.sign(x) * underarm * np.tanh((arm - 0.52) / 0.26)
    _set_vertices(body, co + delta)
