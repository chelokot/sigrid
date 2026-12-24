"""Trains tongue.onnx on faces of FFHQ (huggingface.co/datasets/merkol/ffhq-256): is the tongue out, where is its tip, where does it leave the mouth. tongue.json lists the photos by number: tongue out, only its tip, mouths that look like one, and hand marks of tip and root. Lengths are measured from between the eyes to the nose."""
import io
import json
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pyarrow.parquet as pq
import torch
from PIL import Image
from torch import nn
from torch.nn import functional as F

EYES, NOSE, BELOW = [171, 178, 542, 549], 147, 0.8
ALIGNED = np.array([127.0, 163.7]), np.array([0.0, 43.3])
SIDE, SPAN, ROOM, STEPS, PLAIN, CREW = 64, 1.25, 1.5, 5000, 16000, 3
CELLS = 16
USUAL = [0.0, 0.7, 0.0, -0.2]
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"


class Tongue(nn.Module):
    def __init__(self):
        super().__init__()
        layer = lambda a, b, stride=1: nn.Sequential(nn.Conv2d(a, b, 3, stride, 1, bias=False), nn.BatchNorm2d(b), nn.ReLU())
        self.near = nn.Sequential(layer(3, 24, 2), layer(24, 32), layer(32, 48, 2), layer(48, 48))
        self.middle = nn.Sequential(layer(48, 72, 2), layer(72, 72))
        self.far = nn.Sequential(layer(72, 96, 2), nn.Dropout(0.3))
        self.out = nn.Sequential(nn.Linear(96 * 16, 64), nn.ReLU(), nn.Linear(64, 1))
        self.wide, self.join, self.fine = nn.Conv2d(96, 72, 1), layer(72, 48), layer(48, 32)
        self.maps = nn.Conv2d(32, 2, 1)
        self.register_buffer("spots", ((torch.arange(CELLS) + 0.5) / CELLS * 2 - 1) * SPAN)

    def forward(self, x):
        x = x / 255
        tone = x.mean((2, 3), keepdim=True)
        spread = ((x - tone) ** 2).mean((1, 2, 3), keepdim=True).sqrt() + 0.03
        near = self.near((x - x.mean((1, 2, 3), keepdim=True)) / spread)
        middle = self.middle(near)
        far = self.far(middle)
        up = lambda y: F.interpolate(y, scale_factor=2.0, mode="nearest")
        maps = self.maps(self.fine(up(self.join(up(self.wide(far)) + middle)) + near)).flatten(2)
        share = maps.softmax(2).unflatten(2, (CELLS, CELLS))
        spots = torch.stack([(share.sum(2) * self.spots).sum(2), (share.sum(3) * self.spots).sum(2)], 2).flatten(1)
        return self.out(far.flatten(1)), spots, maps


class Crew(nn.Module):
    """Nets that were taught apart err apart: their mean is surer than any of them."""
    def __init__(self, nets):
        super().__init__()
        self.nets = nn.ModuleList(nets)

    def forward(self, x):
        votes = [net(x) for net in self.nets]
        return torch.cat([torch.sigmoid(sum(vote[0] for vote in votes) / len(votes)), sum(vote[1] for vote in votes) / len(votes)], 1)


def photos(folder, wanted):
    start = 0
    for file in sorted(Path(folder).glob("*.parquet")):
        column = pq.read_table(file, columns=["image"])["image"].combine_chunks()
        for k in wanted[(wanted >= start) & (wanted < start + len(column))]:
            yield int(k), Image.open(io.BytesIO(column[int(k - start)]["bytes"].as_py())).convert("RGB")
        start += len(column)


def found(net, photo):
    centre, extent = np.array([128.0, 140.0]), 250.0
    for _ in range(2):
        low = centre - extent / 2
        view = photo.transform((448, 448), Image.AFFINE, (extent / 448, 0, low[0], 0, extent / 448, low[1]), Image.BILINEAR)
        marks = net.run(["landmarks_pixel"], {"image": np.asarray(view)[None]})[0].reshape(-1, 2) * extent / 448 + low
        centre, extent = (marks.min(0) + marks.max(0)) / 2, np.ptp(marks, 0).max() * 1.2
    return marks[NOSE], marks[NOSE] - marks[EYES].mean(0)


def mouth(photo, nose, down):
    across = np.array([down[1], -down[0]])
    size, step = int(SIDE * 2), ROOM / SIDE
    corner = nose + down * BELOW - (across + down) * ROOM
    return np.asarray(photo.transform((size, size), Image.AFFINE, (across[0] * step, down[0] * step, corner[0], across[1] * step, down[1] * step, corner[1]), Image.BILINEAR))


def rise(x, a, b):
    t = ((x - a) / (b - a)).clamp(0, 1)
    return t * t * (3 - 2 * t)


