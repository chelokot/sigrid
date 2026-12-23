import sys
import numpy as np
from clip import Model, ROOT
m = Model()
size = len(m.names) * 16 + sum(count * 3 for _, count, _, _ in m.info) + 5
ear = m.body["p"][m.label == "head"]
tragus = np.array([[s * 0.074, 1.583, z] for s, z in ((1, 0), (-1, 0))])
side = m.body["p"][(m.label == "head") & (np.abs(m.body["p"][:, 0]) > 0.079) & (np.abs(m.body["p"][:, 1] - 1.585) < 0.03)]
centre = np.array([0, side[:, 1].mean(), np.median(side[:, 2])])
c7 = m.body["p"][(np.abs(m.body["p"][:, 0]) < 0.01) & (np.abs(m.body["p"][:, 1] - 1.435) < 0.01)]
c7 = c7[c7[:, 2].argmin()]
def report(name, bones):
    move = lambda bone, p: (bones[m.names.index(bone)] @ m.inverse[m.names.index(bone)] @ np.append(p, 1))[:3]
    at = lambda bone: bones[m.names.index(bone)][:3, 3]
    left = at("upperarm_l") - at("upperarm_r")
    left /= np.linalg.norm(left)
    front = np.cross(left, [0, 1, 0])
    e, n, shoulder = move("head", centre), move("spine_03", c7), (at("upperarm_l") + at("upperarm_r")) / 2
    f = move("head", centre + [0, 0, 0.1]) - e
    print(f"{name:8s} ear ahead of shoulder {100 * (e - shoulder) @ front:5.1f} cm   craniovertebral angle {np.degrees(np.arctan2((e - n)[1], (e - n) @ front)):5.1f} deg   face pitch {np.degrees(np.arcsin(f[1] / 0.1)):5.1f}")
report("rest", np.linalg.inv(m.inverse))
for take in sys.argv[1].split(","):
    frames = np.memmap(ROOT / f"work/clip/{take}.f32", np.float32, "r").reshape(-1, size)
    report(take, np.array(frames[len(frames) // 2][:len(m.names) * 16]).reshape(-1, 4, 4).transpose(0, 2, 1).astype(float))
