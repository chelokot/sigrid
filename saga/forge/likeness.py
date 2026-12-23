import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import scipy.sparse as sparse
from scipy.interpolate import CubicSpline
from scipy.ndimage import gaussian_filter1d, maximum_filter1d
from scipy.optimize import least_squares
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from saga.forge import face, figure

MODES, SKIN, WIDE, TALL = 60, 11248, 1.12, 1.085
TUCK = np.array([0.835, 1, 1])
EARS = (4, 5)
POSE = {"mouthSmile": 0.14, "cheekSquint": 0.12, "browDown": 0.30}
both = lambda name: {f"{name}_L": 1.0, f"{name}_R": 1.0}
EXPRESSIONS = {"smileL": {"mouthSmile_L": 1.0}, "smileR": {"mouthSmile_R": 1.0}, "cheek": both("cheekSquint"), "browInner": both("browInnerUp"),
               "browOuterL": {"browOuterUp_L": 1.0}, "browOuterR": {"browOuterUp_R": 1.0}, "browDownL": {"browDown_L": 1.0}, "browDownR": {"browDown_R": 1.0}, "sneer": both("noseSneer"), "jaw": {"jawOpen": 1.0},
               "press": both("mouthPress"), "pucker": {"mouthPucker": 1.0}, "funnel": {"mouthFunnel": 1.0}, "stretch": both("mouthStretch"), "frown": both("mouthFrown"), "dimple": both("mouthDimple"),
               "upperUp": both("mouthUpperUp"), "lowerDown": both("mouthLowerDown"), "roll": {"mouthRollLower": 1.0}, "rollUp": {"mouthRollUpper": 1.0}, "shrug": {"mouthShrugUpper": 1.0}, "chin": {"mouthShrugLower": 1.0}, "shift": {"mouthRight": 1.0}, "puff": both("cheekPuff"), "close": {"mouthClose": 1.0}}
LIFTED = 2.2
CHIN = [("push", (0, -17.5, -93), (19.5, 17.5, 10.7), (0, 1.9, 3.4)), ("scale", (0, -15.5, -93), (19.5, 17.5, 10.7), (0.92, 1, 1)), ("push", (16.5, -15.5, -78), (8, 10, 8), (0, -1.3, 0))]
CREASE = {"smileL": 30, "smileR": 30, "cheek": 30, "sneer": 30, "upperUp": 30}
SOCKET, GUM, TEETH = (11248, 13294), (14062, 17039), (17039, 21451)
LOOK = dict(width=0.212, height=0.345, tilt=0.27, nose=0.134, tip=0.108, lift=0.108, mouth=0.350, upper=0.050, lower=0.061, jaw=0.696, chin=0.330, low=0.258, lip=0.068, middle=0.305, brow=0.190, corners=0.004)
MARKS = np.array([1225, 1888, 1052, 367, 1719, 1722, 2199, 1447, 966, 3661, 4390, 3927, 3924, 2608, 3272, 4088, 3443, 268, 493, 1914, 2044, 1401, 3615, 4240, 4114, 2734, 2509, 978, 4527, 4942, 4857, 1140, 2075, 1147, 4269, 3360,
                  1507, 1542, 1537, 1528, 1518, 1511, 3742, 3751, 3756, 3721, 3725, 3732, 5708, 5695, 2081, 0, 4275, 6200, 6213, 6346, 6461, 5518, 5957, 5841, 5702, 5711, 5533, 6216, 6207, 6470, 5517, 5966])


def corners(path):
    return np.array([line.split()[1:4] for line in path.open() if line.startswith("v ")], float)


