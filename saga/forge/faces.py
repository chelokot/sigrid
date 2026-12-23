import json
import re
import sys
from pathlib import Path

import numpy as np
from scipy.optimize import nnls
from scipy.signal import savgol_filter
from scipy.spatial.transform import Rotation

ROOT = Path(__file__).resolve().parents[1]
RATE = 30
NAMES = [f"{name}{side}" for name, sides in (("browDown", 2), ("browInnerUp", 1), ("browOuterUp", 2), ("cheekPuff", 1), ("cheekSquint", 2), ("eyeBlink", 2), ("eyeLookDown", 2), ("eyeLookIn", 2), ("eyeLookOut", 2), ("eyeLookUp", 2), ("eyeSquint", 2), ("eyeWide", 2), ("jawForward", 1), ("jawLeft", 1), ("jawOpen", 1), ("jawRight", 1), ("mouthClose", 1), ("mouthDimple", 2), ("mouthFrown", 2), ("mouthFunnel", 1), ("mouthLeft", 1), ("mouthLowerDown", 2), ("mouthPress", 2), ("mouthPucker", 1), ("mouthRight", 1), ("mouthRollLower", 1), ("mouthRollUpper", 1), ("mouthShrugLower", 1), ("mouthShrugUpper", 1), ("mouthSmile", 2), ("mouthStretch", 2), ("mouthUpperUp", 2), ("noseSneer", 2)) for side in (("Left", "Right") if sides == 2 else ("",))]
INDEX = {name: i for i, name in enumerate(NAMES)}
PAIRED = {"squint": "eyeSquint", "wide": "eyeWide", "cheek": "cheekSquint", "sneer": "noseSneer", "press": "mouthPress", "stretch": "mouthStretch", "frown": "mouthFrown", "dimple": "mouthDimple", "upperUp": "mouthUpperUp", "lowerDown": "mouthLowerDown"}
SINGLE = {"browInner": "browInnerUp", "jaw": "jawOpen", "close": "mouthClose", "pucker": "mouthPucker", "funnel": "mouthFunnel", "roll": "mouthRollLower", "rollUp": "mouthRollUpper", "shrug": "mouthShrugUpper", "chin": "mouthShrugLower", "puff": "cheekPuff"}
SIDED = {"smile": "mouthSmile", "browOuter": "browOuterUp", "browDown": "browDown"}
LOOK = np.radians(30)
SEEN = ("smile", "jaw", "pucker", "upperUp", "browDown", "browOuter", "squint")
UNSEEN = ("cheek", "sneer", "lowerDown", "shrug", "dimple")
MUTED = {"roll": 0.35, "rollUp": 0.35, "upperUp": 0.2, "sneer": 0.5}


def weights(folder, name):
    data = np.load(folder / f"{name}.npz")
    return np.hstack([data["expressions"], data["poses"][:, 66:69]]) @ np.linalg.pinv(np.load(folder / "mat_final.npy")), data["poses"][:, 36:39], data["poses"][:, 45:48]


def speech(folder, name, count):
    text = (folder / f"{name}.TextGrid").read_text(errors="ignore").split('name = "phones"')[0]
    talk = np.zeros(count, bool)
    for start, end, word in re.findall(r'xmin = ([\d.]+)\s+xmax = ([\d.]+)\s+text = "([^"]*)"', text):
        if word.strip():
            talk[int(float(start) * RATE):int(float(end) * RATE) + 1] = True
    return talk


def pair(x, name):
    return (x[:, INDEX[name + "Left"]] + x[:, INDEX[name + "Right"]]) / 2


def rest(folder, person):
    quiet = np.concatenate([x[~speech(folder, path.stem, len(x))] for path in folder.glob(f"{person}_1_*.npz") for x in [weights(folder, path.stem)[0]]])
    smile = pair(quiet, "mouthSmile")
    return np.median(quiet[smile <= np.percentile(smile, 25)], 0)


