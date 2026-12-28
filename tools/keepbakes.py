#!/usr/bin/env python3
"""keepbakes.py <baked project> <new project>: carries the baked cameras over to a project that
gen/stacks.py has just written, when nothing they show has changed (meshes, textures, and the objects
with a mesh, a light or a camera; the lid of a room's furniture is never drawn). Exits 1, naming what changed, when they need baking again."""
import filecmp
import json
import os
import shutil
import sys

WALKERS = ("archivist.mesh", "keeper.mesh")      # drawn by the console, over the bake
old, new = sys.argv[1], sys.argv[2]


def shown(objects):
    """What a bake can see, with the bakes themselves left out."""
    out = []
    for o in objects:
        if o["name"] == "lid":
            continue
        parts = [dict(c, bake=None, layers=None) if c["type"] == "fixedCamera" else c for c in o["components"]
                 if c["type"] in ("mesh", "light", "fixedCamera")]
        if parts:
            if any(c.get("mesh", "").endswith(WALKERS) for c in parts):
                continue
            out.append((o["name"], o["transform"], o.get("startActive", True), parts))
    return out


for d in ("meshes", "textures"):
    names, before = (sorted(f for f in os.listdir(os.path.join(p, d)) if not f.endswith("_lid.mesh") and f not in WALKERS) for p in (new, old))
    if names != before:
        sys.exit(f"{d}/ has other files: bake again")
    _, changed, _ = filecmp.cmpfiles(os.path.join(old, d), os.path.join(new, d), names, shallow=False)
    if changed:
        sys.exit(f"{d}/{changed[0]} changed: bake again")
for name in sorted(f for f in os.listdir(new) if f.endswith(".scene")):
    a, b = (json.load(open(os.path.join(p, name))) for p in (old, new))
    if shown(a["objects"]) != shown(b["objects"]) or a["settings"]["ambient"] != b["settings"]["ambient"]:
        sys.exit(f"{name}: the room changed, bake again")
    bakes = {o["name"]: c["bake"] for o in a["objects"] for c in o["components"] if c["type"] == "fixedCamera"}
    for o in b["objects"]:
        for c in o["components"]:
            if c["type"] == "fixedCamera":
                c["bake"] = bakes[o["name"]]
    with open(os.path.join(new, name), "w") as f:
        json.dump(b, f, indent=2)
        f.write("\n")
shutil.copytree(os.path.join(old, "bakes"), os.path.join(new, "bakes"))