def kit(folder):
    neutral = corners(folder / "generic_neutral_mesh.obj")
    faces = [[int(t.split("/")[0]) - 1 for t in line.split()[1:]] for line in (folder / "generic_neutral_mesh.obj").open() if line.startswith("f ")]
    tris = np.array([[f[0], f[i], f[i + 1]] for f in faces for i in range(1, len(f) - 1)])
    with ThreadPoolExecutor(8) as pool:
        modes = np.array(list(pool.map(lambda i: corners(folder / f"identity{i:03d}.obj") - neutral, range(MODES))))
        files = sorted({file for recipe in (*EXPRESSIONS.values(), *map(both, POSE)) for file in recipe})
        deltas = dict(zip(files, pool.map(lambda file: corners(folder / f"{file}.obj") - neutral, files)))
    mixed = lambda recipe: sum(share * deltas[file] for file, share in recipe.items())
    return neutral, tris, modes, {name: mixed(recipe) for name, recipe in EXPRESSIONS.items()}, sum(share * mixed(both(name)) for name, share in POSE.items())


def measure(p):
    apart = lambda a, b: np.linalg.norm(p[a] - p[b])
    middle = lambda *k: p[list(k)].mean(0)
    face_width = apart(1, 15)
    eyes = (middle(*range(36, 42)) + middle(*range(42, 48)))[1] / 2
    opened = np.linalg.norm(middle(37, 38) - middle(40, 41)) + np.linalg.norm(middle(43, 44) - middle(46, 47))
    slits = apart(36, 39) + apart(42, 45)
    return dict(width=slits / 2 / face_width, height=opened / slits, tilt=np.degrees(np.arctan2(p[45, 1] - p[42, 1], p[45, 0] - p[42, 0])) / 20, nose=apart(31, 35) / face_width, tip=(p[30, 2] - p[33, 2]) / face_width,
                lift=(p[30, 1] - p[33, 1]) / face_width, mouth=apart(48, 54) / face_width, upper=(p[51, 1] - p[62, 1]) / face_width, lower=(p[66, 1] - p[57, 1]) / face_width, jaw=apart(4, 12) / face_width,
                chin=apart(6, 10) / face_width, low=(p[62, 1] - p[8, 1]) / face_width, lip=(p[33, 1] - p[51, 1]) / face_width, middle=(eyes - p[33, 1]) / face_width, brow=((p[19, 1] + p[24, 1]) / 2 - eyes) / face_width,
                corners=((p[48, 1] + p[54, 1]) / 2 - p[62, 1]) / face_width)


def person(neutral, modes):
    start = np.eye(MODES)[0] * 2.2
    prior = np.full(MODES, 0.2)
    prior[0] = 0.5
    marks, moves = neutral[MARKS], modes[:, MARKS]

    def misfit(w):
        found = measure(marks + np.tensordot(w, moves, 1))
        return np.concatenate([[(found[k] - LOOK[k]) * 100 for k in LOOK], prior * (w - start)])
    return neutral + np.tensordot(least_squares(misfit, start).x, modes, 1)


def ball(points):
    x = np.linalg.lstsq(np.column_stack([2 * points, np.ones(len(points))]), (points ** 2).sum(1), rcond=None)[0]
    return x[:3]


def normals(p, tris):
    n = np.zeros_like(p)
    area = np.cross(p[tris[:, 1]] - p[tris[:, 0]], p[tris[:, 2]] - p[tris[:, 0]])
    for k in range(3):
        np.add.at(n, tris[:, k], area)
    return figure.unit(n)


def opening(cloud, eye, radius, side):
    near = cloud[(np.linalg.norm(cloud - eye * [side, 1, 1], axis=1) < radius * 1.35) & (cloud[:, 1] < radius * 0.35)]
    d, r, lift, turn, grid, top, low, span = figure.lid_edges(near, eye, radius, side)
    tree, found = cKDTree(np.column_stack([turn, lift])), []
    for edge in (top, low):
        for at, height in zip(grid, edge):
            if span[0] <= at <= span[1]:
                hits = tree.query([at, height], k=12)[1]
                found.append(near[hits[np.argsort(np.abs(lift[hits] - height))[:4]]].mean(0))
    return np.array(found)


