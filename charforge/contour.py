import numpy as np

from . import human, rig
from .mesher import _set_vertices, _vertices


def _ease(value):
    t = np.clip(value, 0, 1)
    return t * t * (3 - 2 * t)


def _bell(v, centre, span):
    return np.exp(-((v - centre) / span) ** 2)


def round_seat(body):
    co = _vertices(body)
    x, y, z = co.T
    posterior = _ease((y + 0.015) / 0.04) * _ease((np.abs(x) - 0.02) / 0.05)
    seat = posterior * _ease((z - 0.80) / 0.08) * _ease((1.15 - z) / 0.08)
    _set_vertices(body, co - 0.89 * seat[:, None] * human._relief(body, co, 2))


def sculpt(body, frames):
    co = _vertices(body)
    hip, knee = frames.bones["thigh_l"]
    length = hip[2] - knee[2]
    x = np.abs(co[:, 0]) / length
    y = (co[:, 1] - hip[1]) / length
    t = (hip[2] - co[:, 2]) / length
    span = length * _ease((t + 0.43) / 0.34) * _ease((1.1 - t) / 0.2) * _ease((0.72 - x) / 0.13)

    sweep = 0.021 * _bell(t, 0.415, 0.32) - 0.022 * _bell(t, -0.14, 0.135) + 0.011 * _bell(t, 0.93, 0.10)
    adductor = 0.035 * _bell(t, 0.235, 0.135) * _bell(x, 0, 0.23) * np.tanh(x / 0.056)
    adductor *= 1 - 0.65 * _ease(-y / 0.075)
    outside = _ease((x - 0.25) / 0.26)
    lateral = 0.017 * _bell(x, 0.45, 0.115) * _bell(t, 0.365, 0.36) * _ease(-y / 0.17)
    co[:, 0] += np.sign(co[:, 0]) * span * (sweep * outside - adductor - lateral)

    names, weights = rig.read_weights(body)
    side = np.sign(weights[:, names.index("thigh_l")]) - np.sign(weights[:, names.index("thigh_r")])
    clearance = 0.006 * span * _ease((y - 0.085) / 0.07)
    co[:, 0] += side * np.maximum(0, clearance - side * co[:, 0])

    quad = 0.027 * _bell(t, 0.30, 0.39) * _ease(-y / 0.24)
    medial = 0.013 * _bell(x, 0.25, 0.079) * _bell(t, 0.77, 0.11)
    rectus = 0.008 * _bell(x, 0.35, 0.08) * _bell(t, 0.60, 0.25)
    patella = 0.012 * _bell(x, 0.36, 0.065) * _bell(t, 1, 0.046)
    hamstring = 0.021 * _bell(t, 0.66, 0.35) * _ease(y / 0.22)
    co[:, 1] += span * (quad + lateral - hamstring - (medial + rectus + patella) * _ease(-y / 0.11))

    dome = 0.065 * _ease((0.44 - t) / 0.32) + 0.014 * _bell(t, 0.22, 0.087)
    seam = 0.016 * _bell(t, 0.055, 0.20) * _bell(x, 0, 0.091)
    roll = 0.016 * _bell(t, 0.135, 0.18) * _bell(x, 0.38, 0.115)
    co[:, 1] += span * (roll - dome - seam) * _ease((y - 0.105) / 0.20)
    fold = _bell(t, 0.227, 0.14) * _bell(x, 0.19, 0.24) * _ease((y - 0.09) / 0.15)
    co[:, 2] -= span * 0.037 * fold
    _set_vertices(body, co)
