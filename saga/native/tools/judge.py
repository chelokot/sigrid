"""Finds where Sigrid's face and hands differ from the person's in a film "person above, Sigrid below".

judge.py see MODELS OUT.npz FILM TAKE FROM-TO [STEP]   every STEP-th frame of what act drew of FROM-TO of the recording TAKE, both halves alike through networks that are not our tracker
judge.py rank OUT NAME=FILM=SEEN.npz ...        table OUT.txt and picture OUT.jpg of the worst lasting mismatches
MODELS holds face_landmarker.task and hand_landmarker.task (MediaPipe, Apache 2.0), enet_b0_8_va_mtl.onnx (EmotiEffLib, Apache 2.0), libreface.onnx (LibreFace AU intensity, USC research licence), glr16.onnx, tongue.onnx."""
import struct
import sys
from pathlib import Path

import numpy as np

HIGH = 360
UNITS = [1, 2, 4, 5, 6, 9, 12, 15, 17, 20, 25, 26]
MOODS = ["anger", "contempt", "disgust", "fear", "happiness", "neutral", "sadness", "surprise", "valence", "arousal"]
FINGERS = {"thumb": (1, 2, 3, 4), "index": (5, 6, 7, 8), "middle": (9, 10, 11, 12), "ring": (13, 14, 15, 16), "little": (17, 18, 19, 20)}
SHAPE = ["browopen", "gap", "width", "corners", "aside", "eyeleft", "eyeright"]
TURN = ["yaw", "pitch", "roll"]
SIGNS = {
    "brows raised": ["mp.browInnerUp", "mp.browOuterUpLeft", "mp.browOuterUpRight", "au.1", "au.2", "glr.browopen"],
    "brows drawn together": ["mp.browDownLeft", "mp.browDownRight", "au.4", "mood.anger"],
    "smile": ["mp.mouthSmileLeft", "mp.mouthSmileRight", "au.12", "mood.happiness", "glr.corners"],
    "mouth corners down": ["mp.mouthFrownLeft", "mp.mouthFrownRight", "au.15"],
    "mouth open": ["mp.jawOpen", "au.25", "au.26", "glr.gap"],
    "lips pushed forward": ["mp.mouthPucker", "mp.mouthFunnel", "-glr.width"],
    "mouth pulled sideways": ["mp.mouthLeft", "-mp.mouthRight", "glr.aside"],
    "nose wrinkled": ["mp.noseSneerLeft", "mp.noseSneerRight", "au.9", "mood.disgust"],
    "eyes wide": ["mp.eyeWideLeft", "mp.eyeWideRight", "au.5", "glr.eyeleft", "glr.eyeright"],
    "eye on the left closed": ["mp.eyeBlinkRight", "-glr.eyeleft"],
    "eye on the right closed": ["mp.eyeBlinkLeft", "-glr.eyeright"],
    "cheeks raised": ["au.6", "mp.eyeSquintLeft", "mp.eyeSquintRight"],
    "chin pushed up": ["au.17", "mp.mouthShrugLower"],
    "lips stretched": ["au.20", "mp.mouthStretchLeft", "mp.mouthStretchRight"],
    "lips pressed": ["mp.mouthPressLeft", "mp.mouthPressRight", "mp.mouthRollLower", "mp.mouthRollUpper"],
    "tongue out": ["tongue.out"],
    "good mood": ["mood.valence"],
    "excitement": ["mood.arousal"],
    "eyes look sideways": ["mp.eyeLookOutLeft", "mp.eyeLookInRight", "-mp.eyeLookInLeft", "-mp.eyeLookOutRight"],
    "eyes look down": ["mp.eyeLookDownLeft", "mp.eyeLookDownRight", "-mp.eyeLookUpLeft", "-mp.eyeLookUpRight"],
    "head turned": ["turn.yaw"],
    "head nodded": ["turn.pitch"],
    "head tilted": ["turn.roll"],
}
BOTH_WAYS = {"mouth pulled sideways", "good mood", "excitement", "eyes look sideways", "eyes look down", "head turned", "head nodded", "head tilted"}
UPPER = {"brows raised", "brows drawn together", "eyes wide", "eye on the left closed", "eye on the right closed", "cheeks raised", "eyes look sideways", "eyes look down"}
PLACES = {"upper": (0.0, -0.22, 0.50, 0.28), "lower": (0.0, 0.25, 0.42, 0.28)}
TRUST, LASTS, LOUD, NEAR, LEAST = 0.25, 0.5, 0.45, 1.6, -0.25
BENT, AWAY, FLIPPED, HIDDEN, FLAT = 0.33, 0.75, 75.0, 6, 0.3


