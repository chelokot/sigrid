import numpy as np

from . import cutout, sdf, texture
from .hair import catmull_rom
from .wardrobe import belt, mantle, skirt
from .lowpoly import curve_loft, grid_part, extrude, tighten


def height(frames, ref):
    bone, t, dz = ref
    return frames.frame(bone).point(t)[2] + dz


def _axis_y(field, z):
    ys = np.linspace(-0.4, 0.4, 801)
    inside = np.nonzero(sdf.evaluate(field, np.stack([np.zeros_like(ys), ys, np.full_like(ys, z)], 1)) < 0)[0]
    return 0.5 * (ys[inside[0]] + ys[inside[-1]])


def _despike(ring, centre_y, window=3, tolerance=1.1):
    offset = ring[:, :2] - [0.0, centre_y]
    radius = np.linalg.norm(offset, axis=1)
    neighbours = np.median(np.stack([np.roll(radius, k) for k in range(-window, window + 1) if k]), 0)
    ring[:, :2] = [0.0, centre_y] + offset * np.minimum(1.0, tolerance * neighbours / radius)[:, None]
    return ring


def wrap(field, thetas, zs, lift, centre_y, tension=0.0, torso=False):
    thetas, zs = np.broadcast_arrays(np.asarray(thetas, float), np.asarray(zs, float))
    origins = np.stack([np.zeros_like(zs), np.full_like(zs, centre_y), zs], -1)
    directions = np.stack([np.sin(thetas), -np.cos(thetas), np.zeros_like(thetas)], -1)
    points = sdf.march(field, origins.reshape(-1, 3), directions.reshape(-1, 3), lift, 0.45).reshape(origins.shape)
    if torso:
        points = _despike(points, centre_y)
    if tension > 0:
        points[:, :2] = tighten(points[:, :2], np.array([0.0, centre_y]), tension)
    return points


def _band(field, spec, theta, bottom, upper):
    centre = _axis_y(field, bottom.mean())
    return np.stack([wrap(field, theta, bottom + (upper - bottom) * f, spec["lift"] + spec["puff"] * np.sin(np.pi * f),
                          centre, spec["tension"], torso=True) for f in np.linspace(0, 1, spec["rows"])])


def top(field, frames, spec):
    theta = 2 * np.pi * np.arange(spec["segments"]) / spec["segments"]
    front = np.clip(np.cos(theta) / 0.72, 0, 1)
    front = front ** 2 * (3 - 2 * front)
    back = np.clip(-np.cos(theta), 0, 1)
    bottom = height(frames, spec["bottom"]) - spec["sag"] * (1 - front) + spec["arch"] * (back ** 2 + np.clip(np.cos(theta), 0, 1) ** 18)
    upper = height(frames, spec["top"]) - spec["underarm"] * (1 - front) - spec["dip"] * back ** 2
    return grid_part("top", "top", _band(field, spec, theta, bottom, upper), ["spine_02"])


