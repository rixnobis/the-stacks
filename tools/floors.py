#!/usr/bin/env python3
"""floors.py <build dir>: reads the floor map of every exported room and fails unless it is flat, on the
ground and clear of the furniture. The engine puts whoever is over a piece of that map at its height, so
one on a bookcase is a place to be lifted to, and never to leave."""
import glob
import os
import re
import struct
import sys

RAW = 4096 / 100            # position units in a metre
HIGHEST = 0.10              # the floor itself comes out at 0.05: the map's own rounding
CLEAR = 0.2                 # metres kept from the furniture: his radius is 0.4, less what the map rounds off corners


def regions(path):
    """[(height at each corner, corners in metres)] of a .splashpack's floor map."""
    d = open(path, "rb").read()
    n, portals = struct.unpack_from("<HH", d, 44)
    found = []
    for o in range(180, len(d) - 8 - 84 * n - 20 * portals, 4):     # it has no offset in the header
        count, links, start, pad = struct.unpack_from("<HHHH", d, o)
        if (count, links, pad) == (n, portals, 0) and start < n and all(3 <= d[o + 87 + 84 * i] <= 8 for i in range(n)):
            found.append(o + 8)
    if not n or len(found) != 1:
        sys.exit(f"{path}: {n} floor regions, found in {len(found)} places: not read")
    out = []
    for i in range(n):
        r = struct.unpack_from("<8i8i3i", d, found[0] + 84 * i)
        corners = [(r[k], r[8 + k]) for k in range(d[found[0] + 84 * i + 79])]
        a, b, c = r[16:]
        out.append(([-(a * x / 4096 + b * z / 4096 + c) / RAW for x, z in corners], [(x / RAW, z / RAW) for x, z in corners]))
    return out


def overlap(poly, x0, z0, x1, z1):
    """Whether a convex polygon reaches into a box: clipped to it, something is left."""
    for axis, at, side in ((0, x0, 1), (0, x1, -1), (1, z0, 1), (1, z1, -1)):
        kept = []
        for p, q in zip(poly, poly[1:] + poly[:1]):
            dp, dq = side * (p[axis] - at), side * (q[axis] - at)
            if dp > 0:
                kept.append(p)
            if (dp > 0) != (dq > 0):
                t = dp / (dp - dq)
                kept.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
        poly = kept
        if len(poly) < 3:
            return False
    return True


def main(build):
    pieces, room = {}, None
    for line in open(os.path.join(build, "project", "spots.lua")).read().split("Pieces = {")[1].splitlines():
        if m := re.match(r"    (\w+) = \{$", line):
            room = pieces.setdefault(m[1], [])
        elif m := re.match(r'        \{ "(.+)", (\S+), (\S+), (\S+), (\S+) \},$', line):
            room.append((m[1], *map(float, m.groups()[1:])))
    names = [line.split(".scene")[0] for line in open(os.path.join(build, "project", "scenes.txt"))]
    bad = checked = 0
    for n, name in enumerate(names):
        if name not in pieces:      # the title: nobody walks there
            continue
        for heights, corners in regions(os.path.join(build, "game", f"scene_{n}.splashpack")):
            checked += 1
            if max(map(abs, heights)) > HIGHEST:
                bad += 1
                print(f"{name}: floor at {max(heights, key=abs):.2f} m by ({corners[0][0]:.1f}, {corners[0][1]:.1f})")
            for piece, x0, z0, x1, z1 in pieces[name]:
                if overlap(corners, x0 - CLEAR, z0 - CLEAR, x1 + CLEAR, z1 + CLEAR):
                    bad += 1
                    print(f"{name}: floor inside or against the {piece}")
    if len(pieces) != 7 or not all(pieces.values()):
        sys.exit(f"only {len(pieces)} rooms with furniture listed")
    print(f"floors: {checked} pieces of floor in {len(pieces)} rooms, {bad} wrong")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