def moved(x, spots):
    """The same mouth with the tongue elsewhere: bent sideways, longer, shorter, or thrown up over the upper lip by a mirror at the lips. Mouths without a tongue get the same treatment."""
    n, normal, even = len(x), lambda *k: torch.randn(len(x), *k, device=x.device), lambda *k: torch.rand(len(x), *k, device=x.device)
    tip, root = spots[:, :2], spots[:, 2:]
    way = tip - root
    long = way.norm(dim=1, keepdim=True).clamp(min=0.15)
    shift = torch.where(even(1) < 0.65, torch.cat([normal(1) * 0.45, normal(1) * 0.22], 1) * long.clamp(max=1.0), torch.zeros(n, 2, device=x.device))
    bent = tip + shift
    high = (bent[:, 1] - root[:, 1]).clamp(min=0.2)
    thrown = (even() < 0.22) & (bent[:, 1] - root[:, 1] > 0.3)
    reach = 0.15 + 0.4 * even()
    raised = torch.where(thrown[:, None], torch.stack([bent[:, 0], root[:, 1] - reach], 1), bent)

    flip, turn, scale = torch.where(even() < 0.5, -1.0, 1.0), normal() * 0.16, (1 + normal() * 0.11).clamp(0.72, 1.3)
    skew, tall = normal() * 0.10, 1 + normal() * 0.08
    pose = torch.stack([torch.stack([turn.cos() * scale * flip, -turn.sin() * scale + skew], 1), torch.stack([turn.sin() * scale * flip, turn.cos() * scale * tall], 1)], 1)
    place = normal(2) * 0.09
    line = ((torch.arange(SIDE, device=x.device) + 0.5) / SIDE * 2 - 1) * SPAN
    grid = torch.stack([line[None].expand(SIDE, -1), line[:, None].expand(-1, SIDE)], -1).reshape(1, -1, 2)
    at = grid @ pose.transpose(1, 2) + place[:, None]

    def unbent(at):
        path = bent - root
        size = path.norm(dim=1).clamp(min=0.15)[:, None]
        ahead = path / size
        gap = at - root[:, None]
        along, off = (gap * ahead[:, None]).sum(2) / size, gap[..., 0] * -ahead[:, None, 1] + gap[..., 1] * ahead[:, None, 0]
        weight = rise(along, -0.1, 1.0) * (1 - rise(along, 1.15, 1.15 + 0.8 / size)) * (1 - rise(off.abs(), 0.4, 1.0))
        return at - shift[:, None] * weight[..., None]

    look = lambda at: F.grid_sample(x, at.unflatten(1, (SIDE, SIDE)) / ROOM, padding_mode="border", align_corners=False)
    lips = root[:, None, 1]
    over, above = at[..., 1] - lips, at[..., 1] < lips
    mirror = torch.stack([at[..., 0], torch.where(above, lips - over * (high / reach)[:, None], lips - over * (0.32 / high).clamp(max=1)[:, None])], -1)
    cover = (1 - rise((at[..., 0] - (root + bent)[:, None, 0] / 2).abs(), 0.45, 0.75)) * torch.where(above, 1 - rise(-over, reach[:, None] + 0.03, reach[:, None] + 0.18), 1 - rise(over, high[:, None], high[:, None] + 0.25)) * thrown[:, None]
    cover = cover.unflatten(1, (SIDE, SIDE))[:, None]
    y = look(unbent(at)) * (1 - cover) + look(unbent(mirror)) * cover
    (a, b), (c, d) = pose.unbind(1)[0].unbind(1), pose.unbind(1)[1].unbind(1)
    back = torch.stack([torch.stack([d, -c], 1), torch.stack([-b, a], 1)], 1) / (a * d - b * c)[:, None, None]
    return y, torch.cat([(spot[:, None] - place[:, None]) @ back for spot in (raised, root)], 1).flatten(1)


def seen(x):
    """One mouth in many cameras: dim, coloured, blurred, cut by the edge of the picture, half covered."""
    n, normal, even = len(x), lambda *k: torch.randn(len(x), *k, device=x.device), lambda *k: torch.rand(len(x), *k, device=x.device)
    small = F.interpolate(F.interpolate(x, size=int(np.random.choice([16, 24, 32, 40])), mode="area"), size=SIDE, mode="bilinear")
    y = torch.where(even(1, 1, 1) < 0.5, small, x)
    y = (y / 255).clamp(0, 1) ** torch.exp(normal(1, 1, 1) * 0.42) * torch.exp(normal(3, 1, 1) * 0.12) * torch.exp(normal(1, 1, 1) * 0.15)
    grey, ramp, line = y.mean(1, keepdim=True), torch.linspace(-1, 1, SIDE, device=x.device), torch.arange(SIDE, device=x.device)
    y = (grey + (y - grey) * (0.35 + even(1, 1, 1) * 0.95)) * (1 + normal(1, 1, 1) * 0.18 * ramp + normal(1, 1, 1) * 0.12 * ramp[:, None])
    edge = torch.where(even() < 0.45, (32 + even() * 32).long(), SIDE - 1)
    y = y.gather(2, line[None].minimum(edge[:, None])[:, None, :, None].expand(-1, 3, -1, SIDE)) + normal(3, SIDE, SIDE) * even(1, 1, 1) * 0.035
    half, left, top = (4 + even(1, 1, 1) * 11), even(1, 1, 1) * SIDE, even(1, 1, 1) * SIDE
    covered = ((line[None, None, None] - left).abs() < half) & ((line[None, None, :, None] - top).abs() < half) & (even(1, 1, 1) < 0.25)
    return torch.where(covered, y[torch.randperm(n, device=x.device)].roll(18, 2), y).clamp(0, 1) * 255


