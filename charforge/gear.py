import numpy as np

from . import cutout, sdf, texture
from .hair import catmull_rom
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


def top(field, frames, spec):
    theta = 2 * np.pi * np.arange(spec["segments"]) / spec["segments"]
    base = height(frames, spec["bottom"])
    bottom = base - spec["sag"] * np.clip(-np.cos(theta), 0, None) ** 2
    upper = height(frames, spec["top"]) - spec["dip"] * np.clip(np.cos(theta), 0, None) ** 6 - spec["underarm"] * np.sin(theta) ** 4
    grid = np.stack([wrap(field, theta, bottom + (upper - bottom) * f, spec["lift"] + spec["puff"] * np.sin(np.pi * f),
                          _axis_y(field, base + (upper.max() - base) * f), spec["tension"] * f, torso=True) for f in np.linspace(0, 1, spec["rows"])])
    return grid_part("top", "top", grid, ["spine_02"])


def belt(field, frames, spec):
    theta = 2 * np.pi * np.arange(spec["segments"]) / spec["segments"]
    low, high = height(frames, spec["bottom"]), height(frames, spec["top"])
    grid = np.stack([wrap(field, theta, z, spec["lift"] + bulge, _axis_y(field, z), 1.0, torso=True) for z, bulge in ((low, 0.0), ((low + high) / 2, 0.002), (high, 0.0))])
    buckle = extrude("buckle", "gold", [(-0.026, -0.02), (0.026, -0.02), (0.026, 0.02), (-0.026, 0.02)], grid[1, 0] + [0, -0.004, 0],
                     np.array([1.0, 0, 0]), np.array([0, 0, 1.0]), 0.008, ["pelvis"])
    return [grid_part("belt", "belt", grid, ["pelvis"]), buckle]


def skirt(field, frames, spec):
    top_z = height(frames, spec["top"])
    centre_y = _axis_y(field, top_z)
    gap = np.radians(spec["gap"])
    zs = np.linspace(top_z, top_z - spec["length_back"] - 0.02, 40)
    parts = []
    for p in range(spec["panels"]):
        start = 2 * np.pi * p / spec["panels"] + gap / 2
        thetas = start + (2 * np.pi / spec["panels"] - gap) * np.linspace(0, 1, spec["columns"] + 1)
        surface = wrap(field, thetas[None], zs[:, None], spec["lift"], centre_y)
        hang = np.maximum.accumulate(np.linalg.norm(surface[..., :2] - [0, centre_y], axis=-1), axis=0)
        grid = np.zeros((spec["rows"], len(thetas), 3))
        for i, theta in enumerate(thetas):
            length = spec["length_front"] + (spec["length_back"] - spec["length_front"]) * (1 - np.cos(theta)) / 2
            for k, f in enumerate(np.linspace(0, 1, spec["rows"])):
                z = top_z - length * f
                r = np.interp(z, zs[::-1], hang[::-1, i]) + spec["flare"] * f ** 1.5
                grid[k, i] = (np.sin(theta) * r, centre_y - np.cos(theta) * r, z)
        parts.append(grid_part("skirt_panel", "skirt", grid, ["pelvis"], closed=False, inside=np.array([0.0, centre_y, grid[..., 2].mean()])))
    return parts


def mantle(field, frames, spec):
    collar, hem = height(frames, spec["collar"]), height(frames, spec["hem"])
    tufts = []
    for row, (start, end, radius) in enumerate(spec["rows"]):
        for theta in 2 * np.pi * (np.arange(spec["tufts"]) + 0.5 * (row % 2)) / spec["tufts"]:
            fractions = np.linspace(start, end, len(spec["profile"]))
            zs = collar + (hem - collar) * fractions
            points = np.concatenate([wrap(field, theta, z, spec["lift"] + spec["drape"] * f, _axis_y(field, z)) [None] for z, f in zip(zs, fractions)])
            outward = np.array([np.sin(theta), -np.cos(theta), 0.0])
            tufts.append(curve_loft("mantle_tuft", "fur", points, radius * np.array(spec["profile"]), 6, ["spine_03"], up=outward, squash=spec["squash"]))
    return tufts