def dense(p, tris, per=7):
    n = normals(p, tris)
    grid = np.array([(i, j, per - i - j) for i in range(per + 1) for j in range(per + 1 - i)]) / per
    corner, normal = p[tris], n[tris]
    flat = np.einsum("gk,tkc->tgc", grid, corner)
    lift = flat[:, :, None] - np.einsum("tgkc,tkc->tgk", flat[:, :, None] - corner[:, None], normal)[..., None] * normal[:, None]
    round_ = np.einsum("gk,tgkc->tgc", grid, lift)
    return (0.3 * flat + 0.7 * round_).reshape(-1, 3), figure.unit(np.einsum("gk,tkc->tgc", grid, normal)).reshape(-1, 3), np.repeat(np.arange(len(tris)), len(grid)), np.tile(grid, (len(tris), 1))


def around(q, centre):
    d = q - centre
    return np.degrees(np.arctan2(d[:, 2], np.where(np.abs(d[:, 0]) > 1e-9, d[:, 0], 1e-9)))


def loop(points, centre):
    turn = around(points, centre)
    order = np.argsort(turn)
    turn, points = turn[order], points[order]
    return lambda at: np.stack([np.interp(at, turn, points[:, k], period=360) for k in range(3)], 1)


def crowned(points, tris, teeth, hard, crown=11.0):
    points = points.copy()
    sides = np.concatenate([tris[:, :2], tris[:, 1:]])
    _, tooth = connected_components(sparse.coo_matrix((np.ones(len(sides)), sides.T), (len(points),) * 2), False)
    middles = {t: points[tooth == t].mean(0) for t in np.unique(tooth[teeth]) if (tooth == t).sum() > 8}
    for upper in (True, False):
        row = sorted((t for t, m in middles.items() if (m[2] > -58) == upper), key=lambda t: np.arctan2(middles[t][0], 30 - middles[t][1]))
        for i, t in enumerate(row):
            along = middles[row[min(i + 1, len(row) - 1)]] - middles[row[max(i - 1, 0)]]
            along = np.array([along[0], along[1], 0]) / np.hypot(*along[:2])
            one = np.flatnonzero(tooth == t)
            aside = (points[one] - middles[t]) @ along
            height = points[one, 2].max() - points[one, 2] if not upper else points[one, 2] - points[one, 2].min()
            levels = np.arange(0.5, crown + 4, 0.75)
            half = np.array([np.abs(aside[np.abs(height - h) < 1.6]).max(initial=0.1) for h in levels])
            widest = half[levels < crown].max()
            wider = np.interp(height, levels, np.clip(widest / half, 1, 1.9)) - 1
            points[one] += np.outer(aside * wider * face.smooth(1.0, 3.0, height) * face.smooth(crown + 3, crown - 1, height), along)
    raised = np.array([points[tooth == t, 2].mean() > -58 for t in range(tooth.max() + 1)])[tooth] & hard
    points[raised, 2] += LIFTED
    return points


