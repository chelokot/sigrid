import json

import bpy
import numpy as np

from . import human
from .mesher import _vertices, _set_vertices, vertex_normals
from .skin import _mask, lid_margins

def _vertex_uv(obj):
    mesh = obj.data
    uv = np.empty(len(mesh.loops) * 2)
    mesh.uv_layers.active.data.foreach_get("uv", uv)
    corners = np.empty(len(mesh.loops), int)
    mesh.loops.foreach_get("vertex_index", corners)
    total = np.zeros((len(mesh.vertices), 2))
    np.add.at(total, corners, uv.reshape(-1, 2))
    return total / np.bincount(corners, minlength=len(mesh.vertices))[:, None]


def _smoothstep(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def offsets(local, planes):
    delta = np.zeros_like(local)
    for offset, sigma, shift in planes:
        for side in (-1, 1) if offset[0] else (1,):
            axis = np.array([side, 1, 1])
            weight = np.exp(-np.sum(((local - axis * offset) / sigma) ** 2, 1))
            delta += np.outer(weight, axis * shift) * 0.001
    return delta


def sculpt(body, centres, spec):
    co = _vertices(body)
    origin = np.mean(centres, 0)
    x, y, z = (co - origin).T
    lateral = np.abs(x)
    drop, width, lift, inset = np.array(spec["profile"]).T
    front = _smoothstep((0.07 - y) / 0.07) * _smoothstep((0.11 - lateral) / 0.03)
    jaw = _smoothstep((lateral - 0.024) / 0.032) * front
    co[:, 0] += x * np.interp(-z, drop, width) * jaw
    co[:, 1] += np.interp(-z, drop, inset) * front
    co[:, 2] += np.interp(-z, drop, lift) * front
    cheek = _smoothstep((lateral - 0.032) / 0.025) * _smoothstep((0.038 - y) / 0.034)
    cheek *= _smoothstep((-z - 0.012) / 0.017) * _smoothstep((z + 0.112) / 0.025)
    co -= spec["cheek_smooth"] * cheek[:, None] * human._relief(body, co, 2)
    local = (co - origin) * 1000
    co += offsets(local, spec["planes_mm"])
    local[:, 0] = np.abs(local[:, 0])
    corners = np.exp(-np.sum(((local - [26, -27, -74]) / [10, 16, 13]) ** 2, 1))
    co -= 0.55 * corners[:, None] * human._relief(body, co, 2)
    x, y, z = ((co - origin) * 1000).T
    x = np.abs(x)
    seam = np.interp(x, *np.array(spec["seam_mm"]).T)
    falloff = np.exp(-((z - seam) / 5.5) ** 2 - ((y + 31) / 15) ** 2 - (x / 29) ** 6)
    co[:, 2] += 0.00055 * falloff * (seam - z)
    jawline = -120 + 0.35 * (y + 16) + 0.43 * np.maximum(x - 12, 0)
    edge = _smoothstep((z + 126) / 10) * _smoothstep((54 - y) / 26) * _smoothstep((78 - x) / 18)
    co[:, 2] += 0.006 * edge * np.tanh(np.maximum(jawline - z, 0) / 8)
    _set_vertices(body, co)


def refine(body, centres, spec):
    co = _vertices(body)
    local = (co - np.mean(centres, 0)) * 1000
    lateral = local.copy()
    lateral[:, 0] = np.abs(lateral[:, 0])
    nose = np.exp(-np.sum(((lateral - [9, -42, -45]) / [15, 17, 15]) ** 2, 1))
    co -= 0.96 * nose[:, None] * human._relief(body, co, 4)
    co += offsets(local, spec["nose_mm"])
    mask = _smoothstep((-local[:, 2] - 12) / 17) * _smoothstep((local[:, 2] + 150) / 23)
    delta = offsets(local, spec["fullness_mm"]) * mask[:, None]
    _set_vertices(body, co + delta)
    return delta


def portrait_normals(body, centres):
    p = (_vertices(body) - np.mean(centres, 0)) * 1000
    radius = np.linalg.norm((p - [0, -39, -42]) / [24, 23, 19], axis=1)
    area = radius < 1.6
    normals = vertex_normals(body)
    n = normals[area]
    points = p[area]
    distance2 = np.sum((points[:, None] - points[None, :]) ** 2, 2)
    weight = np.exp(-distance2 / 4.5 ** 2) * np.maximum(0, 0.35 + n @ n.T)
    filtered = weight @ n / weight.sum(1, keepdims=True)
    mix = 0.95 * _smoothstep((1.3 - radius) * 2)
    normals[area] += mix[area, None] * (filtered - n)
    return normals, mix


def landmarks(body, centres):
    co = _vertices(body)
    size = 512
    uv = np.clip((_vertex_uv(body) * size).astype(int), 0, size - 1)
    lips = _mask("lips", size)[uv[:, 1], uv[:, 0]]
    on_lips = lips > 0.5
    corners = co[on_lips][np.argsort(np.abs(co[on_lips, 0]))[-6:]]
    mouth = np.array([0.0, co[on_lips, 1].min(), corners[:, 2].mean()])
    eyes = np.mean(centres, 0)
    ridge = co[(np.abs(co[:, 0]) < 0.004) & (co[:, 2] < eyes[2] - 0.015) & (co[:, 2] > mouth[2] + 0.012)]
    tip = ridge[np.argmin(ridge[:, 1])]
    lip_points = co[on_lips]
    corners = {1: lip_points[np.argmax(lip_points[:, 0])], -1: lip_points[np.argmin(lip_points[:, 0])]}
    return {"lips": lips, "mouth": mouth, "tip": tip, "corners": corners}


def features(body, centres, radius):
    co = _vertices(body)
    marks = landmarks(body, centres)
    near_eye = np.min([np.linalg.norm(co - c, axis=1) for c in centres], 0) < radius
    near_mouth = np.linalg.norm((co - marks["mouth"]) * [0.7, 1.0, 1.0], axis=1) < radius
    near_nose = np.linalg.norm(co - marks["tip"], axis=1) < radius * 0.7
    return near_eye | near_mouth | near_nose


def _side(centre):
    return "l" if centre[0] > 0 else "r"


def eye_bones(centres):
    forward = np.array([0.0, -0.02, 0.0])
    return [(f"{part}_{_side(c)}", c, c + forward, "head") for c in centres for part in ("eye", "lid_upper", "lid_lower")]


def lid_weights(body, centres, radius, spec):
    co = _vertices(body)
    weights, angles = {}, {}
    for centre, margin in zip(centres, lid_margins(body, centres)):
        offset, azimuth, elevation, top, bottom, m_azimuth = _opening(co, centre, margin)
        middle_azimuth = (m_azimuth.min() + m_azimuth.max()) / 2
        span = _smoothstep(1 - (np.abs(azimuth - middle_azimuth) - np.ptp(m_azimuth) / 2 - spec["corner"]) / 0.3)
        near = _smoothstep(1 - (np.linalg.norm(offset, axis=1) - radius) / spec["reach"]) * (offset[:, 1] < 0) * span
        gap = top - bottom
        probe = centre + radius * np.array([[np.sign(centre[0]) * np.sin(middle_azimuth), -np.cos(middle_azimuth), 0.0]])
        _, _, _, probe_top, probe_bottom, _ = _opening(probe, centre, margin)
        widest = float(probe_top[0] - probe_bottom[0])
        share = np.clip(gap / widest, 0, 1)
        share += spec["corner_closure"] * _smoothstep(np.abs(azimuth) / 0.75) * share * (1 - share)
        middle = (top + bottom) / 2
        upper = np.where(elevation >= middle, _smoothstep(1 - (elevation - top) / spec["band"]), 0.0) * near * share
        lower = np.where(elevation < middle, _smoothstep(1 - (bottom - elevation) / spec["band"]), 0.0) * near * share
        side = _side(centre)
        weights[f"lid_upper_{side}"], weights[f"lid_lower_{side}"] = upper, lower
        angles[side] = [round(spec["blink"][0] * widest, 4), round(spec["blink"][1] * widest, 4)]
    return weights, angles


def _opening(co, centre, margin):
    offset = co - centre
    side = np.sign(centre[0])
    azimuth = np.arctan2(offset[:, 0] * side, -offset[:, 1])
    elevation = np.arctan2(offset[:, 2], -offset[:, 1])
    m = margin - centre
    m_azimuth, m_elevation = np.arctan2(m[:, 0] * side, -m[:, 1]), np.arctan2(m[:, 2], -m[:, 1])
    middle = np.median(m_elevation)
    upper, lower = m_elevation > middle, m_elevation <= middle
    order_u, order_l = np.argsort(m_azimuth[upper]), np.argsort(m_azimuth[lower])
    top = np.interp(azimuth, m_azimuth[upper][order_u], m_elevation[upper][order_u])
    bottom = np.interp(azimuth, m_azimuth[lower][order_l], m_elevation[lower][order_l])
    return offset, azimuth, elevation, top, bottom, m_azimuth


def _lids(co, centre, radius, margin, spec, drop, lift):
    offset, azimuth, elevation, top, bottom, m_azimuth = _opening(co, centre, margin)
    rho = np.hypot(offset[:, 1], offset[:, 2])
    span = _smoothstep(1 - (np.abs(azimuth - (m_azimuth.min() + m_azimuth.max()) / 2) - np.ptp(m_azimuth) / 2 - spec["corner"]) / 0.3)
    near = _smoothstep(1 - (np.linalg.norm(offset, axis=1) - radius) / spec["reach"]) * (offset[:, 1] < 0) * span
    gap, middle, band = top - bottom, (top + bottom) / 2, spec["band"]

    def moved(upper_drop, lower_rise):
        upper_to, lower_to = top - upper_drop * gap, bottom + lower_rise * gap
        upper = np.where(elevation >= top, upper_to + (elevation - top) * (top + band - upper_to) / band, upper_to - (top - elevation) * spec["tuck"])
        lower = np.where(elevation <= bottom, lower_to - (bottom - elevation) * (lower_to - bottom + band) / band, lower_to + (elevation - bottom) * spec["tuck"])
        target = np.where(elevation >= middle, np.where(elevation > top + band, elevation, upper), np.where(elevation < bottom - band, elevation, lower))
        turned = elevation + (target - elevation) * near
        floor = np.sqrt(np.maximum((radius + spec["clearance"]) ** 2 - offset[:, 0] ** 2, 0.0))
        r = np.where(near > 0, np.maximum(rho, floor), rho)
        out = offset.copy()
        out[:, 1], out[:, 2] = -r * np.cos(turned), r * np.sin(turned)
        return centre + out

    cheek = _smoothstep(1 - np.linalg.norm((offset - [0.0, 0.0, -radius * 2.2]) * [0.8, 1.0, 1.0], axis=1) / spec["cheek"]) * (offset[:, 1] < 0.004)
    return moved(*drop) + np.outer(cheek, [0.0, 0.0, lift])


def lash_anchors(hair_obj, materials, body, centres):
    faces = np.array([p.vertices[:] for p, m in zip(hair_obj.data.polygons, materials) if m == "lash"])
    co, base = _vertices(hair_obj), _vertices(body)
    edge = np.concatenate([np.argmin(np.linalg.norm(margin[:, None] - base[None], axis=2), axis=1) for margin in lid_margins(body, centres)])
    roots = (co[faces[:, 0]] + co[faces[:, 1]]) / 2
    nearest = edge[np.argmin(np.linalg.norm(roots[:, None] - base[edge][None], axis=2), axis=1)]
    return faces.ravel(), np.repeat(nearest, faces.shape[1])


def lash_shapes(hair_obj, anchors, body, targets):
    lash, skin = anchors
    co, base = _vertices(hair_obj), _vertices(body)
    shapes = {name: co.copy() for name in targets}
    for name, moved in targets.items():
        shapes[name][lash] += moved[skin] - base[skin]
    return shapes


def rest_lids(body, centres, radius, spec):
    co = _vertices(body)
    for centre, margin in zip(centres, lid_margins(body, centres)):
        near = np.linalg.norm(co - centre, axis=1) < radius + spec["reach"]
        co[near] = _lids(co, centre, radius, margin, spec, spec["rest"], 0.0)[near]
    _set_vertices(body, co)


def shapes(body, centres, radius, spec):
    co = _vertices(body)
    marks = landmarks(body, centres)
    squint = co.copy()
    for centre, margin in zip(centres, lid_margins(body, centres)):
        narrowed = _lids(co, centre, radius, margin, spec["lids"], spec["lids"]["squint"], spec["lids"]["lift"])
        moved = np.linalg.norm(co - centre, axis=1) < radius + spec["lids"]["reach"] + spec["lids"]["cheek"]
        squint[moved] = narrowed[moved]
    lips = _smoothstep((marks["lips"] - 0.15) / 0.6)
    press = co + np.stack([np.zeros(len(co)), np.full(len(co), spec["press"]["inward"]), (marks["mouth"][2] - co[:, 2]) * spec["press"]["squeeze"]], 1) * lips[:, None]
    flare = co.copy()
    for s in (1, -1):
        wing = marks["tip"] + np.array([s * spec["flare"]["width"], spec["flare"]["back"], -spec["flare"]["drop"]])
        weight = np.exp(-(np.linalg.norm(co - wing, axis=1) / spec["flare"]["radius"]) ** 2) * (np.sign(co[:, 0]) == s)
        flare += np.outer(weight, [s * spec["flare"]["amount"], 0.0, spec["flare"]["amount"] * 0.4])
    return {"Squint": squint, "Press": press, "Flare": flare, **expressions(body, centres, radius, marks, spec)}


def _gauss(co, point, sigma):
    return np.exp(-(np.linalg.norm(co - point, axis=1) / sigma) ** 2)


def expressions(body, centres, radius, marks, spec):
    co = _vertices(body)
    front = _smoothstep(-vertex_normals(body)[:, 1] / 0.35)
    brow = spec["brow"]
    path = np.array(brow["path"])
    inner, outer = path[0, 0], path[-1, 0]
    shapes = {name: np.zeros_like(co) for name in ("Smile", "Frown", "BrowDown", "BrowUpL", "BrowUpR", "BrowSad", "Crinkle")}
    for centre in centres:
        s = np.sign(centre[0])
        lateral, height = (co[:, 0] - centre[0]) * s, co[:, 2] - centre[2]
        line = np.interp(lateral, path[:, 0], path[:, 1])
        along = _smoothstep(1 - np.maximum(inner - lateral, lateral - outer).clip(0) / brow["fade"])
        rise = np.where(height > line, np.exp(-((height - line) / brow["forehead"]) ** 2), np.exp(-((line - height) / brow["below"]) ** 2))
        band = rise * along * front * (co[:, 1] < centre[1] + 0.004)
        fold = _smoothstep((np.linalg.norm(co - centre, axis=1) - radius - brow["fold"]) / 0.01)
        inside = np.clip((outer - lateral) / (outer - inner), 0, 1)
        shapes["BrowUpL" if s > 0 else "BrowUpR"] += np.outer(band, [0.0, -0.0006, brow["raise"]])
        shapes["BrowDown"] += (band * fold)[:, None] * np.stack([-s * brow["knit"] * inside, -0.0008 * inside, -brow["lower"] * (0.4 + 0.6 * inside)], 1)
        shapes["BrowSad"] += band[:, None] * np.stack([-s * 0.001 * inside, np.zeros(len(co)), brow["sad"] * inside - 0.001 * (1 - inside)], 1)
        crinkle = spec["crinkle"]
        cheek = _gauss(co, centre + [s * crinkle["cheek"][0], crinkle["cheek"][1], crinkle["cheek"][2]], crinkle["sigma"]) * front
        crow = _gauss(co, centre + [s * crinkle["crow"][0], crinkle["crow"][1], crinkle["crow"][2]], crinkle["sigma"] * 0.6) * front
        shapes["Crinkle"] += np.outer(cheek, [0.0, -0.0008, crinkle["lift"]]) + np.outer(crow, [-s * crinkle["pinch"], 0.0, 0.0006])
    smile, frown = spec["smile"], spec["frown"]
    for s, corner in marks["corners"].items():
        around = _gauss(co, corner, smile["sigma"])
        shapes["Smile"] += np.outer(around, [s * smile["wide"], smile["back"], smile["up"]])
        cheek = _gauss(co, corner + [s * 0.012, -0.002, 0.018], smile["sigma"] * 1.2) * front
        shapes["Smile"] += np.outer(cheek, [0.0, -0.0008, smile["cheek"]])
        shapes["Frown"] += np.outer(around, [s * 0.0008, 0.0005, -frown["down"]])
    chin = _gauss(co, marks["mouth"] + [0.0, 0.0, -frown["chin_drop"]], smile["sigma"]) * front
    shapes["Frown"] += np.outer(chin, [0.0, -0.0006, frown["chin"]])
    return {name: co + offset for name, offset in shapes.items()}


def add_shapes(body, targets):
    body.shape_key_add(name="Basis", from_mix=False)
    for name in targets:
        key = body.shape_key_add(name=name, from_mix=False)
        key.data.foreach_set("co", targets[name].astype(np.float32).ravel())
        key.slider_max = 1.0


def tag_eyes(balls, look, lids):
    tilt = np.radians(look["gaze_up"])
    for obj, centre, radius in balls:
        obj["iris"] = json.dumps({"centre": [round(float(v), 5) for v in centre], "axis": [0.0, round(-np.cos(tilt), 5), round(np.sin(tilt), 5)],
                                  "radius": round(float(radius), 5), "pupil": look["pupil_angle"], "iris": look["iris_angle"], "lids": lids[_side(centre)]})


def curves(action, duration, spec):
    exertion = np.asarray(action["exertion"])
    t = np.arange(len(exertion)) / (len(exertion) - 1) * duration
    period = duration / max(1, round(duration / 3.6))
    breath = np.maximum(0.0, np.sin(2 * np.pi * t / period))
    return {"Press": np.clip(spec["press"] * exertion ** 0.8, 0, 1), "Squint": np.clip(spec["squint"] * exertion, 0, 1),
            "Flare": np.clip(spec["breath"] * breath + spec["effort_flare"] * exertion, 0, 1)}


def animate(mesh, actions, spec):
    keys = mesh.data.shape_keys
    keys.animation_data_create()
    for action in actions:
        face = bpy.data.actions.new(action.name + "Face")
        face.use_fake_user = True
        keys.animation_data.action = face
        start, end = (int(v) for v in action.frame_range)
        driven = curves(action, (end - start) / bpy.context.scene.render.fps, spec)
        for name in [block.name for block in keys.key_blocks if block.name in driven]:
            block, values = keys.key_blocks[name], driven[name]
            for frame, value in zip(range(start, end + 1), values):
                block.value = float(value)
                block.keyframe_insert("value", frame=frame)
        track = keys.animation_data.nla_tracks.new()
        track.name = action.name
        track.strips.new(action.name, start, face)
    keys.animation_data.action = None
    for block in keys.key_blocks:
        block.value = 0.0