def clock(take, span):
    """The moment of the recording in every frame of the film: act draws one frame for every picture of the camera, whatever its pace was."""
    begin, end = map(float, span.split("-"))
    times = {int(name): at for name, at, _ in np.fromfile(Path(take, "frames.bin"), [("name", "<u4"), ("at", "<f8"), ("place", "V16")])}
    sights, spot, found = Path(take, "sights.bin").read_bytes(), 0, []
    while spot + 16 <= len(sights):
        name, length = struct.unpack_from("<I8xI", sights, spot)
        spot += 16 + length
        if begin <= times.get(name, -1.0) < end:
            found.append(times[name])
    return found


def see(models, out, film, take, span, step="5"):
    import cv2
    import mediapipe as mp
    import onnxruntime as ort

    models, vision, base = Path(models), mp.tasks.vision, mp.tasks.BaseOptions
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    nets = {name: ort.InferenceSession(str(models / f"{name}.onnx"), options, providers=["CPUExecutionProvider"]) for name in ("enet_b0_8_va_mtl", "libreface", "glr16", "tongue")}
    face = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=base(model_asset_path=str(models / "face_landmarker.task")), output_face_blendshapes=True, output_facial_transformation_matrixes=True, min_face_detection_confidence=0.3, min_face_presence_confidence=0.3))
    hand = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(base_options=base(model_asset_path=str(models / "hand_landmarker.task")), num_hands=2, min_hand_detection_confidence=0.35, min_hand_presence_confidence=0.35))
    picture = lambda image: mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(image))

    def cut(image, centre, size, side):
        scale = side / size
        return cv2.warpAffine(image, np.float32([[scale, 0, side / 2 - centre[0] * scale], [0, scale, side / 2 - centre[1] * scale]]), (side, side), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

    def marks(image, centre, size):
        spots, spread = nets["glr16"].run(["landmarks_pixel", "landmarks_variances"], {"image": cut(image, centre, size, 448)[None]})
        return spots[0] * size / 448 + np.array(centre) - size / 2, float(np.median(np.sqrt(np.abs(spread))))

    def looked(image, last):
        found = face.detect(picture(cv2.resize(image, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)))
        if found.face_landmarks:
            spots = np.array([[p.x * image.shape[1], p.y * image.shape[0]] for p in found.face_landmarks[0]])
            last = (spots.min(0) + spots.max(0)) / 2, np.ptp(spots, 0).max()
        if last is None:
            return None, None
        centre, size = last
        for _ in range(1 if found.face_landmarks else 2):
            spots, spread = marks(image, centre, size * 1.35)
            centre, size = (spots.min(0) + spots.max(0)) / 2, np.ptp(spots, 0).max()
        eyes, nose = spots[[171, 178, 542, 549]].mean(0), spots[147]
        down, across = nose - eyes, np.array([(nose - eyes)[1], -(nose - eyes)[0]])
        close = face.detect(picture(cut(image, centre, size * 1.7, 512)))
        row = {f"mp.{shape.category_name}": shape.score for shape in close.face_blendshapes[0]} if close.face_blendshapes else {}
        if close.facial_transformation_matrixes:
            turn = np.array(close.facial_transformation_matrixes[0])[:3, :3]
            row |= {"turn.yaw": np.degrees(np.arctan2(turn[0, 2], turn[2, 2])), "turn.pitch": np.degrees(np.arcsin(-turn[1, 2])), "turn.roll": np.degrees(np.arctan2(turn[1, 0], turn[1, 1]))}
        tight = cut(image, centre, size * 1.12, 224).astype(np.float32) / 255
        tight = ((tight - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]).transpose(2, 0, 1)[None].astype(np.float32)
        row |= {f"au.{unit}": v for unit, v in zip(UNITS, nets["libreface"].run(None, {"image": tight})[0][0])}
        moods = nets["enet_b0_8_va_mtl"].run(None, {"input": tight})[0][0]
        share = np.exp(moods[:8] - moods[:8].max())
        row |= dict(zip([f"mood.{mood}" for mood in MOODS], [*(share / share.sum()), *moods[8:]]))
        step = 2.5 / 64 if nets["tongue"].get_outputs()[0].shape[1] > 2 else 2 / 64
        corner = nose + down * 0.8 - (across + down) * step * 32
        mouth = cv2.warpAffine(image, np.float32([[across[0] * step, down[0] * step, corner[0]], [across[1] * step, down[1] * step, corner[1]]]), (64, 64), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
        row["tongue.out"] = nets["tongue"].run(None, {"mouth": mouth.astype(np.float32).transpose(2, 0, 1)[None]})[0][0][0]
        frame = np.stack([across, down], 1)
        return {"row": row, "marks": (spots - eyes) @ np.linalg.inv(frame).T, "centre": centre, "size": size, "spread": spread}, (centre, size)

    def palms(image, look, extra=()):
        list_, views = [], [(np.array([image.shape[1] / 2, image.shape[0] / 2]), image.shape[1], 1280)] + [(at, size, 448) for at, size in extra]
        for centre, size, side in views:
            found = hand.detect(picture(cut(image, centre, size, side)))
            for spots, world, name in zip(found.hand_landmarks, found.hand_world_landmarks, found.handedness):
                at = np.array([[p.x, p.y] for p in spots]) * size + centre - size / 2
                if all(np.linalg.norm(at[9] - other["at"][9]) > 0.35 * look["size"] for other in list_):
                    list_.append({"at": at, "world": np.array([[p.x, p.y, p.z] for p in world]), "sure": name[0].score, "right": name[0].category_name == "Right"})
        return list_

    reel, last, k, rows = cv2.VideoCapture(film), [None, None], 0, []
    rate, times = reel.get(cv2.CAP_PROP_FPS), clock(take, span)
    assert len(times) == int(reel.get(cv2.CAP_PROP_FRAME_COUNT)), "the film is not this part of the recording"
    while reel.grab():
        if k % int(step) == 0:
            image = cv2.cvtColor(reel.retrieve()[1], cv2.COLOR_BGR2RGB)
            halves = [image[:HIGH], image[HIGH:]]
            looks = []
            for side in range(2):
                look, last[side] = looked(halves[side], last[side])
                looks.append(look)
            if None not in looks:
                sets = [palms(half, look) for half, look in zip(halves, looks)]
                for side in range(2):
                    here, there = looks[1 - side], looks[side]
                    goals = [(there["centre"] + (own["at"][9] - here["centre"]) / here["size"] * there["size"], there["size"] * 2.2) for own in sets[1 - side]]
                    lonely = [goal for goal in goals if all(np.linalg.norm(goal[0] - other["at"][9]) > 0.8 * there["size"] for other in sets[side])]
                    if lonely:
                        sets[side] = palms(halves[side], there, lonely)
                rows.append((times[k], k / rate, looks, sets))
        k += 1
    names = max((sorted(look["row"]) for _, _, looks, _ in rows for look in looks), key=len)
    table = np.array([[[look["row"].get(name, np.nan) for name in names] for look in looks] for _, _, looks, _ in rows], np.float32)
    hands = [(i, side, *own["at"].ravel(), *own["world"].ravel(), own["sure"], own["right"]) for i, (_, _, _, sets) in enumerate(rows) for side in range(2) for own in sets[side]]
    np.savez(out, time=[r[0] for r in rows], film=[r[1] for r in rows], names=names, table=table, marks=np.array([[look["marks"] for look in r[2]] for r in rows], np.float32), box=np.array([[[*look["centre"], look["size"], look["spread"]] for look in r[2]] for r in rows], np.float32), hands=np.array(hands, np.float32).reshape(-1, 109))
    print(film, len(rows), "frames", len(hands), "hands")


def shaped(marks):
    """Plain lengths of a face from its points: the regions are taken from the calm face of the person, so both halves use the same points."""
    calm = np.median(marks[:, 0], 0)
    x, y = calm.T
    brow = (np.abs(x) < 1.1) & (y < -0.28) & (y > -0.75)
    lips = (np.abs(x) < 0.75) & (y > 1.25) & (y < 1.95)
    middle, eyes = lips & (np.abs(x) < 0.16), [(np.abs(x - side) < 0.22) & (np.abs(y) < 0.24) for side in (-0.62, 0.62)]
    ends = [np.flatnonzero(lips)[pick(x[lips])] for pick in (np.argmin, np.argmax)]
    high = lambda points: marks[:, :, points, 1]
    span = lambda points: np.percentile(high(points), 95, axis=2) - np.percentile(high(points), 5, axis=2)
    corner = high(ends).mean(2)
    return np.stack([-high(brow).mean(2), span(middle), marks[:, :, ends[1], 0] - marks[:, :, ends[0], 0], high(middle).mean(2) - corner, marks[:, :, middle, 0].mean(2), span(eyes[0]), span(eyes[1])], 2)


def smooth(x, wide):
    half = wide // 2
    padded = np.concatenate([x[:1].repeat(half, 0), x, x[-1:].repeat(half, 0)])
    return np.nanmedian(np.lib.stride_tricks.sliding_window_view(padded, 2 * half + 1, 0), -1)


def runs(on, time):
    edges = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0])).reshape(-1, 2)
    return [(a, b) for a, b in edges if time[b - 1] - time[a] >= LASTS and np.diff(time[a:b]).max(initial=0) < 1.0]


