#!/usr/bin/env python3
"""tops.py <project>: puts the tops of the furniture into the depth of its baked cameras.

The bake leaves everything flat that looks up out of the depth, because a floor must never hide the feet on
it. That takes the tops of tables and bookcases out as well, and whoever walked behind a table was drawn
over it. Nobody stands on these, so they go back in. Only pixels without a depth change: running it twice
is the same as once."""
import json
import os
import struct
import sys

W, H = 320, 240


def read(path):
    with open(path) as f:
        return json.load(f)


def tops(project, scene):
    """The triangles that look up, off the floor, of what the scene draws and nobody can stand on."""
    out = []
    for o in scene["objects"]:
        kinds = {c["type"]: c for c in o["components"]}
        if "mesh" not in kinds or not o.get("startActive", True) or {"script", "agent"} & set(kinds):
            continue
        at, mesh = o["transform"]["position"], read(os.path.join(project, kinds["mesh"]["mesh"]))
        p, n = mesh["positions"], mesh["normals"]
        for idx in mesh["submeshes"]:
            for t in range(0, len(idx), 3):
                tri = idx[t:t + 3]
                if all(n[3 * i + 1] > 0.7 for i in tri) and min(p[3 * i + 1] for i in tri) + at[1] > 0.1:
                    out.append([[p[3 * i + k] + at[k] for k in range(3)] for i in tri])
    return out


def fill(depth, camera, h, scale, triangles):
    """Draws the triangles where there is no depth, the nearest one winning. How many pixels got one."""
    (x, y, z, w), at = camera["rotation"], camera["position"]
    right = (1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w))
    up = (2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w))
    ahead = (2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y))
    new = {}
    for tri in triangles:
        q = []
        for v in tri:
            d = [v[k] - at[k] for k in range(3)]
            far = sum(a * b for a, b in zip(ahead, d))
            if far < 0.1:
                break
            q.append((W / 2 + h * sum(a * b for a, b in zip(right, d)) / far,
                      H / 2 - h * sum(a * b for a, b in zip(up, d)) / far, 1 / far))
        if len(q) < 3:
            continue
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = q
        area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if abs(area) < 1e-6:
            continue
        for j in range(max(0, int(min(ay, by, cy))), min(H, int(max(ay, by, cy)) + 1)):
            for i in range(max(0, int(min(ax, bx, cx))), min(W, int(max(ax, bx, cx)) + 1)):
                if depth[j * W + i]:
                    continue
                u, v = i + 0.5, j + 0.5
                b = ((u - ax) * (cy - ay) - (cx - ax) * (v - ay)) / area
                c = ((bx - ax) * (v - ay) - (u - ax) * (by - ay)) / area
                if b < 0 or c < 0 or b + c > 1:
                    continue
                far = round(4096 / scale / (az + b * (bz - az) + c * (cz - az)))
                new[j * W + i] = min(far, new.get(j * W + i, far))
    for i, far in new.items():
        depth[i] = far
    # the line where a top meets a side can fall between the two: it goes to the farther one
    for i in range(W + 1, W * H - W - 1):
        for step in (1, W):
            if not depth[i] and depth[i - step] and depth[i + step] and (i - step in new or i + step in new):
                depth[i] = max(depth[i - step], depth[i + step])
    return len(new)


def main(project):
    for name in sorted(f for f in os.listdir(project) if f.endswith(".scene")):
        scene = read(os.path.join(project, name))
        flat = tops(project, scene)
        for o in scene["objects"]:
            for c in o["components"]:
                if c["type"] == "fixedCamera" and c["bake"]:
                    path = os.path.join(project, os.path.splitext(c["bake"])[0] + ".depth")
                    with open(path, "rb") as f:
                        depth = list(struct.unpack(f"<{W * H}H", f.read()))
                    n = fill(depth, o["transform"], c["h"], scene["settings"]["gteScaling"], flat)
                    with open(path, "wb") as f:
                        f.write(struct.pack(f"<{W * H}H", *depth))
                    print(f"tops: {o['name']}: {n} pixels")


if __name__ == "__main__":
    main(sys.argv[1])