def _rings(field, head, tail, ts, n, lift):
    axis = (tail - head) / np.linalg.norm(tail - head)
    side = np.cross(np.array([0.0, -1.0, 0.0]), axis)
    side /= np.linalg.norm(side)
    face = np.cross(axis, side)
    theta = 2 * np.pi * np.arange(n) / n
    directions = np.cos(theta)[:, None] * face + np.sin(theta)[:, None] * side
    return np.stack([sdf.march(field, head + (tail - head) * t, directions, lift + extra, 0.3) for t, extra in ts])


def boots(field, frames, spec, side):
    calf, foot, ball = (frames.frame(f"{b}_{side}") for b in ("calf", "foot", "ball"))
    n = spec["segments"]
    leg = _rings(field, calf.head, calf.tail, [(t, 0.0) for t in np.linspace(spec["top"], 0.97, 10)], n, spec["lift"])
    heel = foot.head + [0.0, 0.04, -0.012]
    toe = ball.tail + [0.0, -0.02, 0.018]
    shell = _rings(field, heel, toe, [(t, 0.0) for t in np.linspace(0.0, 1.0, 10)], n, spec["lift"])
    shell[..., 2] = np.maximum(shell[..., 2], 0.002)
    cuff = _rings(field, calf.head, calf.tail, [(spec["top"] - 0.04, 0.003), (spec["top"] - 0.015, spec["cuff"]),
                                              (spec["top"] + 0.03, spec["cuff"] * 0.85), (spec["top"] + 0.055, 0.003)], n + 8, spec["lift"])
    cuff[1:3, :, 2] += np.where(np.arange(n + 8) % 2 == 0, 0.006, -0.003)
    return [grid_part(f"boot_{side}", "boot", leg, [f"calf_{side}"]), grid_part(f"boot_foot_{side}", "boot", shell, [f"foot_{side}"]),
            grid_part(f"cuff_{side}", "fur", cuff, [f"calf_{side}"])]


def bracer(field, frames, spec, side):
    arm = frames.frame(f"lowerarm_{side}")
    ts = [(t, spec["lift"] * (1.5 if i in (0, 7) else 0.0)) for i, t in enumerate(np.linspace(spec["start"], 0.98, 8))]
    return grid_part(f"bracer_{side}", "bracer", _rings(field, arm.head, arm.tail, ts, spec["segments"], spec["lift"]), [f"lowerarm_{side}"])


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
    seam = skin[0][(np.abs(skin[0][:, 0]) < 0.004) & (np.abs(skin[0][:, 2] - pelvis[2]) < 0.16)]
    floor = seam[:, 2].min() - pelvis[2] - spec["floor"]

    def region(points):
        offset = points - pelvis
        ahead = hip - points[:, 1]
        x, z = np.abs(offset[:, 0]), offset[:, 2]
        facing = np.cos(np.arctan2(x, ahead))
        front = np.clip(ahead / spec["blend"] + 0.5, 0, 1)
        waist = spec["waist"] - spec["dip"][0] * np.clip(facing, 0, None) ** 2 - spec["dip"][1] * np.clip(-facing, 0, None) ** 2
        shape = [crotch + (waist - spec["band"] - crotch) * np.clip(reach, 0, 1) ** curve + np.minimum(reach, 0)
                 for crotch, curve, reach in zip(spec["crotch"], spec["curve"], ((x - gusset) / (spec["side"] - gusset) for gusset in spec["gusset"]))]
        legline = front * shape[0] + (1 - front) * shape[1]
        return np.minimum(np.minimum(waist - z, z - legline), z - floor)

    return [cutout.shell(field, skin, region, pelvis, spec["lift"], spec["relax"], material, material, ["pelvis"])]


