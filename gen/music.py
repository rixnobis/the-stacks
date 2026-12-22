"""The night music, as a FastTracker module. Every note and every sample is computed here, so there
is nothing to license.

    python3 gen/music.py out.xm

D minor, eight bars of slow harmony played four ways: harp alone, then the celesta over it, then a
bare stretch with only the drone and a far bell, then both together. It loops after about 77 seconds.
"""

import math
import random
import struct
import sys

ROWS, BAR = 64, 16
DRONE, PAD, PAD2, HARP, HARP_ECHO, BELL, BELL_ECHO = range(7)
CHANNELS = 7
NAMES = ["C-", "C#", "D-", "D#", "E-", "F-", "F#", "G-", "G#", "A-", "A#", "B-"]
OFF = 97

# ---------------------------------------------------------------- samples: 8-bit, C-4 at 8363 Hz is
# 32 samples a cycle


def loud(samples, level=120):
    peak = max(abs(v) for v in samples)
    return [int(v / peak * level) for v in samples]


def wavetable(cycles, *partials):
    """A loop of `cycles` cycles; partials are (cycles in the loop, level), so a partial a cycle or two
    off a harmonic beats slowly against it and the loop still joins up."""
    n = cycles * 32
    return loud([sum(a * math.sin(2 * math.pi * c * i / n + c) for c, a in partials) for i in range(n)], 100)


def pluck(n, period=32, seed=3, damp=0.496):
    """Karplus-Strong: a string. Each pass averages a sample with both its neighbours; averaging it with
    only one would shorten the string by half a sample, 27 cents sharp at this length."""
    rnd = random.Random(seed)
    string = [rnd.uniform(-1, 1) for _ in range(period)]
    string = [(string[i] + string[i - 1] + string[i - 2]) / 3 for i in range(period)]
    out = [string[-1]] + string
    while len(out) <= n:
        out.append(damp * (out[-period] + 0.5 * (out[-period - 1] + out[1 - period])))
    return loud([v * min(1.0, (n - i) / 400) for i, v in enumerate(out[1:n + 1])])


def celesta(n):
    out = []
    for i in range(n):
        t = i / 32
        out.append((math.sin(2 * math.pi * t) + 0.45 * math.sin(2 * math.pi * 4 * t) * math.exp(-i / 500)
                    + 0.2 * math.sin(2 * math.pi * 6.27 * t) * math.exp(-i / 220)) * math.exp(-i / 1500) * min(1.0, (n - i) / 400))
    return loud(out)


# ---------------------------------------------------------------- the file


def instrument(name, pcm, loop=False, vol=64, volenv=(), sustain=None, fade=0, vibrato=(0, 0, 0, 0)):
    points = b"".join(struct.pack("<HH", *p) for p in volenv).ljust(48, b"\0")
    kind = (1 if volenv else 0) | (2 if sustain is not None else 0)
    head = struct.pack("<I", 263) + name.encode().ljust(22, b"\0") + b"\0" + struct.pack("<HI", 1, 40) + bytes(96)
    head += points + bytes(48) + bytes([len(volenv), 0, sustain or 0, 0, 0, 0, 0, 0, kind, 0, *vibrato])
    head += struct.pack("<H", fade) + bytes(22)
    head += struct.pack("<IIIBbBBbB", len(pcm), 0, len(pcm) if loop else 0, vol, 0, 1 if loop else 0, 128, 0, 0)
    head += name.encode().ljust(22, b"\0")
    data, last = bytearray(), 0
    for v in pcm:
        data.append((v - last) & 255)
        last = v
    return head + bytes(data)


def pattern(cells):
    out = bytearray()
    for r in range(ROWS):
        for c in range(CHANNELS):
            cell = cells.get((r, c), (0, 0, 0, 0, 0))
            out.append(0x80 | sum(1 << i for i, v in enumerate(cell) if v))
            out.extend(v for v in cell if v)
    return struct.pack("<IBHH", 9, 0, ROWS, len(out)) + bytes(out)


def note(name):
    return NAMES.index(name[:2]) + 12 * int(name[2]) + 1


# ---------------------------------------------------------------- the piece

