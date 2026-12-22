"""Every sound in the game, computed: mono 16-bit WAVs at 11025 Hz, which splashedit-ng turns into
SPU ADPCM. Nothing is sampled from anywhere."""

import math
import random
import struct
import wave

RATE = 11025


def tone(seconds, *partials, decay=6.0):
    """Decaying partials: (frequency, level, extra decay)."""
    n = int(RATE * seconds)
    return [sum(a * math.sin(2 * math.pi * f * i / RATE) * math.exp(-(decay + d) * i / RATE)
                for f, a, d in partials) for i in range(n)]


def noise(seconds, seed, low, decay, attack=0.002):
    """Noise through a one-pole low pass (low: 0..1, lower is duller) with an attack and a decay."""
    rnd, y, out = random.Random(seed), 0.0, []
    for i in range(int(RATE * seconds)):
        y += low * (rnd.uniform(-1, 1) - y)
        t = i / RATE
        out.append(y * min(1.0, t / attack) * math.exp(-decay * t))
    return out


def mix(*parts):
    """(offset in seconds, level, samples) laid over each other."""
    out = [0.0] * max(int(o * RATE) + len(s) for o, _, s in parts)
    for o, level, s in parts:
        at = int(o * RATE)
        for i, v in enumerate(s):
            out[at + i] += level * v
    return out


def step(seed, dull=0.22):
    return mix((0, 1.0, noise(0.09, seed, dull, 55)), (0, 0.5, tone(0.09, (82, 1.0, 0), decay=45)),
               (0.045, 0.35, noise(0.05, seed + 1, dull * 1.6, 70)))


def keeper_steps():
    """Two slow heavy steps and the scrape between, to be looped by the game while he is next door."""
    return mix((0, 1.0, mix((0, 1.0, noise(0.2, 5, 0.06, 22)), (0, 0.9, tone(0.2, (58, 1.0, 0), decay=20)))),
               (0.55, 0.8, mix((0, 1.0, noise(0.2, 6, 0.05, 24)), (0, 0.9, tone(0.2, (52, 1.0, 0), decay=20)))),
               (0.22, 0.12, noise(0.26, 7, 0.3, 9, attack=0.08)), (1.0, 0.0, [0.0]))


SOUNDS = {
    "step": lambda: step(1),
    "door": lambda: mix((0, 0.9, noise(0.35, 11, 0.10, 11, attack=0.05)),
                        (0.02, 0.5, tone(0.4, (196, 1.0, 0), (203, 0.8, 0), (311, 0.4, 3), decay=9)),
                        (0.30, 1.0, noise(0.18, 12, 0.08, 28))),
    "locked": lambda: mix((0, 0.8, noise(0.07, 13, 0.35, 50)), (0, 0.5, tone(0.12, (640, 1.0, 0), (1130, 0.5, 8), decay=40)),
                          (0.11, 0.7, noise(0.07, 14, 0.35, 50)), (0.11, 0.4, tone(0.12, (590, 1.0, 0), (1040, 0.5, 8), decay=40))),
    "book": lambda: mix((0, 0.9, noise(0.22, 15, 0.45, 13, attack=0.05)), (0.17, 1.0, noise(0.12, 16, 0.12, 38)),
                        (0.05, 0.25, tone(0.3, (1870, 1.0, 0), (2630, 0.6, 5), decay=14))),
    "key": lambda: mix((0, 0.7, tone(0.5, (1975, 1.0, 0), (2960, 0.6, 3), (4430, 0.3, 8), decay=9)),
                       (0.09, 0.5, tone(0.5, (2217, 1.0, 0), (3320, 0.5, 4), decay=10))),
    "snuff": lambda: mix((0, 0.9, noise(0.5, 17, 0.6, 7, attack=0.01)), (0, 0.4, noise(0.12, 18, 0.1, 30))),
    "bell": lambda: tone(2.4, (131, 0.8, 0), (262, 0.7, 0.6), (311, 0.5, 1.0), (393, 0.4, 1.4), (524, 0.45, 2.0),
                         (786, 0.2, 3.5), decay=1.4),
    "keeper": keeper_steps,
}


def write(path, samples):
    peak = max(abs(v) for v in samples) or 1.0
    data = b"".join(struct.pack("<h", int(v / peak * 27000)) for v in samples)
    with wave.open(path, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes(data)
