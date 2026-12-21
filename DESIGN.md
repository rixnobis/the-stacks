# The Stacks - design

A small fixed-camera adventure for the PlayStation, in the line of Alone in the Dark and Maupiti
Island, built on psxsplash. Everything in the game is produced by code: a Python generator writes a
splashedit-ng project (scenes, Lua scripts, imported assets), and splashedit-ng's own exporter builds
the disc. There is no C or C++ in the game. Where the engine or the editor falls short, the fix goes
upstream as a psxsplash or splashedit-ng pull request.

## Premise

You are the night archivist of a monastery library that rearranges itself every time the bell rings.
The abbot locked you in at dusk with one instruction: shelve the seven chained books before the bell
rings at dawn, or the library keeps you. The rooms you know are still there, but tonight they are
joined differently, and the keys you need are in rooms you have not reached yet.

The premise is there to justify the main mechanic: **the floor plan is generated at runtime, so every
run is a new library**, and the game guarantees each one can be finished.

## The run

- A run is one night. The seed comes from how long the title screen waited for Start.
- The library is 12-20 rooms on two or three floors, joined by doors, stairs and a few secret passages.
- Seven chained books are hidden in it. Each sits behind some lock: a locked door, a stuck shelf, a
  dark room, a riddle lectern. Shelving all seven in the reading room ends the run.
- A candle burns down in real time (about 25 minutes). Candle stubs found in rooms add time. When it
  goes out, the run ends at the last shelved book.
- One "keeper" walks the corridors on a schedule and must be avoided: there is no combat, only a
  moving obstacle and the tension of hearing it.

## Generation: graph first, geometry second

The generator works on the room GRAPH.

1. **Blocks.** A block is one hand-made (well, script-made) room: its geometry, its fixed camera
   views, its portals (door positions with a direction and a size class) and its props. Blocks are
   authored once, by the Python generator, from the asset pack.
2. **Graph.** At the start of a run, Lua picks blocks and joins them portal to portal into a connected
   graph: a reading room at the root, floors joined by stair blocks, dead ends allowed.
3. **Locks and keys.** Locks are placed on edges and rooms; keys (iron keys, a lantern, a crank
   handle, the three halves of a riddle) are placed only in rooms reachable *before* the lock they
   open, by a search from the start room that treats each lock as open once its key is reachable.
   That is the whole solvability guarantee, and it is checked by the same function that places them:
   a run that fails the check is re-rolled from the next seed, never patched up.
4. **Books.** The seven books are the leaves of the lock tree, so the deepest locks guard them.

The graph code is plain Lua with no engine calls, so the same file runs on the console and under a
desktop Lua in CI, where it is fed thousands of seeds and every one is checked for solvability, room
count and lock depth.

### Why rooms do not need to be stitched

With fixed cameras, the player only ever sees one room. So v1 does not place geometry at runtime at
all: every block lives in the scene at its own fixed spot, far from the others, and walking through a
portal moves the player to the matching portal of the target block and cuts the camera. The graph
decides which block is behind which door; the blocks themselves never move. That avoids runtime
collision and navigation stitching completely.

If the gameplay shows that real continuous spaces (a long gallery seen from two rooms) are worth it,
runtime block placement with stitched collision becomes an engine proposal for psxsplash.

## Rooms

Built mostly from the Gothic Library pack, plus procedural props:

| Block | Portals | Notes |
|---|---|---|
| Reading room | 2-4 | Start and end. The shelf for the seven books. |
| Stacks (narrow, long, cross) | 2-4 | Most of the library. Shelves as cover from the keeper. |
| Scriptorium | 1-2 | Desks, the riddle lectern. |
| Stairwell (up, down) | 2 | Joins floors. Always one per floor transition. |
| Chained-book alcove | 1 | Dead end holding a book. |
| Chapel | 1-3 | Dark room: needs the lantern. |
| Bell tower base | 1 | The dawn bell; a clock you can see. |
| Cellar archive | 1-2 | Lower floor, flooded floor tiles. |
| Secret passage | 2 | Behind a stuck shelf; the crank opens it. |

Each block carries two or three fixed camera views and switches between them by trigger zones, the
classic way.

## Cameras and rendering

- Fixed cameras per room, cut on trigger zones and on portals.
- Where a camera never moves, its view is baked into a background image with depth (splashedit-ng's
  fixed-camera bake), and only the player, the keeper and moving props are real geometry. That is
  what lets a PS1 draw a dense, detailed library at a steady frame rate.
- Low-key lighting: the player carries a candle, which is a point light. The lantern lights the dark
  rooms.

## VRAM and streaming (decided 2026-12-21)

