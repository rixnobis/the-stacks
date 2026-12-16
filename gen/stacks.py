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


# ---------------------------------------------------------------- blocks


class Block:
    def __init__(self, key, name, origin):
        self.key, self.name, self.origin = key, name, origin
        self.meshes = {}  # file stem -> Mesh
        self.objects = []
        self.portals = {}  # portal name -> dict

    def add(self, stem, mesh, texture, static=True, pos=(0, 0, 0)):
        path = f"meshes/{self.key}_{stem}.mesh"
        self.meshes[path] = mesh
        comps = [mesh_c(path, f"textures/{texture}.png")]
        if static:
            comps.append(STATIC)
        self.objects.append(obj(f"{self.name} {' '.join(stem.split('_')).title()}", pos, components=comps))


def reading_room():
    """8 x 8 m, door in the north wall. Start and end of a run: the shelf for the seven books."""
    b = Block("reading", "Reading", (0.0, 0.0, 0.0))
    hx, hz, door = 4.0, 4.0, (0.0, 1.4, 2.6)
    b.add("floor", grid_floor(-hx, -hz, hx, hz), "flagstone")
    b.add("threshold", grid_floor(-0.7, hz, 0.7, hz + WALL_THICK), "flagstone")
    b.add("north_wall", wall("x", hz, -hx, hx, -1, door=door), "wall", static=False)
    b.add("south_wall", wall("x", -hz, -hx, hx, +1), "wall", static=False)
    b.add("east_wall", wall("z", hx, -hz, hz, -1), "wall", static=False)
    b.add("west_wall", wall("z", -hx, -hz, hz, +1), "wall", static=False)
    # the book shelf on the south wall: seven empty slots in a dark case
    case = Mesh()
    case.box(-2.0, 0.0, -hz, 2.0, 2.2, -hz + 0.5, faces="+x-x+y+z", uv=(1.0, 1.0))
    b.add("book_shelf", case, "books")
    # a reading table in the middle
    table = Mesh()
    table.box(-1.2, 0.75, -0.6, 1.2, 0.85, 0.6, uv=(1.0, 1.0))
    for sx in (-1.0, 1.0):
        for sz in (-0.45, 0.45):
            table.box(sx - 0.08, 0.0, sz - 0.08, sx + 0.08, 0.75, sz + 0.08, faces="+x-x+z-z", uv=(1.0, 1.0))
    b.add("table", table, "wood", pos=(-1.9, 0.0, -0.5))  # west of the start-to-door path
    # low cases along east and west walls
    for side, x in (("east", hx - 0.5), ("west", -hx)):
        m = Mesh()
        m.box(x, 0.0, -2.5, x + 0.5, 1.6, 2.5, faces=("-x" if side == "east" else "+x") + "+y+z-z", uv=(1.0, 1.0))
        b.add(f"{side}_case", m, "books")
    b.portals["north"] = {
        "trigger_centre": (0.0, 1.0, hz - 0.5),
        "trigger_size": (1.4, 2.0, 1.4),
        "arrive": (0.0, hz - 2.0),  # x, z inside the room, coming back through this door
        "arrive_yaw_pi": 1,  # facing -Z, away from the door
    }
    # camera: south-west corner, high, looking north-east across the room at the door
    b.camera = {"pos": (-3.5, 3.3, -3.5), "yaw": 32.0, "pitch": 24.0, "h": 150}
    b.light = {"pos": (0.0, 2.2, -0.5), "colour": (1.0, 0.72, 0.42), "intensity": 1.4, "range": 9.0}
    return b


def stacks_narrow(origin):
    """4 m wide, 16 m long aisle between tall bookcases; door at the south end."""
    b = Block("stacks", "Stacks", origin)
    ox, _, oz = origin
    hx, z0, z1, door = 2.0, -2.0, 14.0, (ox, 1.4, 2.6)
    b.add("floor", grid_floor(ox - hx, z0, ox + hx, z1), "flagstone")
    b.add("threshold", grid_floor(ox - 0.7, z0 - WALL_THICK, ox + 0.7, z0), "flagstone")
    b.add("south_wall", wall("x", z0, ox - hx, ox + hx, +1, door=door), "wall", static=False)
    b.add("north_wall", wall("x", z1, ox - hx, ox + hx, -1), "wall", static=False)
    b.add("east_wall", wall("z", ox + hx, z0, z1, -1), "wall", static=False)
    b.add("west_wall", wall("z", ox - hx, z0, z1, +1), "wall", static=False)
    # bookcases down both sides in 3 m runs with a gap between runs
    for side in (-1, 1):
        for k, (a, c) in enumerate(((-1.0, 2.0), (3.0, 6.0), (7.0, 10.0), (11.0, 13.6))):
            m = Mesh()
            x_in = ox + side * (hx - 0.6)
            x_out = ox + side * hx
            xa, xb = min(x_in, x_out), max(x_in, x_out)
            m.box(xa, 0.0, a, xb, 3.0, c, faces=("-x" if side > 0 else "+x") + "+z-z+y", uv=(1.0, 1.0))
            b.add(f"case_{'e' if side > 0 else 'w'}{k}", m, "books")
    b.portals["south"] = {
        "trigger_centre": (ox, 1.0, z0 + 0.5),
        "trigger_size": (1.4, 2.0, 1.4),
        "arrive": (ox, z0 + 2.5),
        "arrive_yaw_pi": 0,  # facing +Z, up the aisle
    }
    # camera: by the door, high, looking up the aisle
    b.camera = {"pos": (ox + 1.4, 3.4, z0 + 0.6), "yaw": -8.0, "pitch": 22.0, "h": 150}
    b.light = {"pos": (ox, 2.4, 5.0), "colour": (1.0, 0.70, 0.40), "intensity": 1.3, "range": 10.0}
    return b


