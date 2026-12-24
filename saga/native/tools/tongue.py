"""Trains tongue.onnx on faces of FFHQ (huggingface.co/datasets/merkol/ffhq-256). tongue.json lists the photos by number: tongue out, only its tip, and mouths that look like one."""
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
SIDE, ROOM, STEPS, PLAIN, CREW = 64, 1.5, 7000, 16000, 3
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"


class Tongue(nn.Module):
    def __init__(self):
        super().__init__()
        layer = lambda a, b, stride=1: nn.Sequential(nn.Conv2d(a, b, 3, stride, 1, bias=False), nn.BatchNorm2d(b), nn.ReLU())
        self.eye = nn.Sequential(layer(3, 24, 2), layer(24, 32), layer(32, 48, 2), layer(48, 48), layer(48, 72, 2), layer(72, 72), layer(72, 96, 2), nn.Dropout(0.3))
        self.head = nn.Sequential(nn.Linear(96 * 16, 64), nn.ReLU(), nn.Linear(64, 2))

    def forward(self, x):
        x = x / 255
        tone = x.mean((2, 3), keepdim=True)
        spread = ((x - tone) ** 2).mean((1, 2, 3), keepdim=True).sqrt() + 0.03
        return self.head(self.eye((x - x.mean((1, 2, 3), keepdim=True)) / spread).flatten(1))


class Crew(nn.Module):
    """Nets that were taught apart err apart: their mean is surer than any of them."""
    def __init__(self, nets):
        super().__init__()
        self.nets = nn.ModuleList(nets)

    def forward(self, x):
        out, aside = (sum(net(x) for net in self.nets) / len(self.nets)).split(1, 1)
        return torch.cat([torch.sigmoid(out), torch.tanh(aside)], 1)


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


def seen(x):
    """One mouth in many cameras: turned, mirrored, dim, coloured, blurred, cut by the edge of the picture, half covered."""
    n, normal, even = len(x), lambda *k: torch.randn(len(x), *k, device=x.device), lambda *k: torch.rand(len(x), *k, device=x.device)
    flip, turn, scale, skew = torch.where(even() < 0.5, -1.0, 1.0), normal() * 0.16, (1 + normal() * 0.12).clamp(0.7, 1.4) / ROOM, normal() * 0.10
    pose = torch.stack([torch.stack([turn.cos() * scale * flip, -turn.sin() * scale + skew, normal() * 0.07], 1), torch.stack([turn.sin() * scale * flip, turn.cos() * scale * (1 + normal() * 0.08), normal() * 0.08], 1)], 1)
    y = F.grid_sample(x, F.affine_grid(pose, (n, 3, SIDE, SIDE), align_corners=False), padding_mode="border", align_corners=False)
    small = F.interpolate(F.interpolate(y, size=int(np.random.choice([16, 24, 32, 40])), mode="area"), size=SIDE, mode="bilinear")
    y = torch.where(even(1, 1, 1) < 0.5, small, y)
    y = (y / 255).clamp(0, 1) ** torch.exp(normal(1, 1, 1) * 0.42) * torch.exp(normal(3, 1, 1) * 0.12) * torch.exp(normal(1, 1, 1) * 0.15)
    grey, ramp, line = y.mean(1, keepdim=True), torch.linspace(-1, 1, SIDE, device=x.device), torch.arange(SIDE, device=x.device)
    y = (grey + (y - grey) * (0.35 + even(1, 1, 1) * 0.95)) * (1 + normal(1, 1, 1) * 0.18 * ramp + normal(1, 1, 1) * 0.12 * ramp[:, None])
    edge = torch.where(even() < 0.45, (26 + even() * 38).long(), SIDE - 1)
    y = y.gather(2, line[None].minimum(edge[:, None])[:, None, :, None].expand(-1, 3, -1, SIDE)) + normal(3, SIDE, SIDE) * even(1, 1, 1) * 0.035
    half, left, top = (4 + even(1, 1, 1) * 13), even(1, 1, 1) * SIDE, even(1, 1, 1) * SIDE
    covered = ((line[None, None, None] - left).abs() < half) & ((line[None, None, :, None] - top).abs() < half) & (even(1, 1, 1) < 0.25)
    return torch.where(covered, y[torch.randperm(n, device=x.device)].roll(20, 2), y).clamp(0, 1) * 255, flip


def taught(pictures, goal, aside, groups, chance):
    model = Tongue().to(DEVICE)
    calm = {k: v.clone() for k, v in model.state_dict().items()}
    learner = torch.optim.AdamW(model.parameters(), 1e-3, weight_decay=5e-2)
    pace = torch.optim.lr_scheduler.OneCycleLR(learner, 4e-3, STEPS)
    for step in range(STEPS):
        batch = torch.from_numpy(np.concatenate([chance.choice(group, count) for group, count in groups])).to(DEVICE)
        views, flip = seen(pictures[batch])
        (out, side), wanted, told = model(views).unbind(1), goal[batch], aside[batch] * flip
        loss = (F.binary_cross_entropy_with_logits(out, wanted * 0.96 + 0.02, reduction="none") * torch.where(wanted == 0.5, 0.6, 1.0)).mean()
        known = told.isfinite()
        if known.any():
            loss = loss + 0.5 * F.smooth_l1_loss(side[known].tanh(), told[known], beta=0.2)
        learner.zero_grad()
        loss.backward()
        learner.step()
        pace.step()
        with torch.no_grad():
            for name, value in model.state_dict().items():
                calm[name] = calm[name] * 0.998 + value * 0.002 if value.dtype.is_floating_point else value
        if step % 500 == 0:
            print(step, round(loss.item(), 3), flush=True)
    model.load_state_dict(calm)
    return model


def main(folder, landmarks, out):
    lists = json.loads(Path(__file__).with_suffix(".json").read_text())
    labels = {k: level for name, level in (("out", 1.0), ("tip", 0.5), ("mouths", 0.0)) for k in lists[name]}
    known, chance = set(labels) | set(lists["unclear"]), np.random.default_rng(0)
    plain = [int(k) for k in chance.permutation(70000) if int(k) not in known][:PLAIN]
    net = ort.InferenceSession(landmarks, providers=["CPUExecutionProvider"])
    rows = []
    for k, photo in photos(folder, np.array(sorted([*labels, *plain]))):
        level = labels.get(k, 0.0)
        rows.append((mouth(photo, *(found(net, photo) if level else ALIGNED)), level, k in labels, lists["aside"].get(str(k), np.nan)))
    pictures, level, hard, aside = (np.array(v) for v in zip(*rows))
    pictures = torch.from_numpy(pictures).permute(0, 3, 1, 2).float().to(DEVICE)
    goal, aside = torch.from_numpy(level).float().to(DEVICE), torch.from_numpy(aside).float().to(DEVICE)
    groups = [(np.where(level == 1)[0], 56), (np.where(level == 0.5)[0], 36), (np.where((level == 0) & hard)[0], 68), (np.where(level == 0)[0], 96)]
    crew = Crew([taught(pictures, goal, aside, groups, chance) for _ in range(CREW)])
    torch.onnx.export(crew.eval().cpu(), torch.zeros(1, 3, SIDE, SIDE), out, input_names=["mouth"], output_names=["tongue"], dynamo=False)


if __name__ == "__main__":
    main(*sys.argv[1:])
