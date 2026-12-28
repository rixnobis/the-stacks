"""The blocks: the kinds of room a floor is made of. One block is one scene.

Every room is seen from the south, over a low sill where the south wall would be, so all four
doors are in view and north is always up the screen. +X is east, +Z is north, floor at y 0.
"""

import math

from craft import (BRASS, IRON, STATIC, WALL_HEIGHT, Mesh, grid_floor, mesh_c, obj, quat_yaw_pitch, wall)  # noqa: F401

DOOR_W, DOOR_H = 1.4, 2.6
ARRIVE = 2.0        # metres inside a door that the player comes in at
REACH = 1.0         # how deep into the room a door's trigger reaches
SIDES = {1: "north", 2: "east", 3: "south", 4: "west"}
CANDLE = (1.0, 0.70, 0.40)
MOON = (0.45, 0.60, 1.0)

ITEM = [{"type": "interactable", "radius": 1.7, "button": 14, "repeatable": True, "cooldownFrames": 30,
         "showPrompt": True, "promptCanvas": "prompt", "lineOfSight": False},
        {"type": "script", "lua": "scripts/item.lua"}]


class Room:
    """A block being built: its objects, its meshes and the numbers the game needs."""

    def __init__(self, name, hx, hz, doors, count, floor="flagstone", walls="wall"):
        self.name, self.hx, self.hz, self.doors, self.count = name, hx, hz, doors, count
        self.objects, self.meshes = [], {}
        self.cameras = []   # (name, z from, z to)
        self.places = {"size": (hx, hz)}    # what tools/play.lua walks to: name -> x, z
        self.pieces = []    # the furniture's footprints: name, x0, z0, x1, z1
        self.add("floor", grid_floor(-hx, -hz, hx, hz), floor, extra=[STATIC])
        for d in (1, 2, 4):
            axis, at, a, facing = {1: ("x", hz, hx, -1), 2: ("z", hx, hz, -1), 4: ("z", -hx, hz, +1)}[d]
            opening = (0.0, DOOR_W, DOOR_H) if d in doors else None
            self.fixed(f"{SIDES[d]}_wall", wall(axis, at, -a, a, facing, door=opening), walls)
        sill = Mesh()
        for x0, x1 in ((-hx, -DOOR_W / 2), (DOOR_W / 2, hx)) if 3 in doors else ((-hx, hx),):
            sill.box(x0, 0.0, -hz - 0.3, x1, 0.35, -hz, uv=(2.0, 2.0))
        self.fixed("sill", sill, walls)
        for d in doors:
            self.door(d)

    # -- pieces

    def add(self, name, mesh, texture, pos=(0, 0, 0), extra=(), active=True, **kw):
        path = f"meshes/{self.name}_{name.lower().replace(' ', "_")}.mesh"
        self.meshes[path] = mesh
        o = obj(name, pos, components=[mesh_c(path, f"textures/{texture}.png", **kw), *extra])
        if not active:
            o["startActive"] = False
        self.objects.append(o)

    def fixed(self, name, mesh, texture, **kw):
        self.add(name, mesh, texture, **kw)

    def solid(self, name, mesh, texture, **kw):
        """Furniture: nothing walks into it or stands on it (see lid)."""
        self.fixed(name, mesh, texture, **kw)
        x, z = mesh.p[0::3], mesh.p[2::3]
        self.pieces.append((name, min(x), min(z), max(x), max(z)))

    def lid(self):
        """What keeps the archivist and the keeper out of the furniture. The exporter makes a floor of
        everything static that is flat and has headroom, so a static bookcase gets one on its base and
        one on its top. Only the room's floor and this are static: over each footprint a row of slats,
        0.5 to 1.2 m up. They leave no headroom below and are too steep to stand on (51 degrees, the
        exporter's limit is 46; it ignores faces that look down, or a flat one would do). Never drawn."""
        m = Mesh()
        for _, x0, z0, x1, z1 in self.pieces:
            n = math.ceil((z1 - z0) / 0.55)
            d = (z1 - z0) / n
            for z in (z0 + k * d for k in range(n)):
                m.quad((x0, 0.5, z), (x1, 0.5, z), (x1, 0.5 + 1.25 * d, z + d), (x0, 0.5 + 1.25 * d, z + d), (0, 0.62, -0.78))
        self.add("lid", m, "wood", extra=[STATIC], active=False)

    def light(self, name, pos, colour=CANDLE, intensity=1.5, reach=8.0):
        self.objects.append(obj(name, pos, components=[{
            "type": "light", "kind": "point", "color": list(colour), "intensity": intensity * 1.3, "range": reach,
            "spotAngle": 30.0, "innerSpotAngle": 0.0, "enabled": True}]))

    def camera(self, pos, yaw, pitch, h=200, z=None):
        name = f"{self.name} cam {len(self.cameras) + 1}"
        self.objects.append(obj(name, pos, quat_yaw_pitch(yaw, pitch), [{
            "type": "fixedCamera", "h": h, "layers": 8, "bitDepth": 8, "showAtStart": not self.cameras,
            "bakeQuality": "full", "bake": None}]))
        self.cameras.append((name, *(z or (-self.hz, self.hz))))

    def door(self, d):
        """A door side: its trigger, a runner on the floor, and what may be standing in it tonight."""
        hx, hz, w = self.hx, self.hz, DOOR_W / 2

        def across(depth0, depth1, y0, y1, half):   # a box in the doorway, depths measured into the wall
            if d == 1:
                return (-half, y0, hz + depth0, half, y1, hz + depth1)
            if d == 3:
                return (-half, y0, -hz - depth1, half, y1, -hz - depth0)
            if d == 2:
                return (hx + depth0, y0, -half, hx + depth1, y1, half)
            return (-hx - depth1, y0, -half, -hx - depth0, y1, half)

        centre = {1: (0, 1, hz), 2: (hx, 1, 0), 3: (0, 1, -hz), 4: (-hx, 1, 0)}[d]
        size = (DOOR_W, 2.0, 2 * REACH) if d in (1, 3) else (2 * REACH, 2.0, DOOR_W)
        self.objects.append(obj(f"Door {d}", centre, components=[
            {"type": "trigger", "size": list(size), "lua": f"scripts/door{d}.lua"}]))
        # the runner: U across, V along, worn towards the door
        x, z = centre[0], centre[2]
        m = Mesh()
        r, e = 1.7, 0.5
        if d in (1, 3):
            s = 1 if d == 1 else -1
            m.quad((-e, 0.03, z - s * r), (e, 0.03, z - s * r), (e, 0.03, z), (-e, 0.03, z), (0, 1, 0), (1.0, 1.0))
        else:
            s = 1 if d == 2 else -1
            m.quad((x - s * r, 0.03, -e), (x - s * r, 0.03, e), (x, 0.03, e), (x, 0.03, -e), (0, 1, 0), (1.0, 1.0))
        self.fixed(f"runner {d}", m, "carpet")
        bricks = Mesh()
        bricks.box(*across(0.10, 0.30, 0.0, DOOR_H, w), uv=(1.0, 1.0))
        self.add(f"Bricks {d}", bricks, "brick", active=False)
        for k in (1, 2, 3):
            leaf = Mesh()
            b = across(0.10, 0.22, 0.0, DOOR_H, w)
            leaf.box(*b, uv=(DOOR_W, DOOR_H))
            self.add(f"Lock {d} {k}", leaf, f"door{k}", active=False)

    def case(self, name, x0, z0, x1, z1, height, front, texture="books"):
        """A bookcase: a dark wooden carcass with rows of books set back in its front."""
        frame, books = Mesh(), Mesh()
        t = 0.08
        frame.box(x0, 0.0, z0, x1, 0.15, z1, uv=(1.0, 1.0))
        frame.box(x0, height - t, z0, x1, height, z1, uv=(1.0, 1.0))
        inset = 0.12
        bx0, bz0, bx1, bz1 = x0 + t, z0 + t, x1 - t, z1 - t
        if "n" in front:
            bz1 = z1 - inset
        if "s" in front:
            bz0 = z0 + inset
        if "e" in front:
            bx1 = x1 - inset
        if "w" in front:
            bx0 = x0 + inset
        faces = "".join({"n": "+z", "s": "-z", "e": "+x", "w": "-x"}[c] for c in front)
        books.box(bx0, 0.15, bz0, bx1, height - t, bz1, faces=faces, uv=(1.0, 1.0))
        for x in (x0, x1 - t):          # corner posts
            for z in (z0, z1 - t):
                frame.box(x, 0.15, z, x + t, height - t, z + t, faces="+x-x+z-z", uv=(1.0, 1.0))
        closed = "".join(f for f in ("+x", "-x", "+z", "-z") if f not in faces)
        if closed:
            frame.box(x0 + 0.01, 0.15, z0 + 0.01, x1 - 0.01, height - t, z1 - 0.01, faces=closed, uv=(1.0, 1.0))
        self.solid(name, frame, "wood")
        self.fixed(name + " books", books, texture)

    def table(self, name, x, z, w, d, h=0.8):
        m = Mesh()
        m.box(x - w / 2, h - 0.09, z - d / 2, x + w / 2, h, z + d / 2, uv=(1.0, 1.0))
        for sx in (-1, 1):
            for sz in (-1, 1):
                cx, cz = x + sx * (w / 2 - 0.12), z + sz * (d / 2 - 0.12)
                m.box(cx - 0.07, 0.0, cz - 0.07, cx + 0.07, h - 0.09, cz + 0.07, faces="+x-x+z-z", uv=(1.0, 1.0))
        self.solid(name, m, "wood")

    def candle(self, name, x, y, z, intensity=1.5, reach=8.0):
        stick, flame = Mesh(), Mesh()
        stick.box(x - 0.05, y, z - 0.05, x + 0.05, y + 0.28, z + 0.05, uv=(1.0, 1.0))
        flame.box(x - 0.035, y + 0.29, z - 0.035, x + 0.035, y + 0.42, z + 0.035, uv=(1.0, 1.0))
        self.fixed(name + " stick", stick, "wax", flat=110)
        self.fixed(name + " flame", flame, "flame", flat=128)
        self.light(name + " light", (x, y + 0.7, z), intensity=intensity, reach=reach)

    def window(self, name, z=None, x=None, w=1.0, y0=1.6, y1=3.4):
        """A leaded window in the north wall at x, or in the east wall at z, with moonlight."""
        m = Mesh()
        if x is not None:
            at = self.hz - 0.03
            m.quad((x - w / 2, y0, at), (x + w / 2, y0, at), (x + w / 2, y1, at), (x - w / 2, y1, at), (0, 0, -1), (1, 1))
            pos = (x, 2.4, self.hz - 0.8)
        else:
            at = self.hx - 0.03
            m.quad((at, y0, z - w / 2), (at, y0, z + w / 2), (at, y1, z + w / 2), (at, y1, z - w / 2), (-1, 0, 0), (1, 1))
            pos = (self.hx - 0.8, 2.4, z)
        self.fixed(name, m, "window", flat=128)
        self.light(name + " light", pos, MOON, 0.8, 5.0)

    def spots(self, book, key):
        """Two stands: one for a chained book, one for a key. Empty when there is nothing tonight."""
        self.places.update(book=book, key=key)
        for name, (x, z) in (("book stand", book), ("key stand", key)):
            m = Mesh()
            m.box(x - 0.28, 0.0, z - 0.28, x + 0.28, 0.12, z + 0.28, uv=(1.0, 1.0))
            m.box(x - 0.16, 0.12, z - 0.16, x + 0.16, 0.85, z + 0.16, faces="+x-x+z-z", uv=(1.0, 1.0))
            m.box(x - 0.30, 0.85, z - 0.30, x + 0.30, 0.95, z + 0.30, uv=(1.0, 1.0))
            self.solid(name, m, "darkstone")
        self.add("Book", book_mesh(), "leather", pos=(book[0], 1.25, book[1]), extra=ITEM, active=False, flat=150)
        # on nights when a room has neither, there may be a candle stub on the book's stand
        stub = Mesh()
        stub.box(-0.13, -0.13, -0.13, 0.13, 0.13, 0.13, uv=(1.0, 1.0))
        stub.box(-0.03, 0.13, -0.03, 0.03, 0.22, 0.03, uv=(1.0, 1.0))
        self.add("Stub", stub, "wax", pos=(book[0], 1.1, book[1]), extra=ITEM, active=False, flat=140)
        for k, metal in ((1, "iron"), (2, "brass"), (3, "silver")):
            self.add(f"Key {k}", key_mesh(), metal, pos=(key[0], 1.3, key[1]), extra=ITEM, active=False, flat=150)

    def arrivals(self):
        """door side -> x, z, facing in half turns, camera. 0 is where a run starts."""
        hx, hz = self.hx - ARRIVE, self.hz - ARRIVE
        out = {0: (0.0, 0.0, 0)}
        for d in self.doors:
            out[d] = {1: (0.0, hz, 2), 2: (hx, 0.0, 3), 3: (0.0, -hz, 0), 4: (-hx, 0.0, 1)}[d]
        return {d: (x, z, q, next(n for n, a, b in self.cameras if a <= z <= b)) for d, (x, z, q) in out.items()}