def main(source, folder, out):
    base = figure.Base(source, 2)
    old = (base.points - face.EYE) * 1000
    neutral, tris, modes, shapes, pose = kit(Path(folder))
    skin = tris[(tris < SKIN).all(1)]
    plain = person(neutral, modes) + pose
    floor = plain[21451:22221, 1].mean() - 1.1
    longer = lambda p: p + np.minimum(p[:, 1:2] - floor, 0) * [0, TALL - 1, 0]
    likeness = longer(plain)
    shapes = {name: longer(plain + delta) - likeness for name, delta in shapes.items()}
    turned = lambda v: np.column_stack([v[:, 0], -v[:, 2], v[:, 1]]) * 10
    eye = ball(turned(likeness[21451:22221]))
    centring = np.array([0, eye[1], eye[2]])
    target = turned(likeness) - centring
    eye = eye - [0, eye[1], eye[2]]
    q = face.sculpt(old, face.NECK)
    head = np.flatnonzero(q[:, 2] > -190)
    inverse = np.full(len(q), -1)
    inverse[head] = np.arange(len(head))
    faces = inverse[base.tris]
    faces = faces[(faces >= 0).all(1)]
    s = q[head]
    edges = inverse[base.edges]
    edges = edges[(edges >= 0).all(1)]
    size = len(head)
    link = sparse.csr_matrix((np.ones(len(edges)), edges.T), (size, size))
    link.data[:] = 1
    bend = sparse.eye(size) - sparse.diags(1 / np.asarray(link.sum(1)).ravel()) @ link
    stiff = (bend.T @ bend).tocsc()
    cloud, facing, owner, share = dense(target[:SKIN], skin)
    slit = {side: opening(cloud, eye, 14.4, side) for side in (1.0, -1.0)}
    tree = cKDTree(cloud)
    pins, goals = [], []
    for side in (1.0, -1.0):
        d, r, lift, turn, grid, top, low, span = figure.lid_edges(s, face.EYEBALL, face.RADIUS, side)
        near = np.flatnonzero((r < face.RADIUS * 1.12) & (d[:, 1] < face.RADIUS * 0.35) & (turn > span[0]) & (turn < span[1]))
        high, deep = np.interp(turn[near], grid, top), np.interp(turn[near], grid, low)
        edge = []
        for line in (high, deep):
            off, cell = np.abs(lift[near] - line), np.floor(turn[near] / 2.5).astype(int)
            order = np.lexsort((off, cell))
            edge.append(near[order[np.unique(cell[order], return_index=True)[1]]])
        edge = np.unique(np.concatenate(edge))
        pins.append(edge)
        middle = s[edge].mean(0)
        there = slit[side].mean(0)
        slim = (np.ptp(slit[side][:, 0]) / np.ptp(slit[side][:, 2])) / (np.ptp(s[edge][:, 0]) / np.ptp(s[edge][:, 2]))
        unround = np.column_stack([s[edge][:, 0], s[edge][:, 1], middle[2] + (s[edge][:, 2] - middle[2]) / slim])
        goals.append(loop(slit[side], there)(around(unround, middle)))
        print("rim", side, len(edge), "slim", round(float(slim), 2), "span", np.ptp(s[edge], axis=0).round(1), "->", np.ptp(slit[side], axis=0).round(1))
    x, front = np.abs(s[:, 0]), s[:, 1] < -14
    marks = target[MARKS]
    way = normals(s, faces)
    seam = np.interp(np.arange(24), [0, 25.4], [-67.4, -66.8])
    for facing_down, line in ((True, marks[[60, 61, 62, 63, 64]]), (False, marks[[60, 67, 66, 65, 64]])):
        for at in range(-23, 24):
            strip = (np.abs(s[:, 0] - at) < 0.7) & (np.abs(s[:, 2] - seam[abs(at)]) < 1.3) & (s[:, 1] < -8)
            lip = np.flatnonzero(strip & ((way[:, 2] < -0.35) if facing_down else (way[:, 2] > 0.35)))
            if len(lip):
                chosen = lip[np.argsort(s[lip, 1])[:3]]
                reach = s[chosen, 0] / 25.4 * line[-1, 0]
                pins.append(chosen)
                goals.append(np.stack([reach, np.interp(reach, line[:, 0], line[:, 1]), np.interp(reach, line[:, 0], line[:, 2])], 1))
    for side, mark in ((1.0, marks[54]), (-1.0, marks[48])):
        pins.append(np.argmin(np.linalg.norm(s - [side * 25.4, -8.6, -66.8], axis=1))[None])
        goals.append(mark[None])
    tip = np.flatnonzero((x < 6) & (np.abs(s[:, 2] + 31) < 5) & front)
    nose = tip[np.argmin(s[tip, 1])]
    pins.append(np.array([nose]))
    goals.append(marks[[30]])
    pins, goals = np.concatenate(pins), np.concatenate(goals)
    hard = np.zeros(size)
    np.add.at(hard, pins, 1.0)
    pull = np.zeros((size, 3))
    np.add.at(pull, pins, goals)
    pull /= np.maximum(hard, 1)[:, None]
    eyed = np.minimum(*[np.linalg.norm(s - face.EYEBALL * [side, 1, 1], axis=1) for side in (1, -1)])
    socket = (eyed < face.RADIUS * 1.5) & (np.einsum("ic,ic->i", way, s - np.where(s[:, :1] > 0, 1, -1) ** np.array([1, 0, 0]) * face.EYEBALL) < 0)
    tender = (eyed < face.RADIUS * 2.0) | ((np.linalg.norm((s - [0, -28, -68]) / [30, 14, 9], axis=1) < 1))
    throat = s[:, 2] - 0.42 * np.clip(s[:, 1], -30, 60)
    ears = base.member(EARS)[head] | ((np.abs(s[:, 0]) > 62) & (s[:, 1] > 45) & (s[:, 2] < 15) & (s[:, 2] > -65))
    inside = base.member([7])[head] & ~base.member([8])[head]
    fixed = face.smooth(-135, -185, s[:, 2])
    moved, sane = np.zeros((size, 3)), np.ones(size)
    span = np.linalg.norm(s[edges[:, 0]] - s[edges[:, 1]], axis=1)
    average = sparse.diags(1 / np.asarray(link.sum(1)).ravel()) @ link
    for k, (alpha, reach, trust) in enumerate([(3000, 30, 0.02), (800, 20, 0.05), (200, 14, 0.2), (60, 9, 0.5), (20, 6, 1), (8, 4, 1), (4, 3, 1), (4, 3, 1), (4, 3, 1), (2.5, 2.5, 1)]):
        now = s + moved
        n = normals(now, faces)
        if k > 4:
            ratio = np.linalg.norm(now[edges[:, 0]] - now[edges[:, 1]], axis=1) / span
            torn = np.bincount(edges[:, 0], (ratio > 2.6) | (ratio < 0.25), size) > 0
            crooked = np.einsum("ic,ic->i", n, average @ average @ average @ n) < 0.72
            wrong = ~tender * (torn | (crooked & (np.einsum("ic,ic->i", way, average @ average @ average @ way) > 0.86))).astype(float)
            for _ in range(4):
                wrong = np.maximum(wrong, average @ wrong > 0.12)
            sane = np.minimum(sane, 1 - wrong)
            hard = hard * sane
            print("  mended", int(wrong.sum()))
        away, nearest = tree.query(now, k=6, workers=8)
        agree = np.einsum("ic,ikc->ik", n, facing[nearest]) > 0.55
        cost = np.where(agree, away, 1e9)
        best = cost.argmin(1)
        found = nearest[np.arange(size), best]
        weight = trust * (cost.min(1) < reach) * ~ears * ~inside * face.smooth(-122, -113, throat) * sane * ~socket * (hard == 0)
        offset = cloud[found] - now
        along = np.einsum("ic,ic->i", offset, facing[found])[:, None] * facing[found]
        goal = now + np.where((k < 5), offset, along * 0.8 + offset * 0.2)
        w = weight + hard * 6 + fixed ** 2 * 20
        rhs = weight[:, None] * (goal - s) + hard[:, None] * 6 * (pull - s)
        solve = splu((stiff * alpha + sparse.diags(w + 1e-6)).tocsc())
        moved = np.column_stack([solve.solve(rhs[:, c]) for c in range(3)])
        error = np.abs(np.einsum("ic,ic->i", cloud[tree.query(s + moved, workers=8)[1]] - s - moved, facing[tree.query(s + moved, workers=8)[1]]))
        print(k, "gap mm median", np.median(error[weight > 0]).round(3), "p99", np.percentile(error[weight > 0], 99).round(2), "rim", np.linalg.norm((s + moved)[pins] - goals, axis=1).mean().round(2))
    held = np.where(throat > -113, 1.0, 0) + fixed ** 2
    calm = splu((stiff * 4000 + sparse.diags(held + 1e-6)).tocsc())
    moved = moved + (np.column_stack([calm.solve(held * moved[:, c]) for c in range(3)]) - moved) * face.smooth(-110, -121, throat)[:, None]
    result = q.copy()
    result[head] += moved
    rested = result[head]
    for _ in range(90):
        rested = average @ rested
    tired = np.exp(-0.5 * (((s * np.where(s[:, :1] > 0, 1, -1) ** np.array([1, 0, 0]) - [30, -10, -15.5]) / [13, 14, 3.6]) ** 2).sum(1)) * face.smooth(face.RADIUS * 1.12, face.RADIUS * 1.3, eyed)
    result[head] += (rested - result[head]) * 0.9 * tired[:, None]
    level = result[head]
    for _ in range(60):
        level = average @ level
    under = np.exp(-0.5 * ((s[:, 2] - 0.18 * np.clip(s[:, 1], -30, 60) + 115) / 6.5) ** 2) * face.smooth(0.35, -0.25, way[:, 2]) * face.smooth(-24, -12, s[:, 1])
    result[head] += (level - result[head]) * 0.9 * under[:, None]
    level = result[head]
    for _ in range(70):
        level = average @ level
    pinch = np.exp(-(np.minimum(*[np.linalg.norm((result[head] - marks[k] * TUCK - [np.sign(marks[k, 0]) * 1.2, 0, -2.6]) / [1.15, 1.6, 1], axis=1) for k in (48, 54)]) / 4.4) ** 4)
    result[head] += (level - result[head]) * 0.96 * pinch[:, None]
    edge = inverse[base.edges[inside[np.maximum(inverse[base.edges[:, 0]], 0)] != inside[np.maximum(inverse[base.edges[:, 1]], 0)]]]
    rim_all = np.unique(edge[(edge >= 0).all(1)])
    rim = rim_all
    rim = rim[~inside[rim] & (np.abs(old[head][rim, 0]) < 21.8) & (old[head][rim, 1] < -14) & (old[head][rim, 2] < -60)]
    across = np.linspace(-21, 21, 43)
    slit_at = np.array([np.median(old[head][rim][np.abs(old[head][rim, 0] - x) < 1.2, 2]) for x in across])
    above = old[head][:, 2] - np.interp(old[head][:, 0], across, slit_at)
    lip = ~inside & (np.abs(old[head][:, 0]) < 26) & (old[head][:, 1] < -13) & (np.abs(above) < 5)
    lip[rim] = False
    lip[np.unique(edges[np.isin(edges, rim).any(1)])] = False
    for _ in range(3):
        fit = result[head]
        bound = lambda chosen, share: np.array([np.percentile(fit[chosen & (np.abs(fit[:, 0] - x) < 0.7), 2], share) for x in across])
        part = bound(lip & (above > 0.02), 1) - bound(lip & (above < -0.02), 99)
        lift = np.interp(fit[:, 0], across, gaussian_filter1d(maximum_filter1d(np.maximum(part, 0), 5), 1.2), 0, 0)
        result[head, 2] += lift * (above <= 0) * face.smooth(-7, -1, above) * (np.abs(above) < 8) * (old[head][:, 1] < -5) * face.smooth(22.5, 19.5, np.abs(fit[:, 0]))
    print("lips apart mm", part.round(2)[::3])
    for corner_ in (marks[48], marks[54]):
        fit = result[head]
        spot = corner_ * TUCK - [0, 0, 2.2]
        flat = np.linalg.norm((fit[:, [0, 2]] - spot[[0, 2]]) / [1.7, 2.3], axis=1)
        crease = (flat < 1) & (fit[:, 1] < spot[1] + 7) & (inside | np.isin(np.arange(size), rim_all))
        front = np.flatnonzero(~inside & ~np.isin(np.arange(size), rim_all) & (flat < 2.2) & (fit[:, 1] < spot[1] + 3))
        away, near = cKDTree(fit[front][:, [0, 2]]).query(fit[crease][:, [0, 2]], k=8)
        share_ = 1 / (away + 0.15) ** 2
        result[head[crease], 1] = (fit[front][near][..., 1] * share_).sum(1) / share_.sum(1) + 0.12
        print("crease", crease.sum(), len(front))
    for side in (1, -1):
        result = face.scale(result, eye * [side, 1, 1], (15, 26, 13), (WIDE, WIDE, WIDE))
    contour = np.concatenate([np.linspace(marks[a], marks[b], 8) for a, b in zip(range(48, 60), [*range(49, 60), 48])])
    plain = face.smooth(3.5, 12, cKDTree(contour).query(result[head])[0]) * face.smooth(face.RADIUS * 1.25, face.RADIUS * 1.7, eyed) * face.smooth(7, 16, cKDTree(marks[29:36]).query(result[head])[0]) * ~ears
    calmed = result[head]
    for _ in range(40):
        calmed = average @ calmed
    result[head] += (calmed - result[head]) * 0.85 * plain[:, None]
    final = result[head]
    n = normals(final, faces)
    away, nearest = tree.query(final, k=6, workers=8)
    cost = np.where(np.einsum("ic,ikc->ik", n, facing[nearest]) > 0.3, away, 1e9)
    drop = np.linalg.norm(np.einsum("ik,ikc->ic", share, turned(shapes["jaw"])[:SKIN][skin[owner]]), axis=1)
    lipped = (np.abs(old[head][:, 0]) < 23) & (old[head][:, 1] < -12) & (np.abs(above) < 5)
    strange = lipped[:, None] & np.where(above[:, None] > 0, drop[nearest] > 12, drop[nearest] < 20)
    print("lip matches refused", int((strange & (cost < 1.5)).any(1).sum()))
    cost[strange] = 1e9
    known = (cost.min(1) < 1.5) & ~inside & ~ears & (s[:, 2] > -125)
    found = nearest[np.arange(size), cost.argmin(1)]
    flow = {}
    corner = np.exp(-(np.minimum(*[np.linalg.norm(final - marks[k], axis=1) for k in (48, 54)]) / 7.0) ** 2)[:, None]
    free = splu((stiff * 0.05 + sparse.diags(np.where(known, 1.0, 1e-5) + np.where(s[:, 2] < -135, 10.0, 0))).tocsc())
    for name, delta in shapes.items():
        value = np.einsum("ik,ikc->ic", share[found], turned(delta)[:SKIN][skin[owner[found]]]) * known[:, None]
        whole = np.zeros_like(q)
        whole[head] = np.column_stack([free.solve(value[:, c]) for c in range(3)])
        level = whole[head]
        for _ in range(60):
            level = average @ level
        whole[head] += (level - whole[head]) * corner
        level = whole[head]
        for _ in range(CREASE.get(name, 140)):
            level = average @ level
        whole[head] += (level - whole[head]) * 0.92 * plain[:, None]
        flow[name] = whole.astype(np.float32)
    for side in (1, -1):
        inner = head[socket & (side * s[:, 0] > 0)]
        d = result[inner] - eye * [side, 1, 1]
        size_ = np.linalg.norm(d, axis=1, keepdims=True)
        result[inner] -= d * np.maximum(0, 1 - 12.6 * WIDE / size_)
    unburied = result.copy()
    bearings = np.column_stack([old[head], normals(old[head], faces) * 6])
    flawed = np.flatnonzero(s[:, 0] < 0.8)
    sound = np.flatnonzero(s[:, 0] > -0.4)
    distant, twin = cKDTree(bearings[sound]).query(bearings[flawed] * [-1, 1, 1, -1, 1, 1], k=4)
    portion = 1 / (distant + 0.02) ** 2
    portion /= portion.sum(1, keepdims=True)
    crossing = face.smooth(0.8, -0.8, s[flawed, 0])[:, None] * (~ears[flawed])[:, None]
    mirrored = lambda field: np.einsum("ik,ikc->ic", portion, field[head[sound[twin]]]) * [-1, 1, 1]
    for shaped in (result, unburied):
        shift = shaped - old
        shaped[head[flawed]] += (mirrored(shift) - shift[head[flawed]]) * crossing
    partner = lambda name: name[:-1] + {"L": "R", "R": "L"}[name[-1]] if name[-1] in "LR" else name
    other = {name: mirrored(flow[partner(name)]) for name in flow if name != "shift"}
    for name, whole in other.items():
        flow[name][head[flawed]] += ((whole - flow[name][head[flawed]]) * crossing).astype(np.float32)
    outward = normals(result[head], faces)
    for side in (1, -1):
        d = (result[head] - eye * [side, 1, 1]) * [side, 1, 1]
        size_ = np.linalg.norm(d, axis=1)
        lining = np.einsum("ic,ic->i", outward * [side, 1, 1], d) / size_
        buried = np.flatnonzero((size_ < 17.2 * WIDE) & (d[:, 1] < 4) & (lining < -0.15))
        rim_ = cKDTree(slit[float(side)] * WIDE + eye * [side, 1, 1] * (1 - WIDE)).query(result[head[buried]])[0]
        buried = buried[rim_ > 1.6]
        result[head[buried]] -= (d[buried] * [side, 1, 1]) * np.maximum(0, 1 - 12.6 * WIDE / size_[buried])[:, None]
        print("buried", side, len(buried))
    lids = np.concatenate([slit[1.0], slit[-1.0] * [-1, 1, 1]])
    gap = np.linalg.norm(lids - eye, axis=1)
    radius = (np.percentile(gap, 12) - 0.35) * WIDE
    print("eye", eye.round(2), "radius", radius.round(2), "rim distance", np.percentile(gap, [0, 25, 50, 100]).round(2))
    levels = {}
    fine = cKDTree(old)
    for level in (0, 1):
        rough = (figure.Base(source, level).points - face.EYE) * 1000
        near = fine.query(rough)[1]
        levels[f"points{level}"] = (rough + unburied[near] - old[near]).astype(np.float32)
    result, levels = face.sculpt(result, CHIN), {name: face.sculpt(points, CHIN).astype(np.float32) for name, points in levels.items()}
    outline = marks[[*range(48, 60), 48]].copy()
    outline[[0, 6, 12]] = outline[[0, 6, 12]] * (TUCK + [0.02, 0, 0]) - [0, 0, 1.2]
    ring = CubicSpline(np.arange(13), outline[:, [0, 2]], bc_type="periodic")(np.linspace(0, 12, 361))
    apart, close = cKDTree(ring).query(result[:, [0, 2]])
    towards = np.roll(ring[:-1], -1, 0) - np.roll(ring[:-1], 1, 0)
    offset = result[:, [0, 2]] - ring[close]
    sign = np.sign(towards[close % 360, 0] * offset[:, 1] - towards[close % 360, 1] * offset[:, 0])
    centre = np.array([0, -66.0]) - ring[0]
    sign *= np.sign(towards[0, 0] * centre[1] - towards[0, 1] * centre[0])
    red = np.clip(0.5 + sign * apart / 8, 0, 1) * (result[:, 1] < -10) * (np.abs(result[:, 0]) < 30)
    part = np.concatenate([np.arange(*span) for span in (SOCKET, GUM, TEETH)])
    place = np.full(len(neutral), -1)
    place[part] = np.arange(len(part))
    pieces = place[tris]
    pieces, kind = pieces[(pieces >= 0).all(1)], np.repeat([1, 2, 3], [b - a for a, b in (SOCKET, GUM, TEETH)])
    mouth = dict(mouth_points=crowned(turned(likeness)[part] - centring, pieces, kind == 3, kind > 1).astype(np.float32), mouth_tris=pieces, mouth_kind=kind,
                 **{"mouth_shape_" + name: turned(delta)[part].astype(np.float32) for name, delta in shapes.items()})
    np.savez(out, lips=red.astype(np.float32), ears=base.member(EARS), points2=result.astype(np.float32), **levels, eye=eye, radius=radius, marks=marks, brow=np.array([marks[[22, 23, 24, 25, 26]]]), **{"shape_" + k: v for k, v in flow.items()}, **mouth)


main(*sys.argv[1:])