def player_body():
    """The archivist: a robe, shoulders and a hooded head, feet at the origin, facing +Z."""
    m = Mesh()
    m.box(-0.28, 0.0, -0.22, 0.28, 1.35, 0.22, uv=(1.0, 1.0))
    m.box(-0.34, 1.20, -0.20, 0.34, 1.50, 0.20, uv=(1.0, 1.0))
    m.box(-0.14, 1.50, -0.15, 0.14, 1.80, 0.15, uv=(1.0, 1.0))
    return m


DOOR_SCRIPT = """-- Generated by gen/stacks.py: the {here} side of the door to {there}.
-- Walking into this box moves the player to the {there} side and cuts to its camera.
function onTriggerEnter(index)
    Player.SetPosition({x}, {y}, {z})
    Player.SetRotation({{x = 0, y = {yaw}, z = 0}})
    Background.Show("{camera}")
end
"""


def build(out):
    if os.path.isdir(out):
        shutil.rmtree(out)
    for d in ("meshes", "textures", "scripts"):
        os.makedirs(os.path.join(out, d))
    for name, fn in TEXTURES.items():
        png(os.path.join(out, "textures", name + ".png"), 64, 64, fn)

    blocks = [reading_room(), stacks_narrow((40.0, 0.0, 0.0))]
    joins = [(("reading", "north"), ("stacks", "south"))]
    by_key = {b.key: b for b in blocks}

    objects = []
    for b in blocks:
        cam = b.camera
        children = list(b.objects)
        children.append(obj(f"{b.name} cam", cam["pos"], quat_yaw_pitch(cam["yaw"], cam["pitch"]), [{
            "type": "fixedCamera", "h": cam["h"], "layers": 4, "bitDepth": 8,
            "showAtStart": b.key == "reading", "bakeQuality": "full", "bake": None}]))
        lt = b.light
        children.append(obj(f"{b.name} candle", lt["pos"], components=[{
            "type": "light", "kind": "point", "color": list(lt["colour"]), "intensity": lt["intensity"],
            "range": lt["range"], "spotAngle": 30.0, "innerSpotAngle": 0.0, "enabled": True}]))
        objects.append(obj(b.name, components=[], children=children))
        for path, m in b.meshes.items():
            with open(os.path.join(out, path), "w") as f:
                json.dump(m.json(), f, indent=1)

    for (ka, pa), (kb, pb) in joins:
        for (k_here, p_here), (k_there, p_there) in (((ka, pa), (kb, pb)), ((kb, pb), (ka, pa))):
            here, there = by_key[k_here], by_key[k_there]
            ph, pt = here.portals[p_here], there.portals[p_there]
            script = f"scripts/door_{k_here}_{p_here}.lua"
            ax, az = pt["arrive"]
            with open(os.path.join(out, script), "w") as f:
                f.write(DOOR_SCRIPT.format(
                    here=here.name.lower(), there=there.name.lower(),
                    x=raw(ax), y=raw(-PLAYER_HEIGHT), z=raw(az),
                    yaw=pt["arrive_yaw_pi"], camera=f"{there.name} cam"))
            objects.append(obj(f"Door {here.name} {p_here}", ph["trigger_centre"], components=[{
                "type": "trigger", "size": list(ph["trigger_size"]), "lua": script}]))

    body = player_body()
    with open(os.path.join(out, "meshes/archivist.mesh"), "w") as f:
        json.dump(body.json(), f, indent=1)
    shutil.copy(os.path.join(ROOT, "lua", "archivist.lua"), os.path.join(out, "scripts", "archivist.lua"))
    start = (0.0, 0.0, -2.5)
    objects.append(obj("Player", start, components=[{
        "type": "player", "playerHeight": PLAYER_HEIGHT, "playerRadius": 0.4, "moveSpeed": 2.0, "sprintSpeed": 4.0}]))
    objects.append(obj("Archivist", start, components=[
        mesh_c("meshes/archivist.mesh", "textures/robe.png"),
        {"type": "script", "lua": "scripts/archivist.lua"}]))

    scene = {
        "format": "splashedit-ng/scene",
        "version": 1,
        "settings": {
            "gteScaling": GTE_SCALING,
            "sceneType": "interior",
            "fog": {"enabled": False, "color": [0.05, 0.04, 0.03], "density": 5},
            "networkId": "",
            "script": None,
            "ambient": [0.12, 0.10, 0.09],
        },
        "objects": objects,
    }
    with open(os.path.join(out, "the_stacks.scene"), "w") as f:
        json.dump(scene, f, indent=2)
        f.write("\n")
    return os.path.join(out, "the_stacks.scene")


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "project")
    print(build(out))