def book_mesh():
    m = Mesh()
    m.box(-0.20, -0.26, -0.07, 0.20, 0.26, 0.07, uv=(1.0, 1.0))
    return m


def key_mesh():
    m = Mesh()
    m.box(-0.04, -0.28, -0.04, 0.04, 0.10, 0.04, uv=(1.0, 1.0))
    for x0, y0, x1, y1 in ((-0.16, 0.10, 0.16, 0.17), (-0.16, 0.31, 0.16, 0.38),
                           (-0.16, 0.17, -0.09, 0.31), (0.09, 0.17, 0.16, 0.31),
                           (0.04, -0.28, 0.17, -0.21), (0.04, -0.16, 0.14, -0.10)):
        m.box(x0, y0, -0.04, x1, y1, 0.04, uv=(1.0, 1.0))
    return m


# ---------------------------------------------------------------- the blocks


def reading():
    r = Room("reading", 5.0, 4.0, (1, 2, 4), 3)
    r.case("home shelf", -4.6, 3.4, -1.5, 4.0, 2.4, "s")
    r.case("north case", 1.5, 3.4, 4.6, 4.0, 2.4, "s")
    r.table("reading table", -2.7, -2.3, 2.2, 1.1)
    r.table("small table", 3.0, -2.4, 1.4, 1.0)
    r.candle("table candle", -2.0, 0.8, -2.3, 1.6, 9.0)
    r.candle("desk candle", 3.2, 0.8, -2.3, 1.2, 7.0)
    r.light("shelf lamp", (-3.0, 3.3, 2.2), intensity=1.0, reach=5.0)
    # the register on the shelf is what takes the books; they line up beside it
    register = Mesh()
    register.box(-0.22, -0.03, -0.16, 0.22, 0.03, 0.16, uv=(1.0, 1.0))
    stand = Mesh()
    stand.box(-3.35, 0.0, 2.55, -2.75, 1.0, 3.0, uv=(1.0, 1.0))
    r.solid("register stand", stand, "wood")
    r.add("Shelf", register, "paper", pos=(-3.05, 1.05, 2.78), flat=128, extra=[
        {"type": "interactable", "radius": 2.0, "button": 14, "repeatable": True, "cooldownFrames": 30,
         "showPrompt": True, "promptCanvas": "prompt", "lineOfSight": False},
        {"type": "script", "lua": "scripts/shelf.lua"}])
    r.places["shelf"] = (-3.05, 2.78)
    for b in range(1, 8):
        r.add(f"Shelved {b}", book_mesh(), "leather", pos=(-4.7 + 0.42 * b, 2.68, 3.6), active=False, flat=150)
    r.camera((-1.2, 6.0, -8.4), 7.0, 36.0)
    return r