def scaled(x, both):
    """0 is this one's own calm, 1 its own strongest: a face that moves less by nature is not a fault."""
    calm = np.nanmedian(x) if both else np.nanpercentile(x, 35)
    loud = np.nanpercentile(np.abs(x - calm), 97) if both else np.nanpercentile(x, 97) - calm
    return (x - calm) / max(loud, 1e-6)


def hidden(count, hands, box):
    """Frames where a hand of either of the two lies over the upper or the lower part of a face."""
    covered = {place: np.zeros(count, bool) for place in PLACES}
    for row in hands:
        i, side = int(row[0]), int(row[1])
        at = (row[2:44].reshape(21, 2) - box[i, side, :2]) / box[i, side, 2]
        for place, (x, y, wide, high) in PLACES.items():
            covered[place][i] |= ((np.abs(at[:, 0] - x) < wide) & (np.abs(at[:, 1] - y) < high)).sum() >= HIDDEN
    return covered


def faces(time, table, names, covered):
    events, report = [], []
    column = {name: k for k, name in enumerate(names)}
    for sign, sources in SIGNS.items():
        gaps, weights, strong = [], [], []
        for source in sources:
            way, own = (-1.0, source[1:]) if source[0] == "-" else (1.0, source)
            pair = smooth(way * table[:, :, column[own]], 3)
            a, b = (scaled(pair[:, side], sign in BOTH_WAYS) for side in range(2))
            good = np.isfinite(a) & np.isfinite(b)
            trust = max(0.0, np.corrcoef(a[good], b[good])[0, 1])
            a, b = (np.clip(v, -1.5 if sign in BOTH_WAYS else LEAST, 1.5) for v in (a, b))
            gaps.append(np.where(good, a - b, 0)), weights.append(trust), strong.append((a, b))
        weights = np.array(weights)
        report.append((sign, weights.max(), dict(zip(sources, weights.round(2)))))
        if weights.max() < TRUST:
            continue
        share = np.where(weights < TRUST, 0, weights)
        judges = len({source.strip("-").split(".")[0] for source, weight in zip(sources, share) if weight})
        place = "upper" if sign in UPPER else "lower"
        bare = ~covered[place] if sign not in BOTH_WAYS or sign.startswith(("eyes", "mouth")) else ~(covered["upper"] | covered["lower"])
        gap = np.average(gaps, axis=0, weights=share)
        agree = np.average([np.sign(g) == np.sign(gap) for g in gaps], axis=0, weights=share)
        sides = np.average(np.nan_to_num(strong), axis=0, weights=share)
        for a, b in runs((np.abs(gap) > LOUD) & bare, time):
            part = slice(a, b)
            size = np.abs(gap[part]).mean() * agree[part].mean() * weights.max() ** 0.5 * (1.0 if judges > 1 or sign.startswith("head") else 0.5)
            events.append(dict(sign=sign, place=place, start=time[a], end=time[b - 1], peak=a + int(np.abs(gap[part]).argmax()), score=size * min(time[b - 1] - time[a], 4.0) ** 0.5, person=sides[0][part].mean(), sigrid=sides[1][part].mean()))
    return events, report


