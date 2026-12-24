import json
import numpy as np
from scipy.spatial import cKDTree
from gnmfit import z, names, idx

A = '../assets/'
MIDDLE = {'jaw', 'close', 'shift'}
DRIVEN = {'blink'}
FAR, SOFT, LID = 0.004, 0.004, 0.0007

man, raw = json.load(open(A + 'sigrid.json')), np.memmap(A + 'sigrid.bin', np.uint8)
TYPES = {'float32': np.float32, 'uint16': np.uint16, 'uint8': np.uint8, 'uint32': np.uint32}


def array(name):
    entry = man['arrays'][name]
    kind = TYPES[entry['type']]
    size = int(np.prod(entry['shape'])) * np.dtype(kind).itemsize
    return np.frombuffer(raw[entry['offset']:entry['offset'] + size].tobytes(), kind).reshape(entry['shape'])


def group(name):
    return z['vertex_groups'][[str(n) for n in z['vertex_group_names']].index(name)] > .5


def normals(points):
    found, tri = np.zeros_like(points), z['triangles']
    flat = np.cross(points[tri[:, 1]] - points[tri[:, 0]], points[tri[:, 2]] - points[tri[:, 0]])
    for k in range(3):
        np.add.at(found, tri[:, k], flat)
    return found / np.linalg.norm(found, axis=1, keepdims=True).clip(1e-12)


skin, facing = array('skin.position').astype(float), array('skin.normal').astype(float)
moves = array('skin.morph').view(np.float16).reshape(2 * len(man['shapes']), -1, 4)[0::2, :len(skin), :3].astype(float)
face = np.where((skin[:, 1] > 1.47) & (skin[:, 2] > -.02) & (array('skin.scalp')[:, 0] > -.5))[0]
tree = cKDTree(skin[face])
base, traits = z['template_vertex_positions'].astype(float), z['vertex_identity_basis'].astype(float)
shell = np.where(group('hockey_mask') & group('skin') & ~group('mouth_sock') & ~group('eye_sockets'))[0]
shift = np.array(man['eyes'])[:, :3].mean(0) - z['template_joint_positions'][2:4].mean(0)
person = np.zeros(len(traits))
for step in range(26):
    head = base + np.einsum('k,kvc->vc', person, traits) + shift
    away, near = tree.query(head[shell], k=12)
    away = np.where(np.einsum('vkc,vc->vk', facing[face][near], normals(head)[shell]) > .5, away, 9.)
    pick = away.argmin(1)
    away, near = away[np.arange(len(shell)), pick], face[near[np.arange(len(shell)), pick]]
    good = away < (.02 if step < 8 else .008)
    if step == 25:
        break
    gap = (skin[near] - head[shell])[good]
    trust = np.repeat(1 / (1 + (np.linalg.norm(gap, axis=1) / .002) ** 2), 3)
    ways = np.concatenate([traits[:, shell[good]].reshape(len(person), -1), np.tile(np.eye(3), (1, good.sum()))]).T
    left, right, ridge = (ways * trust[:, None]).T @ ways, ways.T @ (trust * gap.ravel()), 1e-7 * len(gap)
    left[np.arange(len(person)), np.arange(len(person))] += ridge
    right[:len(person)] -= ridge * person
    move = np.linalg.solve(left + 1e-9 * np.eye(len(left)), right)
    person, shift = person + move[:-3], shift + move[-3:]

twin = {v: (a, n) for v, a, n in zip(shell, away, near)}
marks = np.array([m for m, v in enumerate(idx) if v in twin and twin[v][0] < FAR])
at = np.array([twin[idx[m]][1] for m in marks])
closing = sum(z['expression_basis'][names.index(f'eyes_closed_{side}')][idx[marks]] for side in 'lr')
weight = 1 / (1 + (np.linalg.norm(closing, axis=1) / LID) ** 2)
left = 1 / (1 + np.exp(-skin[at, 0] / SOFT))
columns, ways = [], []
for name, move in zip(man['shapes'], moves[:, at]):
    if name in DRIVEN:
        continue
    if name in MIDDLE or name[-1] in 'LR':
        columns.append([name, None])
        ways.append(move)
    else:
        columns += [[name, 0], [name, 1]]
        ways += [move * left[:, None], move * (1 - left)[:, None]]
ways = np.array(ways) * 1e3
print(len(marks), 'marks', len(columns), 'shapes, median gap mm', np.median([twin[idx[m]][0] for m in marks]) * 1e3)
json.dump({'marks': marks.tolist(), 'shapes': columns}, open(A + 'mask/mimic.json', 'w'))
np.concatenate([weight, ways.transpose(1, 0, 2).ravel()]).astype('<f4').tofile(A + 'mask/mimic.bin')