def aisle():
    r = Room("aisle", 2.6, 6.0, (1, 3), 2, floor="flagstone")
    for k, (a, b) in enumerate(((-5.4, -2.2), (-1.6, 1.6), (2.2, 5.4))):
        r.case(f"west case {k}", -2.6, a, -2.0, b, 2.9, "e")
        r.case(f"east case {k}", 2.0, a, 2.6, b, 2.9, "w")
    r.spots(book=(1.45, 3.8), key=(-1.45, -2.6))
    r.light("near lamp", (0.0, 3.2, -3.4), intensity=1.3, reach=6.5)
    r.light("far lamp", (0.0, 3.2, 3.2), intensity=1.4, reach=7.0)
    r.camera((-0.6, 5.2, -9.6), 4.0, 33.0, z=(-6.0, 0.0))
    r.camera((0.9, 4.6, -3.2), -7.0, 33.0, z=(0.0, 6.0))
    return r


def cross():
    r = Room("cross", 4.6, 4.6, (1, 2, 3, 4), 4)
    r.case("north west case", -4.2, 1.6, -1.6, 4.0, 2.6, "se")
    r.case("north east case", 1.6, 1.6, 4.2, 4.0, 2.6, "sw")
    r.case("south west case", -4.2, -3.6, -2.0, -2.2, 1.3, "sn")
    r.case("south east case", 2.0, -3.6, 4.2, -2.2, 1.3, "sn")
    r.spots(book=(2.4, 0.0 - 1.35), key=(-2.4, -1.35))
    r.candle("west candle", -3.1, 1.3, -2.9, 1.5, 8.0)
    r.candle("east candle", 3.1, 1.3, -2.9, 1.5, 8.0)
    r.light("heart lamp", (0.0, 3.4, 1.0), intensity=1.1, reach=6.0)
    r.camera((-1.0, 6.4, -9.0), 6.0, 37.0)
    return r