# a bar each: the drone, the two pad voices, and the harp's figure
HARMONY = [
    ("D-2", "F-4", "A-4", ["D-3", "A-3", "D-4", "F-4", "A-4", "F-4", "D-4", "A-3"]),
    ("A#1", "F-4", "A#4", ["A#2", "F-3", "A#3", "D-4", "F-4", "D-4", "A#3", "F-3"]),
    ("G-1", "D-4", "A#4", ["G-2", "D-3", "G-3", "A#3", "D-4", "A#3", "G-3", "D-3"]),
    ("A-1", "E-4", "A-4", ["A-2", "E-3", "A-3", "D-4", "E-4", "C#4", "A-3", "E-3"]),
    ("D-2", "F-4", "A-4", ["D-3", "A-3", "D-4", "F-4", "A-4", "F-4", "D-4", "A-3"]),
    ("F-1", "C-4", "A-4", ["F-2", "C-3", "F-3", "A-3", "C-4", "A-3", "F-3", "C-3"]),
    ("D#2", "G-4", "A#4", ["D#3", "A#3", "D#4", "G-4", "A#4", "G-4", "D#4", "A#3"]),
    ("A-1", "E-4", "C#5", ["A-2", "E-3", "A-3", "C#4", "E-4", "G-4", "E-4", "C#4"]),
]
# the celesta: (row in the eight bars, note)
TUNE = [(0, "A-5"), (6, "D-6"), (8, "C-6"), (12, "A-5"), (16, "A#5"), (22, "F-5"), (24, "D-5"), (32, "G-5"), (38, "A#5"),
        (40, "A-5"), (44, "G-5"), (48, "E-5"), (56, "C#5"), (64, "D-5"), (70, "F-5"), (72, "A-5"), (80, "C-6"),
        (86, "A-5"), (88, "F-5"), (96, "G-5"), (102, "D#5"), (104, "A#4"), (112, "A-4"), (118, "C#5"), (120, "E-5")]


def half(first_bar, harp, tune, bell):
    """Four bars from `first_bar` of the harmony, as one pattern."""
    cells = {}

    def put(r, c, n, inst, vol, pan):
        if 0 <= r < ROWS:
            cells[(r, c)] = (n, inst, 0x10 + vol, 8, pan)    # effect 8: set panning

    for b in range(4):
        drone, low, high, figure = HARMONY[first_bar + b]
        at = b * BAR
        put(at, DRONE, note(drone), 1, 44, 128)
        put(at, PAD, note(low), 2, 26, 88)
        put(at, PAD2, note(high), 2, 22, 168)
        if harp:
            for k, n in enumerate(figure):
                swell = (0, 6, 3, 8, 12, 7, 4, 2)[k]
                put(at + 2 * k, HARP, note(n), 3, 30 + swell, 104)
                put(at + 2 * k + 3, HARP_ECHO, note(n), 3, 10 + swell // 3, 196)
    if tune:
        for r, n in TUNE:
            r -= first_bar * BAR
            put(r, BELL, note(n), 4, 38, 144)
            put(r + 3, BELL_ECHO, note(n), 4, 14, 48)
    if bell:            # the far bell, twice, low and late
        put(20, BELL, note("D-4"), 4, 30, 200)
        put(52, BELL, note("A-3"), 4, 22, 200)
    return pattern(cells)


def write(path):
    instruments = [
        instrument("drone", wavetable(16, (16, 1.0), (32, 0.35), (33, 0.05), (48, 0.12)), True, 64,
                   [(0, 0), (30, 64), (110, 40), (300, 34)], 3, 900),
        instrument("pad", wavetable(64, (64, 1.0), (65, 0.17), (128, 0.4), (129, 0.09), (192, 0.18), (257, 0.03)), True, 64,
                   [(0, 0), (48, 58), (96, 64)], 2, 700, (0, 60, 3, 6)),
        instrument("harp", pluck(5200)),
        instrument("celesta", celesta(5200)),
    ]
    patterns = [half(0, True, False, False), half(4, True, False, False), half(0, True, True, False),
                half(4, True, True, False), half(0, False, False, True), half(4, False, False, True)]
    orders = [0, 1, 2, 3, 4, 5, 2, 3]
    head = b"Extended Module: " + b"the stacks: night".ljust(20, b"\0") + b"\x1a" + b"gen/music.py".ljust(20, b"\0")
    head += struct.pack("<HIHHHHHHHH", 0x0104, 276, len(orders), 0, CHANNELS, len(patterns), len(instruments), 1, 6, 100)
    with open(path, "wb") as f:
        f.write(head + bytes(orders).ljust(256, b"\0") + b"".join(patterns) + b"".join(instruments))


if __name__ == "__main__":
    write(sys.argv[1])