def curls(world):
    bone = lambda a, b: (world[b] - world[a]) / np.linalg.norm(world[b] - world[a])
    return np.array([np.degrees(np.arccos(np.clip(bone(a, b) @ bone(c, d), -1, 1))) / 180 for a, b, c, d in FINGERS.values()])


def spread(flat):
    """How far every fingertip is from the wrist in the picture, in lengths of the palm: the plain look of a fist or an open hand."""
    long = lambda k: np.linalg.norm(flat[k] - flat[0])
    return np.array([long(points[-1]) for points in FINGERS.values()]) / max(long(5), long(9), long(17))


def facing(world, right):
    way = np.cross(world[5] - world[0], world[17] - world[0]) * (1 if right else -1)
    return way / np.linalg.norm(way)


def palms(time, hands, box):
    kinds = {}
    for i in range(len(time)):
        sets = [[dict(at=(row[2:44].reshape(21, 2)[9] - box[i, side, :2]) / box[i, side, 2], flat=row[2:44].reshape(21, 2), world=row[44:107].reshape(21, 3), right=row[108] > 0.5, sure=row[107]) for row in hands[(hands[:, 0] == i) & (hands[:, 1] == side)]] for side in range(2)]
        for own in sets[0]:
            where = "left" if own["at"][0] < 0 else "right"
            twin = min(sets[1], key=lambda other: np.linalg.norm(other["at"] - own["at"]), default=None)
            apart = np.linalg.norm(twin["at"] - own["at"]) if twin else np.inf
            def note(kind, size, person, sigrid): kinds.setdefault((kind, where), {})[i] = (size, person, sigrid)
            if apart > NEAR:
                note("hand absent", 1.0, 1, 0)
                continue
            if apart > AWAY:
                note("hand in another place", apart / NEAR, 0, apart)
            a, b = curls(own["world"]), curls(twin["world"])
            wide = spread(own["flat"]) - spread(twin["flat"])
            alike = (a - b) * wide < 0
            if abs((a - b)[1:].mean()) > BENT * 0.75 and abs(wide[1:].mean()) > FLAT and alike[1:].sum() > 2:
                note("fist loose or open" if a[1:].mean() > b[1:].mean() else "hand closed, the person's is open", abs((a - b)[1:].mean()) * 1.5, a[1:].mean(), b[1:].mean())
            elif own["right"] == twin["right"]:
                for name, p, s, look, agreed in zip(FINGERS, a, b, wide, alike):
                    if abs(p - s) > BENT and abs(look) > FLAT and agreed:
                        note(f"{name} finger " + ("straight, the person's is bent" if p > s else "bent, the person's is straight"), abs(p - s) * 1.2, p, s)
            turned = np.degrees(np.arccos(np.clip(facing(own["world"], own["right"]) @ facing(twin["world"], own["right"]), -1, 1)))
            if turned > FLIPPED and own["right"] == twin["right"] and max(a[1:].mean(), b[1:].mean()) < BENT:
                note("palm turned another way", turned / 150, 0, turned)
        for other in sets[1]:
            if all(np.linalg.norm(other["at"] - own["at"]) > NEAR for own in sets[0]):
                kinds.setdefault(("hand where the person has none", "left" if other["at"][0] < 0 else "right"), {})[i] = (0.5, 0, 1)
    events = []
    for (kind, where), found in kinds.items():
        on = np.zeros(len(time))
        on[list(found)] = 1
        for a, b in runs(np.convolve(on, np.ones(5), "same") >= 3, time):
            inside = [found[i] for i in range(a, b) if i in found]
            if inside:
                size, person, sigrid = np.mean(inside, 0)
                events.append(dict(sign=f"{kind} ({where} of the picture)", place="hands", start=time[a], end=time[b - 1], peak=min((i for i in range(a, b) if i in found), key=lambda i: abs(i - (a + b) / 2)), score=size * (len(inside) / (b - a)) * min(time[b - 1] - time[a], 4.0) ** 0.5, person=person, sigrid=sigrid))
    return events