def take(folder, name, start, end, calm):
    whole, neck, head = weights(folder, name)
    window = slice(round(start * RATE), round(end * RATE))
    raw = whole[window]
    blink = np.clip(pair(raw, "eyeBlink"), 0, 1)
    x = np.clip((savgol_filter(raw, 7, 2, axis=0) - calm) / (1 - calm), 0, 1)
    channels = {"blink": blink, **{k: pair(x, v) * MUTED.get(k, 1) for k, v in PAIRED.items()}, **{k: x[:, INDEX[v]] * MUTED.get(k, 1) for k, v in SINGLE.items()}, **{f"{k}{s[0]}": x[:, INDEX[v + s]] for k, v in SIDED.items() for s in ("Left", "Right")}, "shift": x[:, INDEX["mouthRight"]] - x[:, INDEX["mouthLeft"]]}
    eyes = savgol_filter(raw, 3, 1, axis=0)
    side = (eyes[:, INDEX["eyeLookOutLeft"]] - eyes[:, INDEX["eyeLookInLeft"]] + eyes[:, INDEX["eyeLookInRight"]] - eyes[:, INDEX["eyeLookOutRight"]]) / 2 * LOOK
    lift = (pair(eyes, "eyeLookUp") - pair(eyes, "eyeLookDown")) * LOOK
    open_ = blink < 0.35
    at = np.arange(len(blink))
    for key, angle in (("gazeX", side), ("gazeY", lift)):
        angle = np.interp(at, at[open_], angle[open_])
        channels[key] = angle - np.median(angle)
    turned = Rotation.from_rotvec(neck[window]) * Rotation.from_rotvec(head[window])
    pitch, yaw, roll = (turned.mean().inv() * turned).as_euler("xyz", degrees=True).T
    for key, angle in (("nod", pitch), ("sway", yaw), ("lean", roll)):
        channels[key] = savgol_filter(angle, 15, 2)
    return channels


def pooled(x, name):
    source = {**PAIRED, **SINGLE, **SIDED}[name]
    return x[:, INDEX[source]] if source in INDEX else pair(x, source)


def habits(folder):
    talks = []
    for path in sorted(folder.glob("*_1_*.npz")):
        x = weights(folder, path.stem)[0]
        talk = speech(folder, path.stem, len(x))
        calm = np.median(x[~talk], 0)
        talks.append(np.clip((x[talk] - calm) / (1 - calm), 0, 1)[::5])
    people = np.concatenate(talks)
    seen = np.column_stack([pooled(people, name) for name in SEEN])
    found = {}
    for name in UNSEEN:
        truth = pooled(people, name)
        share = nnls(seen, truth)[0]
        found[name] = {key: round(float(k), 3) for key, k in zip(SEEN, share) if k > 0.005}
        print(name.ljust(10), f"explains {np.corrcoef(seen @ share, truth)[0, 1]:.2f}", found[name])
    return found


def looped(channels, over):
    fade = np.linspace(0, 1, over)
    fade = fade * fade * (3 - 2 * fade)
    return {k: np.concatenate([v[-over:] * (1 - fade) + v[:over] * fade, v[over:-over]]) for k, v in channels.items()}


TAKES = {"idle": ("10_kieks_1_1_1", 457.8, 466.8, 20), "meet": ("6_carla_1_3_3", 199.3, 203.0), "thaw": ("17_itoi_1_1_1", 515.4, 521.0), "soft": ("30_katya_1_1_1", 616.4, 620.1)}


def main(folder):
    folder, calm, takes = Path(folder), {}, {}
    chosen = json.loads(Path(sys.argv[2]).read_text()) if len(sys.argv) > 2 else TAKES
    for name, (source, start, end, *over) in chosen.items():
        person = source.rsplit("_", 3)[0]
        calm.setdefault(person, rest(folder, person))
        channels = take(folder, source, start, end, calm[person])
        channels = looped(channels, over[0]) if over else channels
        takes[name] = {key: np.round(value, 3 if key not in ("nod", "sway", "lean") else 2).tolist() for key, value in channels.items()}
        print(name.ljust(10), source, f"{len(channels['blink']) / RATE:.1f} s", "smile", round(float(channels["smileL"].max()), 2), "blinks", int((np.diff((channels["blink"] > 0.5).astype(int)) > 0).sum()))
    (ROOT / "assets/faces.json").write_text(json.dumps({"rate": RATE, "takes": takes, "habits": habits(folder)}, separators=(",", ":")))


if __name__ == "__main__":
    main(sys.argv[1])