def underwear(field, frames, skin, spec):
    chest = frames.frame("spine_03")
    n = spec["segments"]
    theta = 2 * np.pi * np.arange(n) / n
    front = np.cos(theta)
    under = chest.point(0.0)[2] + spec["bra"]["band"]
    nipple = frames.frame("breast_l").tail[2]
    cup = np.exp(-((np.degrees(np.abs(np.arctan2(np.sin(theta), front))) - spec["bra"]["cup_angle"]) / 28.0) ** 2)
    top = under + spec["bra"]["width"] + (nipple + spec["bra"]["over"] - under - spec["bra"]["width"]) * cup * (front > 0)
    top -= spec["bra"]["dip"] * np.clip(front, 0, None) ** 12
    bra_rows = [wrap(field, theta, under + (top - under) * f, spec["lift"] + spec["bra"]["puff"] * np.sin(np.pi * f), _axis_y(field, under + 0.03), spec["bra"]["tension"] * f, torso=True)
                for f in np.linspace(0, 1, spec["rows"])]
    parts = {"Breastband": [grid_part("bra", "bra", np.array(bra_rows), ["spine_02"])],
             "Panties": briefs(field, frames, skin, spec["panties"], "panties")}
    grid = np.array(bra_rows)
    for s in (1, -1):
        column = int(np.argmin(np.abs(theta - np.radians(spec["bra"]["cup_angle"] * s) % (2 * np.pi))))
        start = grid[-1, column]
        shoulder = np.array(frames.frame("clavicle_l" if s > 0 else "clavicle_r").point(0.6)) + [0.0, 0.0, 0.035]
        back = grid[0, int(np.argmin(np.abs(theta - np.radians(180 - 25 * s) % (2 * np.pi))))]
        path = sdf.push_out(field, catmull_rom([start, shoulder + [0, -0.035, 0], shoulder + [0, 0.035, 0], back], 16), spec["lift"] + 0.004)
        parts["Breastband"].append(curve_loft("bra_strap", "bra_strap", path, [0.008] * len(path), 6, ["spine_03"], up=(0.0, 0.0, 1.0), squash=0.3))
    return parts


def outfit(field, frames, head, skin, spec):
    return {**underwear(field, frames, skin, spec["underwear"]), "Top": [top(field, frames, spec["top"])],
            "Bottom": briefs(field, frames, skin, spec["bottom"], "bottom"), "Belt": belt(field, frames, spec["belt"]),
            "Skirt": skirt(field, frames, spec["skirt"]), "Mantle": mantle(field, frames, spec["mantle"]),
            "Boots": boots(field, frames, spec["boots"], "l") + boots(field, frames, spec["boots"], "r"),
            "Bracers": [bracer(field, frames, spec["bracers"], s) for s in ("l", "r")],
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
        if name in ("top", "bottom", "skirt", "belt", "boot", "bracer", "bra", "panties", "bra_strap"):
            color = c[name.replace("_strap", "")] * (0.93 + 0.07 * _noise(p, 40))[:, None]
            if name in ("top", "skirt", "bracer", "bra", "panties"):
                trim = np.clip(1 - edge / 0.09, 0, 1)[:, None]
                color = color * (1 - trim) + c["trim"] * trim
            if name == "bottom":
                cleft = (0.7 * np.clip(nrm[sel, 1], 0, 1) * np.exp(-(p[:, 0] / 0.022) ** 2))[:, None]
                color = color * (1 - cleft) + c["cleft"] * cleft
            if name == "boot":
                wraps = np.abs(((vv * 9 + uu) % 1.0) - 0.5) < 0.1
                color = np.where(wraps[:, None], c["boot"] * 1.35, color)
            out[sel] = color
        elif name == "fur":
            noise = 0.55 * _noise(p, 220) + 0.45 * _noise(p, 70)
            out[sel] = c["fur_shade"] + (c["fur"] - c["fur_shade"]) * np.clip(0.15 + 0.5 * noise + 0.6 * vv, 0, 1)[:, None]
        elif name == "wood":
            out[sel] = c["wood"] * (0.88 + 0.12 * np.sin(vv * 90 + np.sin(uu * 30) * 2))[:, None]
        else:
            out[sel] = c[name] * np.clip(0.9 + 0.12 * nrm[sel, 2:3], 0.75, 1.05)
    return np.clip(out, 0, 1)
