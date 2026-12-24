"""The tongue: the gum mesh carries one at rest, these shapes bring it over the lower lip. Millimetres, y up, z ahead."""
import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator
from scipy.sparse import coo_matrix, csr_matrix
from scipy.sparse.csgraph import breadth_first_order, dijkstra, maximum_flow

SHAPES = ["tongue", "tongueLift", "tongueFall", "tongueSide"]
AJAR = {"jaw": 0.35}
ROOT, FOLD, TIP = 40.0, 62.0, 95.5
BRIDGE, HANG = 1526.8, 31.0


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def normals(points, tris):
    found = np.zeros_like(points)
    flat = np.cross(points[tris[:, 1]] - points[tris[:, 0]], points[tris[:, 2]] - points[tris[:, 0]])
    for k in range(3):
        np.add.at(found, tris[:, k], flat)
    return found / np.linalg.norm(found, axis=1, keepdims=True).clip(1e-9)


def apart(points, tris):
    """Faces of the tongue: the cheapest cut along folds between its back and the gums."""
    flat = np.cross(points[tris[:, 1]] - points[tris[:, 0]], points[tris[:, 2]] - points[tris[:, 0]])
    flat /= np.linalg.norm(flat, axis=1, keepdims=True).clip(1e-9)
    middle = points[tris].mean(1)
    edges = np.sort(np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]), 1)
    face = np.tile(np.arange(len(tris)), 3)
    order = np.lexsort(edges.T)
    same = (edges[order][1:] == edges[order][:-1]).all(1)
    a, b = face[order][:-1][same], face[order][1:][same]
    long = np.linalg.norm(np.diff(points[edges[order][:-1][same]], axis=1)[:, 0], axis=1)
    cost = (long * (0.02 + ((1 + (flat[a] * flat[b]).sum(1)) / 2) ** 4) * 1000).astype(np.int32) + 1
    lower = middle[:, 1] < 1545
    back = lower & (flat[:, 1] > 0.3) & (middle[:, 1] > 1530) & (np.abs(middle[:, 0]) < 13) & (middle[:, 2] > 36) & (middle[:, 2] < 90)
    gums = ~lower | (np.abs(middle[:, 0]) > 21) | (middle[:, 2] > 98) | (middle[:, 2] < 36)
    source, sink, huge = len(tris), len(tris) + 1, 10**8
    back, gums = np.where(back)[0], np.where(gums)[0]
    rows, cols = np.r_[a, b, np.full(len(back), source), gums], np.r_[b, a, back, np.full(len(gums), sink)]
    flow = csr_matrix((np.r_[cost, cost, np.full(len(back) + len(gums), huge)].astype(np.int32), (rows, cols)), (len(tris) + 2,) * 2)
    left = flow - maximum_flow(flow, source, sink).flow
    left.data = (left.data > 0).astype(np.int32)
    left.eliminate_zeros()
    reached = np.zeros(len(tris) + 2, bool)
    reached[breadth_first_order(left, source, return_predecessors=False)] = True
    return reached[:-2]


def refined(points, facing, tris):
    """Splits the faces that will be seen outside the mouth: parents of every new vertex, its rounded place, new faces."""
    _, first, weld = np.unique(np.round(points, 3), axis=0, return_index=True, return_inverse=True)
    weld = weld.ravel()
    seen = apart(points[first], weld[tris]) & (points[tris][:, :, 2].min(1) > FOLD)
    corners = np.sort(np.stack([tris, np.roll(tris, -1, 1)], -1), -1)
    ties = np.sort(weld[corners], -1)
    _, tie = np.unique(ties.reshape(-1, 2), axis=0, return_inverse=True)
    tie = tie.reshape(-1, 3)
    split = (np.bincount(tie[seen].ravel(), minlength=tie.max() + 1) == 2)[tie] & seen[:, None]
    parents, spot = np.unique(corners[split], axis=0, return_inverse=True)
    fresh = np.full(tris.shape, -1)
    fresh[split] = len(points) + spot.ravel()
    faces = []
    for (a, b, c), (x, y, z) in zip(tris.tolist(), fresh.tolist()):
        ring = [v for v in (a, x, b, y, c, z) if v >= 0]
        if min(x, y, z) >= 0:
            faces += [(a, x, z), (x, b, y), (z, y, c), (x, y, z)]
        else:
            start = next((i for i, v in enumerate(ring) if v >= len(points)), 0)
            ring = ring[start:] + ring[:start]
            faces += [(ring[0], ring[i], ring[i + 1]) for i in range(1, len(ring) - 1)]
    half = points[parents].mean(1)
    lean = ((points[parents] - half[:, None]) * facing[parents]).sum(-1, keepdims=True) * facing[parents]
    return parents, half + 0.75 * lean.mean(1), np.array(faces)