def scriptorium():
    r = Room("scriptorium", 4.6, 3.6, (2, 3), 2)
    for k, x in enumerate((-3.2, 0.2)):
        r.table(f"desk {k}", x, 2.4, 1.9, 1.0, 0.95)
        page = Mesh()
        page.box(x - 0.35, 0.95, 2.15, x + 0.35, 0.98, 2.65, uv=(1.0, 1.0))
        r.fixed(f"page {k}", page, "paper")
        r.candle(f"desk candle {k}", x + 0.7, 0.95, 2.6, 1.3, 7.0)
        r.window(f"window {k}", x=x)
    r.case("west case", -4.6, -2.6, -4.0, 1.0, 2.4, "e")
    r.table("long desk", -2.0, -1.9, 2.0, 0.9, 0.95)
    r.spots(book=(3.0, 2.5), key=(2.6, -2.2))
    r.light("room lamp", (1.0, 3.2, -0.8), intensity=0.9, reach=6.0)
    r.camera((-1.4, 5.8, -7.8), 8.0, 36.0)
    return r


def chapel():
    r = Room("chapel", 4.2, 5.0, (1, 3, 4), 3, walls="darkstone")
    altar = Mesh()
    altar.box(2.5, 0.0, -1.0, 3.5, 1.0, 1.0, uv=(1.0, 1.0))
    altar.box(2.4, 1.0, -1.1, 3.6, 1.12, 1.1, uv=(1.0, 1.0))
    r.solid("altar", altar, "darkstone")
    r.candle("altar candle a", 3.0, 1.12, -0.7, 1.2, 7.0)
    r.candle("altar candle b", 3.0, 1.12, 0.7, 1.2, 7.0)
    for k, (x, z) in enumerate(((-2.6, 2.4), (-1.4, 2.4), (-2.6, -2.4), (-1.4, -2.4))):
        m = Mesh()
        m.box(x - 0.22, 0.42, z - 1.1, x + 0.22, 0.50, z + 1.1, uv=(1.0, 1.0))
        m.box(x - 0.24, 0.0, z - 1.1, x - 0.16, 1.05, z + 1.1, uv=(1.0, 1.0))
        m.box(x - 0.2, 0.0, z - 1.1, x + 0.2, 0.42, z - 1.02, faces="+x-x+z-z", uv=(1.0, 1.0))
        m.box(x - 0.2, 0.0, z + 1.02, x + 0.2, 0.42, z + 1.1, faces="+x-x+z-z", uv=(1.0, 1.0))
        r.solid(f"pew {k}", m, "wood")
    r.window("rose window", z=0.0, w=1.6, y0=1.7, y1=3.5)
    r.window("side window", z=3.0, w=0.9)
    r.spots(book=(2.6, 3.4), key=(2.6, -3.2))
    r.light("nave lamp", (-0.6, 3.4, 0.0), intensity=0.8, reach=7.0)
    r.camera((-1.2, 6.6, -9.8), 7.0, 36.0)
    return r


