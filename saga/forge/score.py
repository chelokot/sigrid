import json
import sys

import numpy as np
from scipy import signal
from scipy.io import wavfile

RATE = 48000
SHOTS = [("eyes", 5.6), ("craft", 3.2), ("boots", 2.6), ("walk", 5.2), ("run", 4.2), ("leap", 3.8), ("axe", 4.6), ("orbit", 5.0), ("play", 7.0), ("fire", 5.4), ("aurora", 7.6)]
START = dict(zip([n for n, _ in SHOTS], np.cumsum([0] + [l for _, l in SHOTS[:-1]])))
LENGTH = dict(SHOTS)
TOTAL = sum(LENGTH.values()) + 0.6
N = int(TOTAL * RATE)
rng = np.random.default_rng(11)
dry, wet = np.zeros((N, 2)), np.zeros((N, 2))


def seconds(length):
    return np.arange(int(length * RATE)) / RATE


def put(sound, at, gain=1.0, pan=0.0, room=0.3):
    i = int(at * RATE)
    j = max(0, -i)
    piece = sound[j:j + N - max(i, 0)] * gain
    i = max(i, 0)
    angle = (pan + 1) * np.pi / 4
    for c, k in enumerate((np.cos(angle), np.sin(angle))):
        dry[i:i + len(piece), c] += piece * k * (1 - room) * 1.2
        wet[i:i + len(piece), c] += piece * k * room


def band(x, low, high, order=2):
    return signal.sosfilt(signal.butter(order, [low, high], "band", fs=RATE, output="sos"), x)


def low_pass(x, f, order=2):
    return signal.sosfilt(signal.butter(order, f, fs=RATE, output="sos"), x)


def swell(t, rise, fall):
    return np.clip(t / rise, 0, 1) ** 1.5 * np.clip((t[-1] - t) / fall, 0, 1) ** 1.2


def drum(tone=52, decay=0.55, snap=0.5):
    t = seconds(1.6)
    sweep = tone * (1 + 1.1 * np.exp(-t * 32))
    body = np.sin(2 * np.pi * np.cumsum(sweep) / RATE) * np.exp(-t / decay * 2.4)
    second = np.sin(2 * np.pi * np.cumsum(sweep * 1.59) / RATE) * np.exp(-t / decay * 5) * 0.35
    skin = band(rng.standard_normal(len(t)), 180, 2400) * np.exp(-t * 55) * snap
    return np.tanh((body + second + skin) * 1.6)


def bowed(frequency, length, bright=1.0, rise=0.25, fall=0.5):
    t = seconds(length)
    vibrato = 1 + 0.0045 * np.sin(2 * np.pi * 5.1 * t + rng.random() * 6) * np.clip(t / 0.6, 0, 1) + 0.0012 * low_pass(rng.standard_normal(len(t)), 6) * 25
    phase = np.cumsum(frequency * vibrato) / RATE
    tone = sum(((phase * d) % 1 - 0.5) for d in (1.0, 1.0032)) + 0.35 * ((phase * 2.001) % 1 - 0.5)
    tone = tone + 0.10 * band(rng.standard_normal(len(t)), 900, 5200)
    shaped = 0.55 * band(tone, 240, 620) + 0.8 * band(tone, 700, 1300) * bright + 0.45 * band(tone, 2100, 3300) * bright + 0.5 * low_pass(tone, 260)
    return shaped * swell(t, rise, fall)


def voices(frequency, length, vowel=(430, 820, 2500), rise=0.9, fall=1.2, count=7):
    t = seconds(length)
    out = np.zeros(len(t))
    for _ in range(count):
        drift = 1 + 0.004 * rng.standard_normal() + 0.004 * np.sin(2 * np.pi * (4.6 + rng.random()) * t + rng.random() * 6)
        out += signal.sawtooth(2 * np.pi * np.cumsum(frequency * drift) / RATE + rng.random() * 6)
    out += 0.5 * band(rng.standard_normal(len(t)), 300, 3000)
    out = band(out, vowel[0] * 0.75, vowel[0] * 1.3) + 0.7 * band(out, vowel[1] * 0.85, vowel[1] * 1.18) + 0.22 * band(out, vowel[2] * 0.9, vowel[2] * 1.1)
    return out / count * 2.4 * swell(t, rise, fall)


def horn(frequency, length):
    t = seconds(length)
    force = np.clip(t / 0.35, 0, 1) * np.clip((t[-1] - t) / 0.9, 0, 1)
    phase = 2 * np.pi * np.cumsum(frequency * (0.965 + 0.035 * np.clip(t / 0.22, 0, 1)) * (1 + 0.003 * np.sin(2 * np.pi * 4.2 * t))) / RATE
    return sum(np.sin(k * phase) * force ** (0.7 + 0.28 * k) / k ** 0.75 for k in range(1, 15)) * 0.4