def tongue(points, tris, moves):
    """Deltas and normal turns of every shape for the gum mesh, and how far along the tongue each vertex sits."""
    _, first, weld = np.unique(np.round(points, 3), axis=0, return_index=True, return_inverse=True)
    weld = weld.ravel()
    rest, tris = points[first], weld[tris]
    ajar = rest + sum(moves[name][first] * share for name, share in AJAR.items())
    own = apart(rest, tris)
    mine = np.zeros(len(rest), bool)
    mine[tris[own]] = True
    edge = np.zeros(len(rest), bool)
    edge[tris[~own]] = True
    x, z = ajar[:, 0], rest[:, 2]
    s = ((z - ROOT) / (TIP - ROOT)).clip(0, 1)

    slices = np.linspace(ROOT, TIP, 24)
    core = np.array([[ajar[near, 1].min(), ajar[near, 1].max(), ajar[near, 2].mean()] for at in slices for near in [mine & (np.abs(z - at) < 2.5) & (np.abs(x) < 7)]])
    along = (slices - ROOT) / (TIP - ROOT)
    under = np.where(slices < FOLD, core[:, 1] - 13, core[:, 0])
    middle = PchipInterpolator(along, (under + core[:, 1]) / 2)
    depth = PchipInterpolator(along, core[:, 2])

    def swept(knots, wide, thick, cup):
        spots = np.array(knots)
        run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(spots, axis=0), axis=1))]
        line = CubicSpline(run / run[-1], spots)
        share = PchipInterpolator([0, 0.25, 0.55, 1], [0, 0.20, 0.52, 1])(s)
        centre, ahead = line(share), line(share, 1)
        ahead /= np.linalg.norm(ahead, axis=1, keepdims=True)
        across = x * PchipInterpolator(*wide)(s)
        up = (ajar[:, 1] - middle(s)) * PchipInterpolator(*thick)(s) + cup * (across / 13) ** 2 * smooth(s, 0.4, 0.6) * smooth(s, 1.0, 0.8)
        return np.stack([across, centre[:, 1] + up * ahead[:, 0], centre[:, 0] - up * ahead[:, 1]], 1)

    wide, thick = ([0, 0.35, 0.6, 0.8, 1], [1, 0.86, 0.74, 0.92, 1.08]), ([0, 0.35, 0.6, 0.8, 1], [1, 0.62, 0.44, 0.44, 0.52])
    base = [[depth(0), middle(0)], [64, 1525.0], [86, BRIDGE - 0.4]]
    out = swept(base + [[103, BRIDGE], [112, BRIDGE - 0.8], [124, BRIDGE - 2.5]], wide, thick, 1.4)
    fallen = swept(base + [[103, BRIDGE - 0.1], [110.0, BRIDGE - 3.4], [114.0, BRIDGE - 11], [115.0, BRIDGE - HANG]], wide, thick, 1.0)

    free = np.where(mine, 1.0, 0.0)
    steps = np.concatenate([tris[own][:, [0, 1]], tris[own][:, [1, 2]], tris[own][:, [2, 0]]])
    graph = coo_matrix((np.linalg.norm(rest[steps[:, 0]] - rest[steps[:, 1]], axis=1), steps.T), (len(rest),) * 2).tocsr()
    held = dijkstra(graph, False, np.where(mine & edge)[0], min_only=True)
    free *= smooth(np.where(np.isfinite(held), held, 0), 0, 9) * smooth(s, 0.05, 0.35)

    lifted = np.zeros_like(rest)
    lifted[:, 1] = 6.0 * smooth(s, 0.25, 0.85) * free
    side = np.zeros_like(rest)
    side[:, 0] = 13.0 * smooth(s, 0.58, 1.35) * free / smooth(1.0, 0.58, 1.35)
    deltas = {"tongue": (out - ajar) * free[:, None], "tongueLift": lifted, "tongueFall": (fallen - out) * free[:, None], "tongueSide": side}
    facing = {"tongue": (ajar, "tongue"), "tongueLift": (ajar, "tongueLift"), "tongueFall": (ajar + deltas["tongue"], "tongueFall"), "tongueSide": (ajar + deltas["tongue"], "tongueSide")}
    turns = {name: normals(start + deltas[own_], tris) - normals(start, tris) for name, (start, own_) in facing.items()}
    still = np.abs(np.stack(list(deltas.values()))).max((0, 2)) == 0
    for turn in turns.values():
        turn[still] = 0
    return {name: d[weld] for name, d in deltas.items()}, {name: t[weld] for name, t in turns.items()}, np.where(mine, 0.02 + 0.98 * s * free, 0)[weld]