def taught(pictures, goal, spots, groups, chance):
    model = Tongue().to(DEVICE)
    calm = {k: v.clone() for k, v in model.state_dict().items()}
    learner = torch.optim.AdamW(model.parameters(), 1e-3, weight_decay=5e-2)
    pace = torch.optim.lr_scheduler.OneCycleLR(learner, 4e-3, STEPS)
    usual = torch.tensor(USUAL, device=DEVICE)
    for step in range(STEPS):
        batch = torch.from_numpy(np.concatenate([chance.choice(group, count) for group, count in groups])).to(DEVICE)
        wanted, known = goal[batch], spots[batch, 0].isfinite()
        views, told = moved(pictures[batch].float(), torch.where(known[:, None], spots[batch], usual))
        out, guess, maps = model(seen(views))
        loss = (F.binary_cross_entropy_with_logits(out[:, 0], wanted * 0.96 + 0.02, reduction="none") * torch.where(wanted == 0.5, 0.6, 1.0)).mean()
        inside = known & (told.abs().amax(1) < SPAN * 1.05)
        told, guess, maps = told[inside], guess[inside], maps[inside]
        gaps = (told.reshape(-1, 2, 1, 2) - torch.stack([model.spots[None].expand(CELLS, -1), model.spots[:, None].expand(-1, CELLS)], -1).reshape(1, 1, -1, 2)) / (SPAN * 2 / CELLS)
        aim = (-gaps.square().sum(3) / 2).softmax(2)
        loss = loss + 0.15 * -(aim * maps.log_softmax(2)).sum(2).mean() + 1.5 * F.smooth_l1_loss(guess, told, beta=0.1)
        learner.zero_grad()
        loss.backward()
        learner.step()
        pace.step()
        if step % 8 == 7:
            with torch.no_grad():
                for name, value in model.state_dict().items():
                    calm[name] = calm[name] * 0.984 + value * 0.016 if value.dtype.is_floating_point else value.clone()
        if step % 500 == 0:
            print(step, round(loss.item(), 3), flush=True)
    model.load_state_dict(calm)
    return model


def learnt(pictures, numbers, level, hard, tips, chance):
    """pictures: uint8, channels first. tips: number of a photo to its marks."""
    pictures = torch.from_numpy(pictures).to(DEVICE)
    spots = torch.tensor([tips.get(str(int(k)), [np.nan] * 4) for k in numbers], dtype=torch.float32, device=DEVICE)
    goal = torch.from_numpy(level).float().to(DEVICE)
    marked = spots[:, 0].isfinite().cpu().numpy()
    aside = marked & ((spots[:, 0] - spots[:, 2]).abs().cpu().numpy() > 0.35)
    groups = [(np.where(level == 1)[0], 56), (np.where(level == 0.5)[0], 36), (np.where(aside)[0], 20), (np.where((level == 0) & hard)[0], 68), (np.where(level == 0)[0], 96)]
    return Crew([taught(pictures, goal, spots, groups, chance) for _ in range(CREW)]).eval()


def written(crew, out):
    torch.onnx.export(crew.cpu(), torch.zeros(1, 3, SIDE, SIDE), out, input_names=["mouth"], output_names=["tongue"], dynamo=False)


def main(folder, landmarks, out):
    lists = json.loads(Path(__file__).with_suffix(".json").read_text())
    labels = {k: level for name, level in (("out", 1.0), ("tip", 0.5), ("mouths", 0.0)) for k in lists[name]}
    known, chance = set(labels) | set(lists["unclear"]), np.random.default_rng(0)
    plain = [int(k) for k in chance.permutation(70000) if int(k) not in known][:PLAIN]
    net = ort.InferenceSession(landmarks, providers=["CPUExecutionProvider"])
    rows = []
    for k, photo in photos(folder, np.array(sorted([*labels, *plain]))):
        level = labels.get(k, 0.0)
        rows.append((mouth(photo, *(found(net, photo) if level else ALIGNED)), k, level, k in labels))
    pictures, numbers, level, hard = (np.array(v) for v in zip(*rows))
    written(learnt(pictures.transpose(0, 3, 1, 2), numbers, level, hard, lists["tips"], chance), out)


if __name__ == "__main__":
    main(*sys.argv[1:])
