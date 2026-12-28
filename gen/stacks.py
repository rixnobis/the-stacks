#!/usr/bin/env python3
"""Writes The Stacks' splashedit-ng project.

    python3 gen/stacks.py [out_dir]     (default: project/)

The output is an ordinary splashedit-ng project: .scene and .mesh files, PNG textures and Lua
scripts. splashedit-ng bakes the fixed cameras and its exporter builds the game; nothing here
writes a splashpack.

Scene 0 is the title. Every other scene is one block, a kind of room, and the running game uses
it for each room of that kind on tonight's floor. The scenes are listed in out_dir/scenes.txt, in
order, and what the game needs to know about the blocks is written to scripts/floor.lua.
"""

import json
import math
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import rooms  # noqa: E402
import music  # noqa: E402
import sounds  # noqa: E402
import books  # noqa: E402
from craft import GTE_SCALING, PLAYER_HEIGHT, TEXTURES, Mesh, mesh_c, obj, png, raw  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The nights, one floor each. candle: seconds of it at the start. round: seconds the keeper gives a room.
NIGHTS = [
    {"rooms": 8, "locks": 1, "books": 3, "candle": 480, "round": 28},
    {"rooms": 10, "locks": 2, "books": 5, "candle": 540, "round": 25},
    {"rooms": 13, "locks": 3, "books": 7, "candle": 540, "round": 22},
    {"rooms": 15, "locks": 3, "books": 7, "candle": 480, "round": 18},
]


def text(name, rect, anchor, value, colour=(0.92, 0.88, 0.78)):
    return {"type": "text", "name": name, "visible": True, "rect": rect, "anchorMin": anchor, "anchorMax": anchor,
            "color": list(colour), "text": value, "font": None}


def box(name, rect, low, high, colour=(0.05, 0.04, 0.06)):
    return {"type": "box", "name": name, "visible": True, "rect": rect, "anchorMin": low, "anchorMax": high,
            "color": list(colour)}


def canvas(name, order, elements, visible=False):
    return {"name": name, "visible": visible, "sortOrder": order, "defaultFont": None, "elements": elements}


GOLD = (0.95, 0.76, 0.36)
CANVASES = [
    canvas("hud", 0, [text("books", [12, 10, 120, 16], [0, 0], ""),
                      text("candle", [264, 10, 50, 16], [0, 0], "", GOLD),
                      text("keys", [12, 27, 200, 16], [0, 0], "", GOLD)]),
    canvas("prompt", 1, [text("line", [12, -20, 100, 16], [0, 1], "X  Use", GOLD)]),
    canvas("message", 2, [box("back", [0, -46, 0, 22], [0, 1], [1, 1]),
                          text("line", [16, -42, 290, 16], [0, 1], "")]),
    canvas("book", 3, [box("back", [0, 78, 0, 100], [0, 0], [1, 0]),
                       text("title", [16, 86, 290, 16], [0, 0], "", GOLD),
                       text("line1", [16, 106, 290, 16], [0, 0], ""),
                       text("line2", [16, 122, 290, 16], [0, 0], ""),
                       text("line3", [16, 138, 290, 16], [0, 0], ""),
                       text("close", [16, 157, 290, 16], [0, 0], "X  Close", (0.6, 0.6, 0.65))]),
    canvas("ending", 4, [box("back", [0, 88, 0, 64], [0, 0], [1, 0]),
                         text("line", [16, 98, 290, 16], [0, 0], "Every book is home.", GOLD),
                         text("more", [16, 114, 290, 16], [0, 0], "The bell will ring all the same."),
                         text("again", [16, 130, 290, 16], [0, 0], "Press Start", (0.6, 0.6, 0.65))]),
]
TITLE = [canvas("title", 0, [box("back", [0, -68, 0, 60], [0, 1], [1, 1]),
                             text("name", [16, 24, 290, 16], [0, 0], "T H E   S T A C K S", GOLD),
                             text("line", [16, 44, 290, 16], [0, 0], "Shelve the chained books by dawn."),
                             text("night", [16, -62, 290, 16], [0, 1], ""),
                             text("size", [16, -46, 290, 16], [0, 1], ""),
                             text("start", [16, -30, 290, 16], [0, 1], "Press Start", (0.7, 0.7, 0.75))], True)]