def gallery():
    r = Room("gallery", 6.0, 2.6, (2, 4), 2)
    for k, x in enumerate((-4.4, 0.0, 4.4)):
        r.case(f"case {k}", x - 1.2, 2.0, x + 1.2, 2.6, 2.6, "s")
    for k, x in enumerate((-2.2, 2.2)):
        r.window(f"window {k}", x=x, w=1.2)
    r.spots(book=(-1.8, -1.75), key=(2.4, -1.75))
    r.candle("west candle", -5.3, 0.0, -2.0, 1.2, 6.0)
    r.light("east lamp", (3.6, 3.3, -0.6), intensity=1.4, reach=7.5)
    r.light("west lamp", (-3.0, 3.3, -0.6), intensity=1.4, reach=7.5)
    r.camera((-0.8, 6.4, -9.4), 5.0, 33.0, h=205)
    return r


def alcove():
    r = Room("alcove", 2.6, 2.6, (3,), 1, walls="darkstone")
    r.case("west case", -2.6, -1.6, -2.0, 1.6, 2.2, "e")
    r.case("east case", 2.0, -1.6, 2.6, 1.6, 2.2, "w")
    r.window("window", x=0.0, w=1.0)
    r.spots(book=(-0.8, 1.8), key=(0.8, 1.8))
    r.candle("floor candle", 1.6, 0.0, 2.2, 1.3, 6.0)
    r.light("lamp", (0.0, 3.0, 0.0), intensity=1.1, reach=5.0)
    r.camera((-0.8, 4.8, -6.2), 7.0, 33.0)
    return r


ALL = (reading, aisle, cross, scriptorium, chapel, gallery, alcove)


def build(make):
    r = make()
    r.lid()
    return r
