#!/usr/bin/env python3
"""Writes The Stacks' splashedit-ng project.

    python3 gen/stacks.py [out_dir]     (default: project/)

The output is an ordinary splashedit-ng project: a .scene file, .mesh files, PNG textures
and Lua scripts. splashedit-ng bakes the fixed cameras and its exporter builds the game.
Nothing here writes a splashpack.

Milestone 3 builds two blocks, the reading room and one stacks block, joined by one door.
Every block stands at its own spot in the scene and never moves; walking through a door
moves the player to the matching door of the other block and cuts to that block's camera.
"""

import json
import math
import os
import shutil
import struct
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GTE_SCALING = 100.0
PLAYER_HEIGHT = 1.8
WALL_HEIGHT = 4.0
WALL_THICK = 0.4

# ---------------------------------------------------------------- textures


def png(path, w, h, pixel):
    """pixel(x, y) -> (r, g, b); writes an 8-bit RGBA PNG."""
    rows = bytearray()
    for y in range(h):
        rows.append(0)
        for x in range(w):
            r, g, b = pixel(x, y)
            rows += bytes((max(0, min(255, int(r))), max(0, min(255, int(g))), max(0, min(255, int(b))), 255))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(bytes(rows), 9)))
        f.write(chunk(b"IEND", b""))


def noise(x, y, seed):
    n = (x * 374761393 + y * 668265263 + seed * 2147483647) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFF) / 255.0