def _bindings(field, frames, bone, side, spec):
    joint = f"{bone}_{side}"
    head, tail = frames.bones[joint]
    length = np.linalg.norm(tail - head)
    axis = (tail - head) / length
    lateral = np.cross([0.0, -1.0, 0.0], axis)
    lateral /= np.linalg.norm(lateral)
    front = np.cross(axis, lateral)
    count = spec["segments"]
    theta = 2 * np.pi * np.arange(count) / count
    sign = 1 if side == "l" else -1
    radial = np.cos(theta)[:, None] * front + np.sin(theta)[:, None] * lateral
    parts = []

    def layer(material, rows):
        centres = head + np.stack([np.broadcast_to(t, count) for t, _ in rows])[..., None] * (tail - head)
        rays = np.broadcast_to(radial, centres.shape)
        surface = sdf.march(field, centres.reshape(-1, 3), rays.reshape(-1, 3), spec["lift"], 0.16, 200)
        profile = np.array([offset for _, offset in rows])[:, None, None]
        grid = surface.reshape(centres.shape) + profile * radial
        parts.append(grid_part(f"{material}_{joint}", material, grid, [joint]))
        return grid

    def band(material, t, width, lift, clasp=False):
        half = width / (2 * length)
        grid = layer(material, [(t - half, lift - 0.004), (t - half * 0.83, lift), (t + half * 0.83, lift), (t + half, lift - 0.004)])
        if clasp:
            i = sign * (count // 4 - 1)
            centre = grid[1:3, i].mean(0)
            along = grid[1, i + 1] - grid[1, i - 1]
            along /= np.linalg.norm(along)
            upright = np.cross(np.cross(along, axis), along)
            upright /= np.linalg.norm(upright)
            diamond = np.array([(-0.67, 0), (0, 0.44), (0.67, 0), (0, -0.44)]) * width
            for material, scale, depth in (("gold", 1, 0.003), ("teal", 0.60, 0.004), ("gold", 0.23, 0.005)):
                parts.append(extrude(f"stud_{joint}", material, diamond * scale, centre, along, upright, depth, [joint]))

    if bone == "calf":
        start = spec["top"]
        rim = start - 0.046 * np.cos(theta) + sign * 0.019 * np.sin(theta)
        layer("boot", [(rim + (1.01 - rim) * f, 0.0015 * np.cos(f * 9 * np.pi)) for f in np.linspace(0, 1, 18)])
        layer("teal", [(rim - 0.012, -0.004), (rim - 0.009, 0.007), (rim + 0.055, 0.006), (rim + 0.063, 0.001)])
        band("trim", rim - 0.002, 0.008, 0.009)
        band("belt", rim + 0.074, 0.033, 0.010, True)
        crossing = sign * np.sin(theta) * 0.086
        band("bracer", 0.585 + crossing, 0.029, 0.005)
        band("trim", 0.585 - crossing, 0.024, 0.008)
        band("belt", 0.746, 0.026, 0.005, True)
        band("belt", 0.914 - 0.027 * np.cos(theta), 0.038, 0.006)
        band("trim", 0.933 - 0.027 * np.cos(theta), 0.008, 0.008)
    else:
        edge = spec["start"] - 0.105 * np.sin(theta) * sign
        layer("bracer", [(edge + (0.895 - edge) * f, 0.0) for f in np.linspace(0, 1, 10)])
        layer("teal", [(edge - 0.02, -0.002), (edge - 0.012, 0.004), (edge + 0.12, 0.004)])
        band("trim", edge, 0.008, 0.006)
        band("belt", edge + 0.135, 0.023, 0.006, True)
        band("trim", 0.692 + 0.081 * np.cos(theta), 0.012, 0.004)
        band("belt", 0.862, 0.022, 0.005, True)
    return parts


def boots(field, frames, spec, side):
    from .lowpoly import loft

    joint = f"foot_{side}"
    ankle = frames.frame(joint).head
    scale = (ankle[1] - frames.frame(f"ball_{side}").tail[1]) / 209
    lateral = np.array([1 if side == "l" else -1, 0, 0])
    up = np.array([0, 0, 1])
    sections = np.asarray(spec["last"])
    parts = _bindings(field, frames, "calf", side, spec)

    def shoe(material, profile, stations, expansion, cap_start=True, cap_end=True):
        rows = []
        for i, (forward, inner, outer, height, bottom) in enumerate(stations):
            forward += expansion * ((i == len(stations) - 1) - (i == 0))
            origin = [ankle[0], ankle[1] - forward * scale, bottom * scale]
            width = (outer - inner) / 2 + expansion
            outline = np.array([(x * width + (outer + inner) / 2, z * (height - bottom) + offset) for x, z, offset in profile])
            rows.append((origin, lateral, up, scale * outline))
        parts.append(loft(f"{material}_{joint}", material, rows, [joint], cap_start, cap_end))

    sole = [(-0.92, 0, 0), (-1, 0, 4), (-1, 0, 14), (1, 0, 14), (1, 0, 4), (0.92, 0, 0)]
    seam = [(-1, 0, 13), (-1, 0, 17), (1, 0, 17), (1, 0, 13)]
    hide = [(-0.97, 0, 10), (-1, 0, 21), (-0.91, 0.64, 5), (-0.65, 0.87, 0), (-0.35, 0.97, 0), (0, 1, 0),
            (0.35, 0.97, 0), (0.65, 0.87, 0), (0.91, 0.64, 5), (1, 0, 21), (0.97, 0, 10)]
    shoe("belt", sole, sections, 3)
    shoe("trim", seam, sections, 2)
    shoe("boot", hide, sections[:12], 0, cap_end=False)
    shoe("bracer", hide, sections[11:], 0, cap_start=False)
    return parts


def bracer(field, frames, spec, side):
    return _bindings(field, frames, "lowerarm", side, spec)


def helmet(head, spec):
    n = spec["segments"]
    theta = 2 * np.pi * np.arange(n) / n
    band = head.eye[2] + spec["band"]
    rows = []
    for phi in np.radians(86 * np.sin(np.linspace(0, np.pi / 2, spec["rows"]))):
        directions = np.stack([np.sin(theta) * np.cos(phi), -np.cos(theta) * np.cos(phi), np.full(n, np.sin(phi))], 1)
        rows.append(np.array([head.hit(d, spec["lift"]) for d in directions]))
    rows[0][:, 2] = band
    rim = np.stack([rows[0] + [0, 0, -0.01], rows[0] + [0, 0, 0.012]])
    rim[..., :2] += (rim[..., :2] - head.centre[:2]) * 0.06
    parts = [grid_part("helmet", "steel", np.array(rows), ["head"]), grid_part("helmet_band", "gold", rim, ["head"])]
    for s in (1, -1):
        horn = [head.eye + np.array(p) * [s, 1, 1] for p in spec["horn"]]
        horn = catmull_rom(horn, 12)
        parts.append(curve_loft("horn", "horn", horn, np.linspace(spec["horn_radius"], 0.002, len(horn)) ** 1.0, 14, ["head"]))
    return parts


def axe(field, frames, spec):
    top, bottom = (np.array(frames.frame("torso").point(t, lateral=x)) for t, x in (spec["top"], spec["bottom"]))
    top, bottom = sdf.march(field, np.stack([top, bottom]), np.array([[0.0, 1.0, 0.0]] * 2), spec["gap"], 0.4)
    along = (top - bottom) / np.linalg.norm(top - bottom)
    outward = np.array([0.0, 1.0, 0.0]) - along[1] * along
    outward /= np.linalg.norm(outward)
    side = np.cross(along, outward)
    handle = curve_loft("axe_handle", "wood", catmull_rom([bottom, (top + bottom) / 2, top + along * 0.06], 8), [0.012] * 8, 12, ["spine_02"], up=outward)
    grip = curve_loft("axe_grip", "belt", [bottom + along * 0.02, bottom + along * 0.16], [0.0135, 0.0135], 12, ["spine_02"], up=outward)
    straps = [curve_loft("axe_strap", "belt", [p - side * 0.03 + outward * 0.004, p + side * 0.03 + outward * 0.004], [0.006, 0.006], 8, ["spine_02"], up=outward)
              for p in (top - along * 0.12, bottom + along * 0.22)]
    b = spec["blade"]
    outline = [(0.0, 0.03), (0.35 * b, 0.035), (0.75 * b, 0.07), (b, 0.085), (1.05 * b, 0.02), (b, -0.06), (0.8 * b, -0.09),
               (0.55 * b, -0.02), (0.25 * b, -0.015), (0.0, -0.02), (-0.03, -0.01), (-0.03, 0.02)]
    head = extrude("axe_head", "steel", outline, top - along * 0.03, side, along, 0.012, ["spine_02"])
    return [handle, grip, head] + straps


def briefs(field, frames, skin, spec, material):
    pelvis = frames.frame("pelvis").head
    hip = frames.frame("thigh_l").head[1]
    floor = frames.perineum(skin[0]) - pelvis[2] - spec["floor"]

    def region(points):
        offset = points - pelvis
        ahead = hip - points[:, 1]
        x, z = np.abs(offset[:, 0]), offset[:, 2]
        facing = np.cos(np.arctan2(x, ahead))
        front = np.clip(ahead / spec["blend"] + 0.5, 0, 1)
        waist = spec["waist"] - spec["dip"][0] * np.clip(facing, 0, None) ** 2 - spec["dip"][1] * np.clip(-facing, 0, None) ** 2
        shape = []
        for gusset, crotch, side, curve in zip(spec["gusset"], spec["crotch"], spec["side"], spec["curve"]):
            reach = (x - gusset) / (side - gusset)
            arc = (1 - np.clip(1 - reach, 0, 1) ** 2) ** curve
            shape.append(crotch + (waist - spec["band"] - crotch) * arc + np.minimum(reach, 0))
        legline = front * shape[0] + (1 - front) * shape[1]
        return np.minimum(np.minimum(waist - z, z - legline), z - floor)

    piece = cutout.shell(field, skin, region, pelvis, spec["lift"], spec["relax"], material, material, ["pelvis"])
    levels = pelvis[2] + np.linspace(floor + 0.01, spec["waist"], 30)
    widths = spec["bridge"] * np.clip((levels - levels[0]) / 0.13, 0, 1)
    origins = np.column_stack((widths, np.full_like(levels, hip), levels))
    support = sdf.march(field, origins, np.broadcast_to([0, 1, 0], origins.shape), spec["lift"], 0.24)
    x, y, z = piece.verts.T
    span = np.interp(z, levels, widths)
    centre = (y > hip) & (np.abs(x) < span)
    chord = np.interp(z[centre], levels, support[:, 1])
    slack = (1 - (x[centre] / span[centre]) ** 2) * (0.012 - 0.011 * span[centre] / spec["bridge"])
    y[centre] = np.maximum(y[centre], chord - slack)
    return [piece]


def underwear(field, frames, skin, spec):
    bra = spec["bra"]
    theta = 2 * np.pi * np.arange(bra["segments"]) / bra["segments"]
    front = np.cos(theta)
    under = height(frames, bra["bottom"]) - bra["sag"] * np.clip(-front, 0, 1)
    cup = np.exp(-((np.degrees(np.arccos(front)) - bra["cup_angle"]) / bra["spread"]) ** 2)
    upper = under + bra["width"] + (height(frames, bra["top"]) - under - bra["width"]) * cup
    grid = _band(field, bra, theta, under, upper)
    parts = {"Breastband": [grid_part("bra", "bra", grid, ["spine_02"])],
             "Panties": briefs(field, frames, skin, spec["panties"], "panties")}
    centre = grid.mean(axis=(0, 1))
    for sign, side in ((1, "l"), (-1, "r")):
        start, end = [grid[-2, np.argmin(np.abs(theta - np.radians(a * sign) % (2 * np.pi)))] for a in (bra["cup_angle"], 155)]
        shoulder = frames.frame("clavicle_" + side).point(0.64)
        t = np.linspace(0, 1, 48)
        lateral = start[0] + (end[0] - start[0]) * t + (shoulder[0] - 0.5 * (start[0] + end[0])) * np.sin(np.pi * t)
        origins = np.tile(centre, (len(t), 3, 1))
        origins[:, :, 0] = lateral[:, None] + [-0.008, 0.0, 0.008]
        arc = np.array([start, end]) - centre
        begin, finish = np.arctan2(arc[:, 2], -arc[:, 1]) % (2 * np.pi)
        angles = np.linspace(begin, finish, len(t))
        rays = np.column_stack((np.zeros_like(t), -np.cos(angles), np.sin(angles)))
        strap = sdf.march(field, origins.reshape(-1, 3), np.repeat(rays, 3, axis=0), bra["lift"] + 0.002, 0.32)
        parts["Breastband"].append(grid_part("bra_strap", "bra_strap", strap.reshape(origins.shape), ["spine_03"], closed=False, inside=centre))
    return parts


def outfit(field, frames, head, skin, spec):
    return {**underwear(field, frames, skin, spec["underwear"]), "Top": [top(field, frames, spec["top"])],
            "Bottom": briefs(field, frames, skin, spec["bottom"], "bottom"), "Belt": belt(field, frames, spec["belt"]),
            "Skirt": skirt(field, frames, spec["skirt"]), "Mantle": mantle(field, frames, spec["mantle"]),
            "Boots": boots(field, frames, spec["boots"], "l") + boots(field, frames, spec["boots"], "r"),
            "Bracers": bracer(field, frames, spec["bracers"], "l") + bracer(field, frames, spec["bracers"], "r"),
            "Helmet": helmet(head, spec["helmet"]), "Axe": axe(field, frames, spec["axe"])}


def _noise(p, scale):
    return np.modf(np.sin(p @ np.array([12.9898, 78.233, 37.719]) * scale) * 43758.5453)[0] % 1.0


def paint(material, pos, nrm, flow, look):
    c = {k: texture.srgb(v) for k, v in look.items()}
    u, v = flow[:, 0], flow[:, 1]
    out = np.zeros((len(pos), 3))
    for name in np.unique(material):
        sel = material == name
        p, uu, vv = pos[sel], u[sel], v[sel]
        edge = np.minimum(vv, 1 - vv)
        if name in ("top", "bottom", "bra", "panties", "bra_strap"):
            color = c[name.replace("_strap", "")] * (0.93 + 0.07 * _noise(p, 40))[:, None]
            if name in ("bra", "panties"):
                trim = np.clip(1 - edge / 0.09, 0, 1)[:, None]
                color = color * (1 - trim) + c["trim"] * trim
            if name in ("top", "bottom"):
                hem = np.maximum(edge, 0) * (0.09 if name == "top" else cutout.TRIM)
                color *= (1 - 0.24 * np.exp(-hem / 0.0015) + 0.075 * np.exp(-((hem - 0.0026) / 0.0013) ** 2))[:, None]
            if name == "bottom":
                drop = np.clip((p[:, 2].max() - p[:, 2] - 0.05) / 0.1, 0, 1)
                cleft = (0.68 * np.clip(nrm[sel, 1], 0, 1) * np.exp(-(p[:, 0] / 0.018) ** 2) * drop)[:, None]
                color = color * (1 - cleft) + c["cleft"] * cleft
            out[sel] = color
        elif name == "brocade":
            x = uu - 0.5
            y = (vv * 13) % 1 - 0.5
            knot = np.abs(np.abs(x) + np.abs(y) * 0.83 - 0.34)
            thread = np.maximum(np.exp(-(knot / 0.056) ** 2), 0.82 * np.exp(-((np.abs(x) - 0.41) / 0.04) ** 2))
            bead = np.exp(-((x / 0.093) ** 2 + (y / 0.1) ** 2))
            base = c["skirt"] + (c["trim"] - c["skirt"]) * thread[:, None]
            out[sel] = (base + (c["gold"] - base) * bead[:, None]) * (0.91 + 0.15 * _noise(p, 90))[:, None]
        elif name in ("tunic", "skirt", "teal"):
            x, y, z = p.T
            weave = np.sin((x + y + z) * 950) * np.sin((x + y - z) * 950)
            fold = np.sin(2 * np.pi * uu + p @ [24, 21, 14])
            light = 0.95 + 0.075 * fold + 0.038 * weave + 0.036 * _noise(p, 60)
            color = c[name] * light[:, None]
            if name == "skirt":
                hem = np.clip(vv, 0, 1)
                diamond = np.abs(np.abs((uu * 5 % 1) - 0.5) + np.abs(hem - 0.085) * 10 - 0.345)
                trim = np.maximum(0.86 * np.exp(-((hem - 0.03) / 0.008) ** 2), 0.7 * np.exp(-(diamond / 0.065) ** 2))
                color += (c["trim"] - color) * trim[:, None]
            out[sel] = color
        elif name in ("belt", "strap", "boot", "bracer"):
            rim = np.clip(edge, 0, 0.5)
            grain = 0.068 * np.sin(p @ [29, 68, 153]) + 0.13 * (_noise(p, 99) - 0.5)
            color = c[name] * (0.95 + grain - 0.19 * np.exp(-rim / 0.052))[:, None]
            scuff = np.exp(-((rim - 0.038) / 0.02) ** 2)
            stitch = np.exp(-((rim - 0.09) / 0.018) ** 2) * np.clip(1.2 + np.sin(uu * np.pi * 132) * 2, 0, 1)
            out[sel] = color + (c["trim"] - color) * (0.18 * scuff + 0.36 * stitch)[:, None]
        elif name == "gold":
            highlight = np.clip(nrm[sel] @ [0.27, -0.31, 0.86], -1, 1)
            out[sel] = c[name] * (0.87 + 0.3 * highlight + 0.08 * _noise(p, 82))[:, None]
        elif name == "wood":
            out[sel] = c["wood"] * (0.88 + 0.12 * np.sin(vv * 90 + np.sin(uu * 30) * 2))[:, None]
        else:
            out[sel] = c[name] * np.clip(0.9 + 0.12 * nrm[sel, 2:3], 0.75, 1.05)
    return np.clip(out, 0, 1)