ICONS = ["icons/icon1.png", "icons/icon2.png"]


def icon(lit):
    """The save's icon: a chained book with a candle on it, whose flame flickers."""
    def pixel(x, y):
        if 8 <= y <= 13 and 2 <= x <= 13:
            return (120, 34, 30) if y in (8, 13) or x < 4 else (226, 214, 180) if y % 2 else (190, 176, 140)
        if 5 <= y < 8 and x in (7, 8):
            return (236, 228, 206)
        if 2 <= y < 5 and x == (7 if lit else 8) or y == 4 and x in (7, 8):
            return (255, 190, 70)
        return (24, 20, 36)
    return pixel


def scene(objects, canvases):
    return {
        "format": "splashedit-ng/scene",
        "version": 1,
        "settings": {
            "gteScaling": GTE_SCALING,
            "sceneType": "interior",
            "fog": {"enabled": False, "color": [0.02, 0.015, 0.03], "density": 5},
            "networkId": "",
            "script": "scripts/game.lua",
            "ambient": [0.17, 0.15, 0.16],
            "memCard": {"enabled": True, "product": "RIX-STACKS", "title": "THE STACKS", "icons": ICONS},
        },
        "objects": objects,
        "canvases": canvases,
    }


def script(name, lua):
    return obj(name, components=[{"type": "script", "lua": f"scripts/{lua}.lua"}])


def archivist():
    """A robe, shoulders and a hooded head, facing +Z. The origin is at the eyes, where psxsplash keeps
    the player, so the script that carries it there has nothing to work out."""
    m = Mesh()
    m.box(-0.26, 0.0, -0.20, 0.26, 0.75, 0.20, uv=(1.0, 1.0))
    m.box(-0.22, 0.75, -0.16, 0.22, 1.20, 0.16, faces="+x-x+z-z", uv=(1.0, 1.0))
    m.box(-0.32, 1.20, -0.18, 0.32, 1.46, 0.18, uv=(1.0, 1.0))
    m.box(-0.15, 1.46, -0.17, 0.15, 1.80, 0.13, uv=(1.0, 1.0))
    face = Mesh()
    face.box(-0.10, 1.50, 0.13, 0.10, 1.70, 0.16, uv=(1.0, 1.0))      # so it is plain which way it looks
    face.box(-0.36, 0.95, 0.18, -0.26, 1.10, 0.42, uv=(1.0, 1.0))     # the hand with the candle
    split = len(m.p) // 3
    m.p, m.n, m.uv = m.p + face.p, m.n + face.n, m.uv + face.uv
    m.p[1::3] = [y - PLAYER_HEIGHT for y in m.p[1::3]]
    data = m.json()
    data["submeshes"].append([i + split for i in face.idx])
    return data


def cut(data, most=0.6):
    """Halves the triangles of a mesh until none has a side longer than `most` metres. The console sorts a
    triangle by its farthest corner, so a long one goes behind furniture that most of it stands before.
    Faces that look down go: every camera is above them."""
    p, n, uv = data["positions"], data["normals"], data["uv"]
    out, middle = [], {}

    def between(a, b):
        if (min(a, b), max(a, b)) not in middle:
            for v, size in ((p, 3), (n, 3), (uv, 2)):
                v += [(v[size * a + k] + v[size * b + k]) / 2 for k in range(size)]
            middle[min(a, b), max(a, b)] = len(p) // 3 - 1
        return middle[min(a, b), max(a, b)]

    for idx in data["submeshes"]:
        todo, done = [idx[t:t + 3] for t in range(0, len(idx), 3) if n[3 * idx[t] + 1] > -0.7], []
        while todo:
            t = todo.pop()
            sides = [math.dist(p[3 * t[k]:3 * t[k] + 3], p[3 * t[(k + 1) % 3]:3 * t[(k + 1) % 3] + 3]) for k in range(3)]
            k = sides.index(max(sides))
            if sides[k] <= most:
                done += t
                continue
            a, b, c = t[k], t[(k + 1) % 3], t[(k + 2) % 3]
            m = between(a, b)
            todo += [[a, m, c], [m, b, c]]
        out.append(done)
    data["submeshes"] = out
    return data