def crunch(force=1.0):
    t = seconds(0.34)
    grains = np.zeros(len(t))
    for at in rng.random(70) ** 1.6 * 0.22:
        i = int(at * RATE)
        n = min(len(t) - i, int(0.004 * RATE + rng.random() * 0.012 * RATE))
        grains[i:i + n] += rng.standard_normal(n) * np.exp(-np.arange(n) / n * 4) * rng.random()
    return (band(grains, 700, 5200) * np.exp(-t * 9) + 0.9 * low_pass(rng.standard_normal(len(t)), 130) * np.exp(-t * 30) * 4) * force


def whoosh(length, low=300, high=2600):
    t = seconds(length)
    noise = rng.standard_normal(len(t))
    shape = np.exp(-((t / length - 0.62) / 0.17) ** 2)
    return (band(noise, low, high * 0.5) * shape + band(noise, high * 0.5, high) * shape ** 3) * 0.8


def impact():
    t = seconds(2.6)
    boom = np.sin(2 * np.pi * np.cumsum(34 + 70 * np.exp(-t * 18)) / RATE) * np.exp(-t * 2.2)
    crack = band(rng.standard_normal(len(t)), 500, 7000) * np.exp(-t * 26)
    ring = sum(np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, d in ((1240, 6), (2210, 9), (3370, 13))) * 0.10
    return np.tanh(1.8 * boom + 0.9 * crack + ring)


def note(semitones):
    return 146.83 * 2 ** (semitones / 12)


wind = rng.standard_normal((N, 2))
clock = np.arange(N) / RATE
gust = np.interp(clock, np.arange(0, TOTAL + 1, 0.9), 0.35 + 0.65 * rng.random(len(np.arange(0, TOTAL + 1, 0.9))))
for c in range(2):
    dry[:, c] += (band(wind[:, c], 180, 520) * 0.16 + band(wind[:, c], 700, 1500) * 0.045 * gust) * gust

for name, notes in (("eyes", (-12, -5)), ("craft", (-12, -5)), ("boots", (-12, -5)), ("walk", (-12, -5)), ("run", (-12, 0)), ("leap", (-16, -4)), ("axe", (-14, -2)), ("orbit", (-12, -5)), ("play", (-12, 0)), ("fire", (-12, -5)), ("aurora", (-12, -5))):
    for k, semitone in enumerate(notes):
        put(bowed(note(semitone), LENGTH[name] + 0.7, bright=0.35, rise=0.35 if name != "eyes" else 1.4, fall=0.7), START[name] - 0.05, 0.30 - 0.08 * k, (-0.3, 0.3)[k], 0.35)

for beat in (0.15, 0.55, 2.05, 2.45, 3.35, 3.75):
    put(drum(46, 0.32, 0.05), beat, 0.42, 0, 0.35)
put(impact(), 1.12, 0.42, 0, 0.6)

chords = {"walk": (0, 3, 7), "run": (0, 3, 7), "leap": (-4, 0, 3), "axe": (-2, 2, 5), "orbit": (0, 3, 7), "play": (-4, 0, 3), "aurora": (0, 7, 12)}
for name, chord in chords.items():
    for k, semitone in enumerate(chord):
        put(voices(note(semitone), LENGTH[name] + 0.9, vowel=(560, 900, 2600) if name in ("leap", "aurora") else (420, 780, 2500), rise=0.5, fall=0.9), START[name] - 0.1, 0.30 if name in ("leap", "aurora") else 0.17, (-0.6, 0.0, 0.6)[k], 0.55)
half = START["play"] + LENGTH["play"] / 2
for k, semitone in enumerate((-2, 2, 5)):
    put(voices(note(semitone), LENGTH["play"] / 2 + 0.5, rise=0.4, fall=0.8), half, 0.20, (-0.6, 0.0, 0.6)[k], 0.55)

phrases = {"craft": [(0, 1, 0), (1, 1, 3), (2, 1, 2), (3, 3, 0)], "walk": [(0, 2, 7), (2, 1, 5), (3, 1, 3), (4, 2, 5), (6, 1, 2), (7, 3, 0)], "orbit": [(0, 2, 12), (2, 1, 10), (3, 1, 7), (4, 2, 8), (6, 1, 5), (7, 3, 7)],
           "play": [(0, 1, 7), (1, 1, 8), (2, 2, 10), (4, 1, 8), (5, 1, 7), (6, 1, 3), (7, 1, 5), (8, 2, 7), (10, 1, 5), (11, 1, 3), (12, 2, 2)], "fire": [(0.5, 3, 0), (3.5, 1.5, 3), (5, 1, 2), (6, 4, -2)], "aurora": [(1, 3, 7), (4, 2, 10), (6, 5, 12)]}