def told(event):
    """One sentence for one moment: what the person does and she does not, or the other way round."""
    if event["place"] == "hands":
        return event["sign"]
    person, sigrid = event["person"], event["sigrid"]
    if event["sign"] in BOTH_WAYS:
        return f"{event['sign']}: person {person:+.1f}, Sigrid {sigrid:+.1f}"
    return event["sign"] + (": missing in Sigrid" if sigrid < 0.35 * person else ": weaker in Sigrid") if person > sigrid else event["sign"] + (" only in Sigrid" if person < 0.35 * sigrid else ": stronger in Sigrid")


def moments(events):
    """Signs of one region at one time are one mismatch; every further sign makes it surer."""
    kept = []
    for event in sorted(events, key=lambda e: -e["score"]):
        twin = next((k for k in kept if (k["place"] == "hands") == (event["place"] == "hands") and min(k["end"], event["end"]) - max(k["start"], event["start"]) > 0.4 * (event["end"] - event["start"])), None)
        if twin is None:
            kept.append(event | {"tale": [told(event)]})
        else:
            twin["score"] += 0.3 * event["score"]
            twin["tale"] = list(dict.fromkeys([*twin["tale"], told(event)]))
    return sorted(kept, key=lambda e: -e["score"])


def rank(out, *films, worst=24):
    from PIL import Image, ImageDraw
    import subprocess

    parts = [film.split("=") for film in films]
    seen = [np.load(part[2]) for part in parts]
    time = np.concatenate([s["time"] for s in seen])
    shot = np.concatenate([s["film"] for s in seen])
    owner = np.concatenate([np.full(len(s["time"]), k) for k, s in enumerate(seen)])
    marks, box = (np.concatenate([s[key] for s in seen]) for key in ("marks", "box"))
    starts = np.r_[0, np.cumsum([len(s["time"]) for s in seen])]
    hands = np.concatenate([s["hands"] + np.eye(1, 109, dtype=np.float32) * start for s, start in zip(seen, starts)])
    names = [*seen[0]["names"], *(f"glr.{name}" for name in SHAPE)]
    table = np.concatenate([np.concatenate([s["table"] for s in seen]), shaped(marks)], 2)
    events, report = faces(time, table, names, hidden(len(time), hands, box))
    events = moments(events + palms(time, hands, box))
    lines = ["how well every sign follows the person over the whole film (correlation by network)"]
    lines += [f"  {best:5.2f}  {sign:26s} " + "  ".join(f"{k} {v}" for k, v in each.items()) for sign, best, each in sorted(report, key=lambda r: r[1])]
    lines += ["", f"{'#':>3} {'from':>7} {'to':>7} {'score':>6}  what"]
    lines += [f"{k:3d} {e['start']:7.1f} {e['end']:7.1f} {e['score']:6.2f}  {'; '.join(e['tale'])}" for k, e in enumerate(events, 1)]
    Path(out + ".txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[: len(report) + 3 + worst]))
    tile, sheet = (2 * 384 + 2 * 216, 216 + 18), Image.new("RGB", (2 * (2 * 384 + 2 * 216), -(-min(worst, len(events)) // 2) * 234))
    draw = ImageDraw.Draw(sheet)
    for k, e in enumerate(events[:worst]):
        i, (_, film, _) = e["peak"], parts[owner[e["peak"]]]
        at = shot[i]
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{at:.3f}", "-i", film, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        whole = Image.frombytes("RGB", (640, 720), raw)
        x, y = k % 2 * tile[0], k // 2 * tile[1]
        for side in range(2):
            half = whole.crop((0, side * HIGH, 640, (side + 1) * HIGH))
            cx, cy, size, _ = box[i, side]
            sheet.paste(half.resize((384, 216)), (x + side * 384, y + 18))
            sheet.paste(half.crop([int(v) for v in (cx - size * 0.62, cy - size * 0.62, cx + size * 0.62, cy + size * 0.62)]).resize((216, 216)), (x + 768 + side * 216, y + 18))
        draw.text((x + 4, y + 3), f"{k + 1}. {time[i]:.1f} s ({e['start']:.1f}-{e['end']:.1f})  {'; '.join(e['tale'])}"[:150], fill=(255, 255, 0))
    sheet.save(out + ".jpg", quality=88)


if __name__ == "__main__":
    {"see": see, "rank": rank}[sys.argv[1]](*sys.argv[2:])