A baked 8-bpp fixed-camera background costs 262,144 bytes of texture (25% of the PS1's 1 MB of VRAM)
plus about 3,800 bytes of CLUTs. One scene's geometry and the two framebuffers come to 373,008 bytes
measured (`splashpack-cli export --stats` on the reading room: framebuffers 307,200, geometry atlases
65,536, CLUTs 272). So one room with one baked background fits in about 639 KB of 1 MB, with room to
spare. Putting more backgrounds in one scene was measured against the leading option: two in a scene
is 834,184 bytes, three is 966,688, and four fails to export at all ("an atlas does not fit in VRAM").
So two or three fit but leave no headroom, and the room count a floor needs cannot live in one scene.

The decision is therefore **one scene per room (block), streamed by `Scene.Load` as the player walks
through a door.** Each scene holds a single baked background, well inside VRAM, so no smaller
backgrounds and no lower bit depth are needed. The engine frees the old scene's VRAM, SPU and
splashpack before it uploads the next (`SceneManager::loadScene`), so transitions replace VRAM rather
than accumulate it. The whole floor is generated once per run from a seed and re-derived in each room
from that seed, and what the player has done travels between rooms in `Persist` (books and keys held,
locks turned, books shelved). A door is a trigger that sets the destination and loads its scene; the
camera cut is free because the new scene starts on its own background.

The blocks are not placed in one world at all, then: each block kind is exported as its own scene and
reused for every room of that kind, configured per room at load time (which doors are walled or
locked, whether a book or key lies there). Runtime block placement with stitched collision stays an
engine proposal for later, if continuous spaces ever earn it.

Confirmed in Redux: a whole eight-room floor plays start to finish this way, over PCdrv and booted
from the CD image, across five seeds. Each `Scene.Load` reads about 60-130 sectors of LZ4 and takes
roughly one second at double speed, and VRAM never climbs across the run because each scene replaces
the last. A `keep3dInFixedCameras` speck of geometry carries the per-frame game logic (a script-only
object is not ticked every frame; a mesh-bearing one is).

## Music and sound

- XM modules, written by a Python script in the same way as the FORTY-ONE CYCLES score: every
  sample is generated, so there is nothing to license and no SoundFont. The modules are sized to
  SPU RAM at conversion time.
- Three pieces: the title, the night (calm, varied per floor), and the keeper (layered in when it is
  near).
- Sound effects are generated too: page turns, chains, the bell, footsteps on stone and on water.

## Content in code

- `gen/` (Python) writes the splashedit-ng project: one scene per floor set, every block, the
  imported assets with their import settings, and the Lua scripts.
- `lua/` is the game: the graph generator, the lock solver, the player, the keeper, the candle, the
  UI. It is copied into the project as ordinary splashedit-ng scripts.
- The output is a normal splashedit-ng project that anyone can open, browse and edit. Acceptance
  for every generated project: it opens with no warnings; a load-and-save round trip in splashedit-ng
  changes no file; splashedit-ng's own exporter builds it, and it boots in Redux and on a console;
  everything shows up in the editor's panels; an edit made by hand in the editor survives the next
  export.

## Assets

- **PS1/PSX Gothic Library Pack** by Free Range Devs, licence CC-BY: "Assets by FreeRangeDevs".
  Imported through splashedit-ng's FBX importer, atlases checked after the 4/8-bpp quantizer.
- Anything else is procedural, or sourced with a licence that allows shipping it in a public repo.
  No generative image models anywhere.
- `PROVENANCE.md` lists every asset: where it came from, its licence, and what was done to it.

## What the engine and editor need

Each of these is an upstream pull request, in the order the game needs them:

1. **Spawn pools** (psxsplash#142, open): books, candle stubs and keys are pooled objects placed by
   the generator at runtime.
2. **Fixed-camera backgrounds** in the editor (splashedit-ng#234, open), so baked rooms come out of
   the normal export.
3. **XM playback** in psxsplash, using nugget's xmplayer, with a Lua API (play, stop, volume, and a
   pattern/row callback for sync) and the editor import of `.xm` files. Today psxsplash plays CD-DA
   and SPU samples only.
4. **A project-level build** in splashedit-ng's CLI: one call that builds every scene and the disc
   from the project file. Until then the game's build script lists the scenes itself.
5. **Teleport with a camera cut**, if `Entity.SetPosition` on the player plus a camera switch leaves a
   frame of the wrong view; to be measured on the first two blocks before anything is proposed.

## Milestones

1. Done. This document, and the repository.
2. Done. The graph generator and lock solver in Lua, with the desktop seed check in CI.
3. Done. Two blocks built by the generator, walking between them in Redux. First screenshot.
4. In progress. All block kinds built and streamed one scene per room; a whole floor plays start to
   finish in Redux and from the CD image, finding the keys, opening the locks, carrying the three
   books back to the shelf. Still to add: the keeper, the candle timer, and the full seven books.
5. Music and sound. Real hardware.
