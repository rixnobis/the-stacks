"""What rooms are made of: procedural textures, meshes and splashedit-ng scene objects."""

import math
import struct
import zlib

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


def tex_darkstone(x, y):
    r, g, b = tex_wall(x + 7, y)
    return (r * 0.62, g * 0.66, b * 0.8)


def tex_brick(x, y):
    # 64x64 rough red-brown brick, the walled-up doors
    row = y // 8
    bx = (x + (8 if row % 2 else 0)) % 16
    if y % 8 < 1 or bx < 1:
        return (92, 84, 74)
    n = 26 * (noise(x, y, 31) - 0.5) + 24 * (noise((x + (8 if row % 2 else 0)) // 16, row, 32) - 0.5)
    return (122 + n, 66 + n * 0.7, 48 + n * 0.5)


def tex_door(metal):
    def tex(x, y):
        # planks upright, two metal bands and a lock plate
        band = 10 <= y < 17 or 47 <= y < 54
        plate = 40 <= x < 54 and 24 <= y < 40
        if plate and 45 <= x < 49 and 28 <= y < 36:
            return (8, 6, 6)
        if band or plate:
            n = 22 * (noise(x, y, 33) - 0.5) + (40 if (x % 12) in (5, 6) and band and y % 37 in (13, 14) else 0)
            return tuple(c + n for c in metal)
        if x % 11 == 0:
            return (30, 18, 10)
        n = 14 * math.sin(y * 0.3 + (x // 11) * 2) + 10 * (noise(x, y, 34) - 0.5)
        return (104 + n, 66 + n * 0.7, 38 + n * 0.4)
    return tex


def tex_carpet(x, y):
    # worn red runner with a gold edge along V
    edge = x < 6 or x >= 58
    n = 18 * (noise(x, y, 35) - 0.5) + 14 * (noise(x // 8, y // 8, 36) - 0.5)
    if edge:
        return (150 + n, 112 + n, 50 + n * 0.5)
    pat = 18 if (abs((x - 32)) + abs((y % 32) - 16)) % 14 < 3 else 0
    return (112 + n + pat, 26 + n * 0.4 + pat, 26 + n * 0.4)


def tex_window(x, y):
    # leaded panes in moonlight
    if x % 16 < 2 or (x + y) % 22 < 2 or (x - y) % 22 < 2:
        return (18, 18, 26)
    n = 30 * (noise((x + y) // 11, (x - y) // 11, 37) - 0.5)
    return (112 + n, 146 + n, 220 + n)


def tex_flat(r, g, b, spread=10):
    return lambda x, y: tuple(c + spread * (noise(x, y, 38) - 0.5) for c in (r, g, b))


IRON, BRASS, SILVER = (84, 92, 112), (206, 158, 58), (214, 222, 232)

TEXTURES = {
    "darkstone": tex_darkstone,
    "brick": tex_brick,
    "door1": tex_door(IRON),
    "door2": tex_door(BRASS),
    "door3": tex_door(SILVER),
    "carpet": tex_carpet,
    "window": tex_window,
    "iron": tex_flat(*IRON),
    "brass": tex_flat(*BRASS),
    "silver": tex_flat(*SILVER),
    "leather": tex_flat(150, 34, 30),
    "paper": tex_flat(224, 208, 168),
    "flame": tex_flat(255, 214, 130),
    "wax": tex_flat(220, 206, 170),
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


def mesh_c(path, texture, colour=(1, 1, 1, 1), bit_depth=8, keep3d=False, flat=None):
    """keep3d: drawn as 3D over the baked cameras. flat: an unlit grey level instead of baked light."""
    c = {
        "type": "mesh",
        "mesh": path,
        "materials": [{"texture": texture, "color": list(colour)}],
        "bitDepth": bit_depth,
        "vertexColors": "baked" if flat is None else "flat",
        "flatColor": [flat or 128] * 3,
        "smoothNormals": False,
        "uvOffsetMaterial": 0,
    }
    if keep3d:
        c["keep3dInFixedCameras"] = True
    return c


STATIC = {"type": "collider", "kind": "static"}


def raw(metres):
    """Metres -> the 20.12 GTE number psxsplash's Player.SetPosition takes (raw form)."""
    return round(metres / GTE_SCALING * 4096)