def keeper_body():
    """Taller than the archivist, narrow, with a lantern held out in front."""
    m = Mesh()
    m.box(-0.24, 0.0, -0.18, 0.24, 1.55, 0.18, uv=(1.0, 1.0))
    m.box(-0.36, 1.55, -0.20, 0.36, 1.78, 0.20, uv=(1.0, 1.0))
    m.box(-0.13, 1.78, -0.14, 0.13, 2.12, 0.12, uv=(1.0, 1.0))
    m.box(-0.20, 2.12, -0.20, 0.20, 2.20, 0.20, uv=(1.0, 1.0))
    m.box(0.28, 0.95, 0.30, 0.46, 1.25, 0.48, uv=(1.0, 1.0))
    m.box(0.33, 1.25, 0.15, 0.41, 1.32, 0.42, uv=(1.0, 1.0))
    return m


def lua_blocks(built):
    """scripts/floor.lua: the block table, read by the game on the console and by tests/library.lua."""
    out = ["-- Generated by gen/stacks.py from gen/rooms.py. The kinds of room a floor is made of.",
           "-- doors and arrive go by side: 1 north, 2 east, 3 south, 4 west; arrive[0] starts a run.",
           "_G.Blocks = {"]
    for i, r in enumerate(built):
        doors = ", ".join("true" if d in r.doors else "false" for d in (1, 2, 3, 4))
        out.append(f'    {{ name = "{r.name}", scene = {i + 1}, count = {len(r.doors)}, doors = {{ {doors} }}, arrive = {{')
        for d, (x, z, quarter, cam) in r.arrivals().items():
            out.append(f'        [{d}] = {{ x = {raw(x)}, y = {raw(-PLAYER_HEIGHT)}, z = {raw(z)}, quarter = {quarter}, '
                       f'cam = "{cam}" }},')
        out.append("    } },")
    out.append("}")
    out.append("_G.Nights = {")
    for night in NIGHTS:
        out.append("    { " + ", ".join(f"{k} = {v}" for k, v in night.items()) + " },")
    out.append("}")
    return "\n".join(out) + "\n"


def write(path, content):
    with open(path, "w") as f:
        if isinstance(content, str):
            f.write(content)
        else:
            json.dump(content, f, indent=2)
            f.write("\n")