beats = {name: length / max(1, round(length / 0.52)) for name, length in SHOTS}
for name, phrase in phrases.items():
    for at, length, semitone in phrase:
        put(bowed(note(semitone + (12 if name != "fire" else 0)), length * beats[name] + 0.28, rise=0.09, fall=0.26), START[name] + at * beats[name], 0.42 if name != "fire" else 0.5, 0.15, 0.42)

patterns = {"boots": "X..x", "walk": "X..xX.x.", "run": "X.xxX.xx", "orbit": "X..xX.xx", "play": "X.xxX.xx"}
for name, pattern in patterns.items():
    step = beats[name] / 2
    for i in range(int(round(LENGTH[name] / step))):
        hit = pattern[i % len(pattern)]
        if hit == "X":
            put(drum(50, 0.60, 0.55), START[name] + i * step, 0.80, 0, 0.30)
        elif hit == "x":
            put(drum(84, 0.24, 0.75), START[name] + i * step, 0.40, (-0.5, 0.5)[i % 2], 0.30)
for name in ("walk", "run", "leap", "axe", "orbit", "play"):
    put(drum(42, 0.95, 0.8), START[name], 1.0, 0, 0.45)
for i in range(6):
    put(drum(84 + i * 3, 0.2, 0.8), START["leap"] - 0.45 + i * 0.075, 0.16 + 0.06 * i, 0.3 * (-1) ** i, 0.3)

events = json.load(open(sys.argv[1]))
for name, kind, t in events:
    put(crunch({"boots": 1.0, "walk": 0.55, "run": 0.8, "leap": 1.2, "play": 0.6}.get(name, 0.35)), START[name] + t, 0.55, rng.uniform(-0.2, 0.2), 0.10)
put(whoosh(1.5, 160, 1500), START["leap"] + 0.0, 0.55, 0, 0.4)
strike = START["axe"] + 1.62
put(whoosh(1.15, 220, 3200), strike - 0.80, 0.9, -0.2, 0.35)
put(impact(), strike, 0.95, 0, 0.45)
put(whoosh(0.5, 300, 2800), START["play"] + 5.85, 0.5, -0.1, 0.25)
put(impact(), START["play"] + 6.19, 0.5, 0, 0.35)

t = seconds(LENGTH["fire"] + 0.8)
flame = low_pass(rng.standard_normal(len(t)), 320) * 0.9 * (0.7 + 0.3 * np.sin(t * 9) * np.sin(t * 5.3))
for at in rng.random(120) * LENGTH["fire"]:
    i = int(at * RATE)
    n = int(rng.uniform(0.001, 0.007) * RATE)
    flame[i:i + n] += rng.standard_normal(n) * rng.random() ** 2 * 2.2
put(band(flame, 60, 7000) * swell(t, 0.3, 0.7), START["fire"], 0.30, -0.2, 0.12)

put(horn(note(-12), 3.6), START["aurora"] + 0.25, 0.42, -0.25, 0.60)
put(horn(note(-5), 3.4), START["aurora"] + 0.40, 0.26, 0.3, 0.60)
put(horn(note(0), 3.4), START["aurora"] + 3.75, 0.36, 0.1, 0.60)
for at, gain in ((0.0, 1.0), (1.9, 0.6), (3.75, 1.1), (3.9, 0.4)):
    put(drum(40, 1.1, 0.6), START["aurora"] + at, gain, 0, 0.5)
put(impact(), START["aurora"] + 3.75, 0.55, 0, 0.6)

t = seconds(3.4)
room = rng.standard_normal((len(t), 2)) * np.exp(-t * 2.0)[:, None]
room = np.stack([low_pass(room[:, c], 4200) for c in range(2)], 1)
room /= np.sqrt((room ** 2).sum(0))
echo = np.stack([signal.fftconvolve(wet[:, c], room[:, c])[:N] for c in range(2)], 1)
mix = dry + echo * 1.05
mix = np.stack([signal.sosfilt(signal.butter(2, 28, "high", fs=RATE, output="sos"), mix[:, c]) for c in range(2)], 1)
mix += np.stack([1.1 * band(mix[:, c], 380, 9000) - 0.38 * low_pass(mix[:, c], 130) for c in range(2)], 1)
envelope = np.sqrt(low_pass((mix ** 2).mean(1), 5, 1).clip(1e-8))
mix *= (np.maximum(envelope, 0.05) / np.median(envelope))[:, None] ** -0.32
mix = np.tanh(mix / np.percentile(np.abs(mix), 99.6) * 0.95) * 0.89
mix *= np.interp(clock, [0, 0.08, TOTAL - 1.3, TOTAL], [0, 1, 1, 0])[:, None]
wavfile.write(sys.argv[2], RATE, (mix * 32767).astype(np.int16))
print("score", TOTAL, "s, peak", np.abs(mix).max().round(3), "rms", np.sqrt((mix ** 2).mean()).round(3))
