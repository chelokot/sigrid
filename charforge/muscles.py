import numpy as np

from . import sdf
from .mesher import _vertices, _set_vertices, vertex_normals
from .skeleton import MIRROR


def _rotation(axis, degrees):
    a = np.radians(degrees)
    c, s = np.cos(a), np.sin(a)
    x, y, z = np.asarray(axis, float) / np.linalg.norm(axis)
    return np.array([[c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
                     [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
                     [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)]])


def _surface(field, origin, direction, max_distance=0.3):
    steps = np.linspace(0.0, max_distance, 600)
    samples = origin[None] + direction[None] * steps[:, None]
    d = sdf.evaluate(field, samples)
    outside = np.nonzero(d > 0)[0]
    if len(outside) == 0 or outside[0] == 0:
        raise ValueError(f"muscle anchor ray from {origin} along {direction} does not cross the skin")
    point = samples[outside[0]]
    normal = sdf.gradient(field, point[None])[0]
    return point, normal / np.linalg.norm(normal)


def _anchor(frames, spec):
    bone, t, angle = spec["anchor"]
    frame = frames.frame(bone)
    a = np.radians(angle)
    return frame.point(t), frame.front * np.cos(a) + frame.lateral * np.sin(a), frame.along


def muscle(field, frames, spec, mirror):
    origin, direction, axis = _anchor(frames, spec)
    if mirror:
        origin, direction, axis = MIRROR @ origin, MIRROR @ direction, MIRROR @ axis
    point, normal = _surface(field, origin, direction)
    along = axis - (axis @ normal) * normal
    along /= np.linalg.norm(along)
    tilt = spec.get("tilt", 0.0) * (-1 if mirror else 1)
    along = _rotation(normal, tilt) @ along
    across = np.cross(normal, along)
    width, length, depth = spec["size"]
    centre = point + normal * (depth - spec["carve"] if "carve" in spec else spec["protrude"] - depth)
    return sdf.Ellipsoid(centre, (width / 2, length / 2, depth), np.stack([across, along, normal], 1))


def muscle_field(field, frames, specs, blend):
    return sdf.Union([muscle(field, frames, spec, mirror) for spec in specs for mirror in (False, True)], blend)


def sculpt(body_obj, field, frames, specs, mask, muscle_blend=0.006, skin_blend=0.01):
    muscles = muscle_field(field, frames, [s for s in specs if "protrude" in s], muscle_blend)
    skin = sdf.Carve(sdf.Union([field, muscles], skin_blend), muscle_field(field, frames, [s for s in specs if "carve" in s], muscle_blend), skin_blend)
    co = _vertices(body_obj)
    push = sdf.evaluate(field, co) - sdf.evaluate(skin, co)
    _set_vertices(body_obj, co + vertex_normals(body_obj) * (push * mask)[:, None])
    return muscles


def inflate(body_obj, frames, names, w, specs):
    co = _vertices(body_obj)
    push = np.zeros(len(co))
    for bone, centre, width, amount in specs:
        for side in (bone, bone[:-2] + "_r"):
            frame = frames.frame(side)
            axis = frame.tail - frame.head
            t = (co - frame.head) @ axis / (axis @ axis)
            push += amount * np.exp(-((t - centre) / width) ** 2) * w[:, names.index(side)]
    _set_vertices(body_obj, co + vertex_normals(body_obj) * push[:, None])


def define(body_obj, mask, amount, iterations):
    co = _vertices(body_obj)
    edges = np.empty(len(body_obj.data.edges) * 2, int)
    body_obj.data.edges.foreach_get("vertices", edges)
    edges = edges.reshape(-1, 2)
    degree = np.bincount(edges.ravel(), minlength=len(co))[:, None]
    smooth = co.copy()
    for _ in range(iterations):
        total = np.zeros_like(smooth)
        np.add.at(total, edges[:, 0], smooth[edges[:, 1]])
        np.add.at(total, edges[:, 1], smooth[edges[:, 0]])
        smooth = 0.5 * smooth + 0.5 * total / degree
    _set_vertices(body_obj, co + (co - smooth) * (amount * mask)[:, None])