def tex_flagstone(x, y):
    # 64x64, four flagstones with mortar lines, worn grey-brown
    bx, by = x % 32, y % 32
    stone = (x // 32) + 2 * (y // 32)
    if bx < 2 or by < 2:
        return (52, 46, 40)
    base = 104 + 10 * (stone % 3) - 6 * (stone // 2)
    n = 22 * (noise(x, y, 1) - 0.5) + 10 * (noise(x // 4, y // 4, 2) - 0.5)
    return (base + n, base - 6 + n, base - 14 + n)


def tex_wall(x, y):
    # 64x64 ashlar: rows of 16, blocks of 32, offset every other row
    row = y // 16
    bx = (x + (16 if row % 2 else 0)) % 32
    if y % 16 < 2 or bx < 2:
        return (60, 54, 48)
    n = 18 * (noise(x, y, 3) - 0.5) + 12 * (noise(x // 8, y // 8, row) - 0.5)
    return (132 + n, 120 + n, 100 + n)


def tex_wood(x, y):
    # 64x64 dark oak planks along U
    plank = y // 16
    if y % 16 == 0:
        return (34, 20, 12)
    grain = 14 * math.sin((x + 9 * plank) * 0.35 + 3 * noise(x // 6, plank, 5)) + 10 * (noise(x, y, 6) - 0.5)
    return (92 + grain, 58 + grain * 0.7, 34 + grain * 0.4)


SPINE_COLOURS = [(118, 32, 28), (40, 62, 98), (52, 82, 44), (128, 96, 40), (80, 40, 70), (96, 84, 70)]


def tex_books(x, y):
    # 64x64: two shelf rows of book spines; plank lines at y 0 and 32
    if y % 32 < 3:
        return (60, 36, 20)
    row = y // 32
    edges, col, i = [], 0, 0
    while col < 64:
        wdt = 3 + int(5 * noise(i, row, 7))
        edges.append((col, col + wdt, i))
        col += wdt
        i += 1
    for a, b, i in edges:
        if a <= x < b:
            top = 3 + int(9 * noise(i, row, 8))
            if y % 32 < top:
                return (24, 16, 10)  # gap above a short book
            c = SPINE_COLOURS[int(noise(i, row, 9) * len(SPINE_COLOURS)) % len(SPINE_COLOURS)]
            shade = 0.75 if x == a else 1.0
            band = 1.25 if (y % 32) in (top + 3, top + 4) else 1.0  # gilt band
            return tuple(ch * shade * band for ch in c)
    return (24, 16, 10)


def tex_robe(x, y):
    n = 14 * (noise(x, y, 11) - 0.5)
    return (58 + n, 50 + n, 66 + n)


TEXTURES = {
    "flagstone": tex_flagstone,
    "wall": tex_wall,
    "wood": tex_wood,
    "books": tex_books,
    "robe": tex_robe,
}

# ---------------------------------------------------------------- meshes


class Mesh:
    """Triangles in Unity space (Y up, left-handed). A face's front is clockwise seen from
    its front, the splashedit-ng .mesh convention: math cross(b - a, c - a) points out."""

    def __init__(self):
        self.p, self.n, self.uv, self.idx = [], [], [], []

    def quad(self, a, b, c, d, normal, uv_scale=(1.0, 1.0)):
        """a b c d go round the quad; U runs a->b, V runs a->d. uv_scale = metres per texture."""
        base = len(self.p) // 3
        lu = math.dist(a, b) / uv_scale[0]
        lv = math.dist(a, d) / uv_scale[1]
        for pt, uv in ((a, (0, 0)), (b, (lu, 0)), (c, (lu, lv)), (d, (0, lv))):
            self.p += list(pt)
            self.n += list(normal)
            self.uv += [uv[0], uv[1]]
        e1 = [b[i] - a[i] for i in range(3)]
        e2 = [c[i] - a[i] for i in range(3)]
        cr = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
        if sum(cr[i] * normal[i] for i in range(3)) >= 0:
            self.idx += [base, base + 1, base + 2, base, base + 2, base + 3]
        else:
            self.idx += [base, base + 2, base + 1, base, base + 3, base + 2]

    def box(self, x0, y0, z0, x1, y1, z1, faces="+x-x+y-y+z-z", uv=(1.0, 1.0), inward=False):
        s = -1 if inward else 1
        if "+x" in faces:
            self.quad((x1, y0, z0), (x1, y0, z1), (x1, y1, z1), (x1, y1, z0), (s, 0, 0), uv)
        if "-x" in faces:
            self.quad((x0, y0, z1), (x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (-s, 0, 0), uv)
        if "+z" in faces:
            self.quad((x1, y0, z1), (x0, y0, z1), (x0, y1, z1), (x1, y1, z1), (0, 0, s), uv)
        if "-z" in faces:
            self.quad((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (0, 0, -s), uv)
        if "+y" in faces:
            self.quad((x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1), (0, s, 0), uv)
        if "-y" in faces:
            self.quad((x0, y0, z1), (x1, y0, z1), (x1, y0, z0), (x0, y0, z0), (0, -s, 0), uv)

    def json(self):
        return {
            "format": "splashedit-ng/mesh",
            "version": 1,
            "positions": [round(v, 5) for v in self.p],
            "normals": self.n,
            "uv": [round(v, 5) for v in self.uv],
            "submeshes": [self.idx],
        }


def grid_floor(x0, z0, x1, z1, y=0.0, cell=2.0):
    """A floor cut into cells of `cell` metres, so the PS1 never draws one huge triangle."""
    m = Mesh()
    nx, nz = max(1, round((x1 - x0) / cell)), max(1, round((z1 - z0) / cell))
    for i in range(nx):
        for j in range(nz):
            a0, a1 = x0 + (x1 - x0) * i / nx, x0 + (x1 - x0) * (i + 1) / nx
            b0, b1 = z0 + (z1 - z0) * j / nz, z0 + (z1 - z0) * (j + 1) / nz
            m.quad((a0, y, b0), (a1, y, b0), (a1, y, b1), (a0, y, b1), (0, 1, 0), (2.0, 2.0))
    return m


def wall(axis, at, a0, a1, facing, door=None, height=WALL_HEIGHT, cell=2.0):
    """An inward-facing wall plane along `axis` ('x' or 'z') at coordinate `at`, spanning a0..a1,
    cut into ~cell wide panels; `door` = (centre, width, height) leaves an opening.
    facing = the direction the visible face points (+1/-1 along the other axis)."""
    m = Mesh()
    spans = []
    if door:
        c, w, h = door
        spans.append((a0, c - w / 2, 0, height))
        spans.append((c - w / 2, c + w / 2, h, height))  # lintel
        spans.append((c + w / 2, a1, 0, height))
    else:
        spans.append((a0, a1, 0, height))
    for s0, s1, y0, y1 in spans:
        n = max(1, round((s1 - s0) / cell))
        for i in range(n):
            u0, u1 = s0 + (s1 - s0) * i / n, s0 + (s1 - s0) * (i + 1) / n
            if axis == "x":
                normal = (0, 0, facing)
                m.quad((u0, y0, at), (u1, y0, at), (u1, y1, at), (u0, y1, at), normal, (2.0, 2.0))
            else:
                normal = (facing, 0, 0)
                m.quad((at, y0, u0), (at, y0, u1), (at, y1, u1), (at, y1, u0), normal, (2.0, 2.0))
    if door:  # the reveal: the door opening's two jambs and soffit, through the wall's thickness
        c, w, h = door
        t = -facing * WALL_THICK
        if axis == "x":
            m.quad((c - w / 2, 0, at), (c - w / 2, 0, at + t), (c - w / 2, h, at + t), (c - w / 2, h, at), (1, 0, 0), (2.0, 2.0))
            m.quad((c + w / 2, 0, at + t), (c + w / 2, 0, at), (c + w / 2, h, at), (c + w / 2, h, at + t), (-1, 0, 0), (2.0, 2.0))
            m.quad((c - w / 2, h, at), (c + w / 2, h, at), (c + w / 2, h, at + t), (c - w / 2, h, at + t), (0, -1, 0), (2.0, 2.0))
        else:
            m.quad((at, 0, c - w / 2), (at + t, 0, c - w / 2), (at + t, h, c - w / 2), (at, h, c - w / 2), (0, 0, 1), (2.0, 2.0))
            m.quad((at + t, 0, c + w / 2), (at, 0, c + w / 2), (at, h, c + w / 2), (at + t, h, c + w / 2), (0, 0, -1), (2.0, 2.0))
    return m


# ---------------------------------------------------------------- scene helpers


def quat_yaw_pitch(yaw_deg, pitch_deg):
    """Unity rotation (Euler order Z, X, Y applied as q = qy * qx): yaw about +Y, pitch down about +X."""
    y, p = math.radians(yaw_deg) / 2, math.radians(pitch_deg) / 2
    qy = (0.0, math.sin(y), 0.0, math.cos(y))
    qx = (math.sin(p), 0.0, 0.0, math.cos(p))
    x1, y1, z1, w1 = qy
    x2, y2, z2, w2 = qx
    return [
        round(w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2, 7),
        round(w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, 7),
        round(w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2, 7),
        round(w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, 7),
    ]


def obj(name, pos=(0, 0, 0), rot=(0, 0, 0, 1), components=(), children=()):
    return {
        "name": name,
        "active": True,
        "transform": {"position": [float(v) for v in pos], "rotation": list(rot), "scale": [1.0, 1.0, 1.0]},
        "components": list(components),
        "children": list(children),
    }


def mesh_c(path, texture, colour=(1, 1, 1, 1), bit_depth=8):
    return {
        "type": "mesh",
        "mesh": path,
        "materials": [{"texture": texture, "color": list(colour)}],
        "bitDepth": bit_depth,
        "vertexColors": "baked",
        "flatColor": [128, 128, 128],
        "smoothNormals": False,
        "uvOffsetMaterial": 0,
    }


STATIC = {"type": "collider", "kind": "static"}


def raw(metres):
    """Metres -> the 20.12 GTE number psxsplash's Player.SetPosition takes (raw form)."""
    return round(metres / GTE_SCALING * 4096)


# ---------------------------------------------------------------- extra textures

def tex_gold(x, y):
    n = 16 * (noise(x, y, 21) - 0.5)
    g = 150 + 40 * math.sin(x * 0.3) + n
    return (g, g * 0.78, 30 + n)


def tex_iron(x, y):
    bar = (x % 16) < 3
    n = 20 * (noise(x, y, 22) - 0.5)
    base = 70 if bar else 30
    return (base + n, base + n, base + 4 + n)


def tex_stone_dark(x, y):
    row = y // 16
    bx = (x + (16 if row % 2 else 0)) % 32
    if y % 16 < 2 or bx < 2:
        return (30, 28, 26)
    n = 14 * (noise(x, y, 23) - 0.5)
    return (78 + n, 72 + n, 66 + n)


EXTRA = {"gold": tex_gold, "iron": tex_iron, "darkstone": tex_stone_dark}

# ---------------------------------------------------------------- the floor spec

# one metre is raw(1) GTE units; game.lua recomputes these from millimetres.
HALF = 4.0           # an 8 m square room
WALL_H = 4.0
DOORW, DOORH = 1.4, 2.6
IN = 1.3             # how far inside a door the player arrives

# which blocks exist, their doors (1 N, 2 E, 3 S, 4 W) and their scene index.
# Scene 0 is the title; block b is scene b, so game.lua needs no table.
BLOCKS = [
    ("reading", (True, True, False, True), "flagstone"),    # scene 1
    ("aisle", (True, False, True, False), "flagstone"),     # scene 2
    ("cross", (True, True, True, True), "flagstone"),       # scene 3
    ("scriptorium", (False, True, True, False), "flagstone"),  # scene 4
    ("chapel", (True, False, True, True), "darkstone"),     # scene 5
    ("alcove", (False, False, True, False), "flagstone"),   # scene 6
]

# ---------------------------------------------------------------- room pieces


def hidden(o):
    """An object packed but loaded hidden and without collision; game.lua shows it."""
    o["startActive"] = False
    return o


def side_wall(m, d, floor_tex_unused):
    """Add the wall on side d (1 N, 2 E, 3 S, 4 W) with a door opening."""
    door = (0.0, DOORW, DOORH)
    if d == 1:
        m2 = wall("x", HALF, -HALF, HALF, -1, door=door)
    elif d == 3:
        m2 = wall("x", -HALF, -HALF, HALF, +1, door=door)
    elif d == 2:
        m2 = wall("z", HALF, -HALF, HALF, -1, door=door)
    else:
        m2 = wall("z", -HALF, -HALF, HALF, +1, door=door)
    return m2


def solid_wall(d):
    if d == 1:
        return wall("x", HALF, -HALF, HALF, -1)
    if d == 3:
        return wall("x", -HALF, -HALF, HALF, +1)
    if d == 2:
        return wall("z", HALF, -HALF, HALF, -1)
    return wall("z", -HALF, -HALF, HALF, +1)


def fill_box(d, inset, half_w, tex):
    """A box filling door opening on side d, `inset` deep from the wall plane."""
    m = Mesh()
    if d in (1, 3):
        z = HALF if d == 1 else -HALF
        z0, z1 = (z - inset, z) if d == 1 else (z, z + inset)
        m.box(-half_w, 0.0, z0, half_w, DOORH, z1, uv=(1.0, 1.0))
    else:
        x = HALF if d == 2 else -HALF
        x0, x1 = (x - inset, x) if d == 2 else (x, x + inset)
        m.box(x0, 0.0, -half_w, x1, DOORH, half_w, uv=(1.0, 1.0))
    return m


def door_trigger(d, scene_scripts):
    pos = {1: (0, 1, HALF - 0.6), 2: (HALF - 0.6, 1, 0), 3: (0, 1, -HALF + 0.6), 4: (-HALF + 0.6, 1, 0)}[d]
    size = (1.4, 2.0, 1.2) if d in (1, 3) else (1.2, 2.0, 1.4)
    return obj(f"Door {d}", pos, components=[{"type": "trigger", "size": list(size), "lua": f"scripts/door{d}.lua"}])


def item_obj(name, pos, tex, script="scripts/item.lua"):
    m = Mesh()
    m.box(-0.16, 0.45, -0.16, 0.16, 0.9, 0.16, uv=(0.5, 0.5))
    return name, m, hidden(obj(name, pos, components=[
        mesh_c(f"meshes/{name_key(name)}.mesh", f"textures/{tex}.png"),
        {"type": "interactable", "radius": 2.0, "button": 14, "repeatable": False},
        {"type": "script", "lua": script}]))


def name_key(name):
    return name.lower().replace(" ", "_")

# ---------------------------------------------------------------- a block scene


def props_for(name):
    """Static decoration against the walls (never on the start-to-door paths), as meshes."""
    out = {}
    if name == "reading":
        case = Mesh()
        case.box(-1.0, 0.0, -HALF, 1.0, 2.2, -HALF + 0.5, faces="+x-x+y+z", uv=(1.0, 1.0))
        out["books:shelfcase"] = case
        table = Mesh()
        table.box(2.3, 0.75, -0.6, 3.6, 0.85, 0.6, uv=(1.0, 1.0))
        out["wood:table"] = table
    elif name == "aisle":
        for i, z in enumerate((-2.6, 0.4, 2.6)):
            for side in (-1, 1):
                m = Mesh()
                x = side * (HALF - 0.3)
                m.box(min(x, side * HALF), 0.0, z - 1.0, max(x, side * HALF), 3.0, z + 1.0,
                      faces=("-x" if side > 0 else "+x") + "+y+z-z", uv=(1.0, 1.0))
                out[f"books:case_{i}_{side}"] = m
    elif name == "cross":
        p = Mesh()
        p.box(-0.5, 0.0, -0.5, 0.5, 3.2, 0.5, uv=(1.0, 1.0))
        out["darkstone:pillar"] = p
    elif name == "scriptorium":
        for i, x in enumerate((-2.4, 2.4)):
            m = Mesh()
            m.box(x - 0.8, 0.75, HALF - 1.0, x + 0.8, 0.85, HALF - 0.2, uv=(1.0, 1.0))
            out[f"wood:desk_{i}"] = m
    elif name == "chapel":
        a = Mesh()
        a.box(-1.2, 0.0, HALF - 1.0, 1.2, 1.1, HALF - 0.2, uv=(1.0, 1.0))
        out["darkstone:altar"] = a
    elif name == "alcove":
        pl = Mesh()
        pl.box(-0.6, 0.0, HALF - 1.0, 0.6, 1.0, HALF - 0.2, uv=(1.0, 1.0))
        out["darkstone:plinth"] = pl
    return out


def block_scene(name, doors, floor_tex):
    objects, meshes = [], {}

    floor = grid_floor(-HALF, -HALF, HALF, HALF)
    objects.append(obj(f"{name} floor", components=[mesh_c(f"meshes/{name}_floor.mesh", f"textures/{floor_tex}.png"), STATIC]))
    meshes[f"meshes/{name}_floor.mesh"] = floor

    for d in range(1, 5):
        if doors[d - 1]:
            w = side_wall(Mesh(), d, floor_tex)
            meshes[f"meshes/{name}_wall{d}.mesh"] = w
            objects.append(obj(f"{name} wall {d}", components=[mesh_c(f"meshes/{name}_wall{d}.mesh", "textures/wall.png")]))
            objects.append(door_trigger(d, None))
            bricks = fill_box(d, WALL_THICK, DOORW / 2, "wall")
            meshes[f"meshes/{name}_bricks{d}.mesh"] = bricks
            objects.append(hidden(obj(f"Bricks {d}", components=[
                mesh_c(f"meshes/{name}_bricks{d}.mesh", "textures/wall.png"), STATIC])))
            lock = fill_box(d, 0.12, DOORW / 2 - 0.05, "iron")
            meshes[f"meshes/{name}_lock{d}.mesh"] = lock
            objects.append(hidden(obj(f"Lock {d}", components=[
                mesh_c(f"meshes/{name}_lock{d}.mesh", "textures/iron.png"), STATIC])))
        else:
            w = solid_wall(d)
            meshes[f"meshes/{name}_wall{d}.mesh"] = w
            objects.append(obj(f"{name} wall {d}", components=[mesh_c(f"meshes/{name}_wall{d}.mesh", "textures/wall.png")]))

    for key, m in props_for(name).items():
        tex, stem = key.split(":")
        meshes[f"meshes/{name}_{stem}.mesh"] = m
        objects.append(obj(f"{name} {stem}", components=[mesh_c(f"meshes/{name}_{stem}.mesh", f"textures/{tex}.png"), STATIC]))

    # pickups: every block can hold a book or a key; game.lua shows the right one
    for nm, pos, tex in (("Book", (1.6, 0, -1.2), "books"), ("Key 1", (-1.6, 0, 1.2), "gold"), ("Key 2", (1.6, 0, 1.4), "gold")):
        n, m, o = item_obj(nm, pos, tex)
        meshes[f"meshes/{name_key(n)}.mesh"] = m
        objects.append(o)

    if name == "reading":
        # the book case is the shelf; a radius around it takes the carried books
        objects.append(obj("Shelf", (0.0, 0.0, -HALF + 0.35), components=[
            {"type": "interactable", "radius": 2.5, "button": 14, "repeatable": True},
            {"type": "script", "lua": "scripts/shelf.lua"}]))
        for b in range(1, FLOORSPEC_BOOKS + 1):
            sm = Mesh()
            x = -0.6 + 0.4 * (b - 1)
            sm.box(x, 1.3, -HALF + 0.1, x + 0.22, 1.7, -HALF + 0.35, uv=(0.4, 0.4))
            meshes[f"meshes/reading_shelved{b}.mesh"] = sm
            objects.append(hidden(obj(f"Shelved {b}", components=[
                mesh_c(f"meshes/reading_shelved{b}.mesh", "textures/books.png")])))

    # player, body, ticker
    start = (0.0, 0.0, -HALF + IN)
    objects.append(obj("Player", start, components=[{
        "type": "player", "playerHeight": PLAYER_HEIGHT, "playerRadius": 0.4, "moveSpeed": 2.0, "sprintSpeed": 4.0}]))
    objects.append(obj("Archivist", start, components=[
        mesh_c("meshes/archivist.mesh", "textures/robe.png"),
        {"type": "script", "lua": "scripts/archivist.lua"}]))
    objects.append(obj("Ticker", components=[{"type": "script", "lua": "scripts/ticker.lua"}]))

    cam = obj(f"{name} cam", (-HALF + 0.7, 3.4, -HALF + 0.7), quat_yaw_pitch(35.0, 26.0), [{
        "type": "fixedCamera", "h": 150, "layers": 4, "bitDepth": 8,
        "showAtStart": True, "bakeQuality": "full", "bake": None}])
    objects.append(cam)
    objects.append(obj(f"{name} candle", (0.0, 2.2, 0.0), components=[{
        "type": "light", "kind": "point", "color": [1.0, 0.72, 0.42], "intensity": 1.4,
        "range": 10.0, "spotAngle": 30.0, "innerSpotAngle": 0.0, "enabled": True}]))

    return scene_json(objects, gameplay=True), meshes


def title_scene():
    objects, meshes = [], {}
    # a small lit niche to look at behind the title
    floor = grid_floor(-2, -2, 2, 2)
    objects.append(obj("floor", components=[mesh_c("meshes/title_floor.mesh", "textures/flagstone.png"), STATIC]))
    meshes["meshes/title_floor.mesh"] = floor
    back = wall("x", 2, -2, 2, -1)
    meshes["meshes/title_back.mesh"] = back
    objects.append(obj("back", components=[mesh_c("meshes/title_back.mesh", "textures/books.png")]))
    objects.append(obj("title cam", (-1.6, 2.0, -1.8), quat_yaw_pitch(30.0, 20.0), [{
        "type": "fixedCamera", "h": 150, "layers": 2, "bitDepth": 8,
        "showAtStart": True, "bakeQuality": "full", "bake": None}]))
    objects.append(obj("title candle", (0.0, 1.6, 0.0), components=[{
        "type": "light", "kind": "point", "color": [1.0, 0.7, 0.4], "intensity": 1.6,
        "range": 6.0, "spotAngle": 30.0, "innerSpotAngle": 0.0, "enabled": True}]))
    objects.append(obj("Ticker", components=[{"type": "script", "lua": "scripts/ticker.lua"}]))
    return scene_json(objects, gameplay=False), meshes


FLOORSPEC_BOOKS = 3


def canvases(gameplay):
    def text(name, rect, amin, amax, value, colour=(1, 1, 1)):
        return {"type": "text", "name": name, "visible": True, "rect": list(rect),
                "anchorMin": list(amin), "anchorMax": list(amax), "color": list(colour), "text": value, "font": None}
    if not gameplay:
        return [{"name": "title", "visible": True, "sortOrder": 0, "defaultFont": None, "elements": [
            text("name", [0, -40, 200, 24], [0.5, 0.5], [0.5, 0.5], "THE STACKS"),
            text("hint", [0, 10, 240, 16], [0.5, 0.5], [0.5, 0.5], "Press Start", (0.7, 0.65, 0.5))]}]
    return [
        {"name": "hud", "visible": False, "sortOrder": 0, "defaultFont": None, "elements": [
            text("books", [8, 8, 160, 16], [0, 0], [0, 0], "Books 0/3"),
            text("keys", [8, 26, 200, 16], [0, 0], [0, 0], "", (0.9, 0.82, 0.4))]},
        {"name": "message", "visible": False, "sortOrder": 1, "defaultFont": None, "elements": [
            text("line", [0, -40, 300, 16], [0.5, 1], [0.5, 1], "")]},
        {"name": "ending", "visible": False, "sortOrder": 2, "defaultFont": None, "elements": [
            text("line", [0, -10, 320, 32], [0.5, 0.5], [0.5, 0.5], "The bell rings. You kept the library.")]},
    ]


def scene_json(objects, gameplay):
    # The graph generator and the block set are plain Lua libraries: they publish
    # themselves to _G and are carried by two script-only objects so the exporter
    # packs them and their top level runs before any onUpdate.
    codex = [
        obj("Codex library", components=[{"type": "script", "lua": "scripts/library.lua"}]),
        obj("Codex floor", components=[{"type": "script", "lua": "scripts/floor.lua"}]),
    ]
    return {
        "format": "splashedit-ng/scene",
        "version": 1,
        "settings": {
            "gteScaling": GTE_SCALING,
            "sceneType": "interior",
            "fog": {"enabled": False, "color": [0.05, 0.04, 0.03], "density": 5},
            "networkId": "",
            "script": "scripts/game.lua",
            "ambient": [0.12, 0.10, 0.09],
        },
        "objects": codex + objects,
        "canvases": canvases(gameplay),
    }


# ---------------------------------------------------------------- build


def player_body():
    """The archivist: a robe, shoulders and a hooded head, feet at the origin, facing +Z."""
    m = Mesh()
    m.box(-0.28, 0.0, -0.22, 0.28, 1.35, 0.22, uv=(1.0, 1.0))
    m.box(-0.34, 1.20, -0.20, 0.34, 1.50, 0.20, uv=(1.0, 1.0))
    m.box(-0.14, 1.50, -0.15, 0.14, 1.80, 0.15, uv=(1.0, 1.0))
    return m


def build(out):
    if os.path.isdir(out):
        shutil.rmtree(out)
    for d in ("meshes", "textures", "scripts"):
        os.makedirs(os.path.join(out, d))
    for name, fn in list(TEXTURES.items()) + list(EXTRA.items()):
        png(os.path.join(out, "textures", name + ".png"), 64, 64, fn)

    # scripts
    for src in ("game.lua", "archivist.lua", "item.lua", "shelf.lua", "library.lua"):
        shutil.copy(os.path.join(ROOT, "lua", src), os.path.join(out, "scripts", src))
    # the generator owns the block set the game reads; write it beside the scripts
    shutil.copy(os.path.join(ROOT, "gen", "floor.lua"), os.path.join(out, "scripts", "floor.lua"))
    with open(os.path.join(out, "scripts", "ticker.lua"), "w") as f:
        f.write("-- Drives the game each frame, in every scene.\nfunction onUpdate(self, dt)\n    Stacks.tick()\nend\n")
    for d in range(1, 5):
        with open(os.path.join(out, "scripts", f"door{d}.lua"), "w") as f:
            f.write(f"-- Walking into the side-{d} doorway.\nfunction onTriggerEnter(index)\n    Stacks.door({d})\nend\n")

    body = player_body()
    with open(os.path.join(out, "meshes/archivist.mesh"), "w") as f:
        json.dump(body.json(), f, indent=1)

    scenes = []
    # title is scene 0
    tscene, tmeshes = title_scene()
    for path, m in tmeshes.items():
        with open(os.path.join(out, path), "w") as f:
            json.dump(m.json(), f, indent=1)
    write_scene(out, "title.scene", tscene)
    scenes.append("title.scene")

    for name, doors, floor_tex in BLOCKS:
        scene, meshes = block_scene(name, doors, floor_tex)
        for path, m in meshes.items():
            with open(os.path.join(out, path), "w") as f:
                json.dump(m.json(), f, indent=1)
        write_scene(out, f"{name}.scene", scene)
        scenes.append(f"{name}.scene")

    with open(os.path.join(out, "disc.json"), "w") as f:
        json.dump({"volume": "THESTACKS", "licence": "psxsplash", "tracks": []}, f, indent=2)
    return scenes


def write_scene(out, fname, scene):
    with open(os.path.join(out, fname), "w") as f:
        json.dump(scene, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "project")
    print("\n".join(build(out)))