def build(out):
    if os.path.isdir(out):
        shutil.rmtree(out)
    for d in ("meshes", "textures", "scripts", "sounds", "icons"):
        os.makedirs(os.path.join(out, d))
    for name, fn in TEXTURES.items():
        png(os.path.join(out, "textures", name + ".png"), 64, 64, fn)
    for n, name in enumerate(ICONS):
        png(os.path.join(out, name), 16, 16, icon(n))
    for f in os.listdir(os.path.join(ROOT, "lua")):
        shutil.copy(os.path.join(ROOT, "lua", f), os.path.join(out, "scripts", f))
    for name, make in sounds.SOUNDS.items():
        sounds.write(os.path.join(out, "sounds", name + ".wav"), make())
    built = [rooms.build(make) for make in rooms.ALL]
    write(os.path.join(out, "scripts", "books.lua"), books.lua([n["books"] for n in NIGHTS]))
    write(os.path.join(out, "scripts", "floor.lua"), lua_blocks(built))
    write(os.path.join(out, "spots.lua"), "-- Generated by gen/stacks.py for tools/play.lua and tools/floors.py, not part of the game: metres.\nSpots = {\n" + "".join(
        f"    {r.name} = {{ " + ", ".join(f"{k} = {{ {x}, {z} }}" for k, (x, z) in r.places.items()) + " },\n" for r in built) + "}\n"
        + "Pieces = {\n" + "".join(f"    {r.name} = {{\n" + "".join(
            f'        {{ "{n}", {x0:.2f}, {z0:.2f}, {x1:.2f}, {z1:.2f} }},\n' for n, x0, z0, x1, z1 in r.pieces) + "    },\n" for r in built) + "}\n")
    for d, side in rooms.SIDES.items():
        write(os.path.join(out, "scripts", f"door{d}.lua"),
              f"-- Generated by gen/stacks.py: the {side} door.\nfunction onTriggerEnter(index)\n    Stacks.door({d})\nend\n")

    write(os.path.join(out, "meshes", "archivist.mesh"), cut(archivist()))
    write(os.path.join(out, "meshes", "keeper.mesh"), cut(keeper_body().json()))
    body = mesh_c("meshes/archivist.mesh", "textures/robe.png", flat=170)
    body["materials"].append({"texture": "textures/paper.png", "color": [1, 1, 1, 1]})
    cast = [
        obj("Player", components=[{"type": "player", "playerHeight": PLAYER_HEIGHT, "playerRadius": 0.4,
                                   "moveSpeed": 2.2, "sprintSpeed": 4.0, "turnSpeed": 150.0}]),
        obj("Archivist", components=[body, {"type": "script", "lua": "scripts/archivist.lua"}]),
    ]
    keeper = obj("Keeper", components=[
        mesh_c("meshes/keeper.mesh", "textures/iron.png", flat=70),
        {"type": "agent", "startEnabled": True, "moveSpeed": 1.5, "stopDistance": 0.4, "vision": True,
         "visionRange": 5.0, "fov": 110.0, "visionRegionDepth": 0, "hearingRange": 0.0, "alertTimeout": 60,
         "waypoints": []},
        {"type": "script", "lua": "scripts/keeper.lua"}])
    keeper["startActive"] = False
    # plain Lua libraries that publish themselves to _G, and the game's heartbeat
    shared = [script("Library", "library"), script("Floor", "floor"), script("Books", "books"), script("Ticker", "ticker")]
    shared += [obj(f"Sound {name}", components=[{
        "type": "audio", "clip": f"sounds/{name}.wav", "clipName": name, "sampleRate": sounds.RATE, "loop": False,
        "defaultVolume": 100, "trimLeadingSilence": False}]) for name in sounds.SOUNDS]

    scenes = []
    for r in built:
        cameras = []
        for n, (name, z0, z1) in enumerate(r.cameras):
            if len(r.cameras) > 1:      # a zone per camera; the gap between them stops flicker at the line
                lua = f"cam_{r.name}{n + 1}"
                write(os.path.join(out, "scripts", lua + ".lua"),
                      f'-- Generated by gen/stacks.py.\nfunction onTriggerEnter(index)\n    Stacks.camera("{name}")\nend\n')
                a, b = z0 + (0.2 if n else 0), z1 - (0.2 if n + 1 < len(r.cameras) else 0)
                cameras.append(obj(f"Zone {n + 1}", (0, 1, (a + b) / 2), components=[
                    {"type": "trigger", "size": [2 * r.hx, 3.0, b - a], "lua": f"scripts/{lua}.lua"}]))
        for path, mesh in r.meshes.items():
            write(os.path.join(out, path), mesh.json())
        write(os.path.join(out, r.name + ".scene"), scene(r.objects + cameras + cast + [keeper] + shared, CANVASES))
        scenes.append(r)

    # the title looks at the alcove from closer in; it shares the block's meshes
    title = rooms.alcove()
    title.name = "title"
    keep = [o for o in title.objects if o.get("startActive", True)
            and not any(c["type"] in ("trigger", "fixedCamera") for c in o["components"])]
    title.objects, title.cameras = [], []
    title.camera((-0.9, 2.9, -3.8), 12.0, 4.0, h=190)
    write(os.path.join(out, "title.scene"), scene(keep + title.objects + shared, TITLE))

    listing = [("title", ["title cam 1"])] + [(r.name, [c[0] for c in r.cameras]) for r in built]
    write(os.path.join(out, "scenes.txt"), "".join("\t".join([n + ".scene"] + cams) + "\n" for n, cams in listing))
    write(os.path.join(out, "disc.json"), {"volume": "THESTACKS", "licence": "psxsplash", "tracks": [],
                                           "songs": ["music/night.xm"]})
    os.makedirs(os.path.join(out, "music"), exist_ok=True)
    music.write(os.path.join(out, "music", "night.xm"))


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "project"))
