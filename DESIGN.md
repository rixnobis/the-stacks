# The Stacks - design

A small fixed-camera adventure for the PlayStation, in the line of Alone in the Dark and Maupiti
Island, built on psxsplash. Everything in the game is produced by code: a Python generator writes a
splashedit-ng project (scenes, Lua scripts, imported assets), and splashedit-ng's own exporter builds
the disc. There is no C or C++ in the game. Where the engine or the editor falls short, the fix goes
upstream as a psxsplash or splashedit-ng pull request.

## Premise

You are the night archivist of a monastery library that rearranges itself every time the bell rings.
The abbot locked you in at dusk with one instruction: shelve the chained books before the bell
rings at dawn, or the library keeps you. The rooms you know are still there, but tonight they are
joined differently, and the keys you need are in rooms you have not reached yet.

The premise is there to justify the main mechanic: **the floor plan is generated at runtime, so every
run is a new library**, and the game guarantees each one can be finished.

## The run

- A run is one night, and there are four of them: 8, 10, 13 and 15 rooms, with one to three locked doors
  and three, five, seven and seven books. Finishing one opens the next, losing one means trying it again
  in another library, and the last has its own ending. The memory card keeps the night reached. The
  numbers are `NIGHTS` in `gen/stacks.py`.
- The seed of a night comes from the frame at which Start was pressed, counted from power-on.
- Each chained book has a page to read, written by an earlier archivist (`gen/books.py`). Nothing moves
  while it is open, the candle included. Shelving all of them in the reading room ends the night.
- A candle burns down in real time, eight or nine minutes of it. A stub, found in some of the rooms that
  hold nothing else, adds a minute. When it goes out, the night is lost.
- One "keeper" walks the floor all night, a room every 28 seconds on the first
  night down to 18 on the last, by a route that follows from the seed and the keys carried. He must be
  avoided: there is no combat. Next door, his footsteps are
  heard and from which side. He leaves alone the rooms where his own door would be the only one the
  archivist can open, unless he has nowhere else to go. In a room he walks between the doors; if he
  sees the archivist he follows, slower than they walk. Being caught costs a minute of candle and a
  walk back to the reading room, where he never comes. It never costs a book or a key, so it cannot
  make a floor unfinishable.

## Generation: graph first, geometry second

The generator works on the room GRAPH.

1. **Blocks.** A block is one script-made room: its geometry, its fixed camera views, its doors and its
   props, all written by the Python generator.
2. **Graph.** At the start of a night, Lua picks blocks and joins them door to door on a grid, from the
   reading room outwards. Neighbours that both have a door on the shared side mostly get it opened, so
   one floor in ten or so has a loop.
3. **Locks and keys.** Locks go on doors with no way round. Each key goes in a room that can be reached
   with the keys placed before it. The same code then plays the floor through, and a floor that cannot be
   finished, or that does not need every one of its keys, is rolled again from the next seed.
4. **Books.** The first ones go behind the last locks, so the deepest locks guard them.

The graph code is plain Lua with no engine calls, so the same file runs on the console and under a
desktop Lua in CI, where every night is fed thousands of seeds and each floor is played by a second
solver that shares no code with the first.

### Why rooms do not need to be stitched

With fixed cameras, the player only ever sees one room. So v1 does not place geometry at runtime at
all: every block is a scene of its own, and walking through a door loads the target block's scene with
the player at the matching door. The graph decides which block is behind which door. That avoids runtime
collision and navigation stitching completely.

If the gameplay shows that real continuous spaces (a long gallery seen from two rooms) are worth it,
runtime block placement with stitched collision becomes an engine proposal for psxsplash.

## Rooms

Seven blocks, in `gen/rooms.py`: the reading room, where a night starts and ends, then the aisle, the
cross, the scriptorium, the chapel, the gallery and the alcove. Every room is seen from the south, over a
low sill, so its doors are all in view and north is up the screen. Six have one camera; the aisle has two,
cut by trigger zones.

## Cameras and rendering

- Fixed cameras per room, cut on trigger zones and on portals.
- Where a camera never moves, its view is baked into a background image with depth (splashedit-ng's
  fixed-camera bake), and only the player, the keeper and moving props are real geometry. That is
  what lets a PS1 draw a dense, detailed library at a steady frame rate.
- Low-key lighting: candles, and moonlight from the leaded windows, all in the bakes.

## VRAM and streaming (decided 2026-12-21)

Measured with `splashpack-cli export --stats`, framebuffers (307,200 bytes) and room textures included,
out of 1,048,576: the rooms with one baked 8-bpp camera take 570,856 to 636,560 bytes, the aisle with
two takes 834,184, a third camera in that scene makes it 966,688, and a fourth does not export ("an
atlas does not fit in VRAM"). A floor needs eight cameras or more, so a scene per floor is out. Halving
the backgrounds would still not get there, and would cost the picture.

The decision is therefore **one scene per room (block), streamed by `Scene.Load` as the player walks
through a door.** Each scene holds one or two baked backgrounds, well inside VRAM, so no smaller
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

Played in Redux at the time: whole eight-room floors, four seeds over PCdrv and one booted from the CD image. From
the CD, a door took 97 to 150 frames at 60 Hz from the last frame in one room to standing in the next,
fade included, with 62 to 126 sectors to read. That is the price of the plan, and it is about what the
genre's door sequences always cost.

## Music and sound

- XM modules, written by a Python script in the same way as the FORTY-ONE CYCLES score: every
  sample is generated, so there is nothing to license and no SoundFont. The modules are sized to
  SPU RAM at conversion time.
- One piece, the night, plays from the title on, straight through the doors. The keeper has a sound of
  his own instead of a piece.
- Sound effects are generated too: steps, doors, locks, keys, pages, the snuffed candle, the bell.

## Content in code

- `gen/` (Python) writes the splashedit-ng project: one scene per block, the
  imported assets with their import settings, and the Lua scripts.
- `lua/` is the game: the graph generator, the lock solver, the player, the keeper, the candle, the
  UI. It is copied into the project as ordinary splashedit-ng scripts.
- The output is a normal splashedit-ng project that anyone can open, browse and edit. Acceptance
  for every generated project: it opens with no warnings; a load-and-save round trip in splashedit-ng
  changes no file; splashedit-ng's own exporter builds it, and it boots in Redux and on a console;
  everything shows up in the editor's panels; an edit made by hand in the editor survives the next
  export.

## Assets

- Everything is procedural, computed by the scripts in `gen/`. No generative image models anywhere.
- `PROVENANCE.md` lists every asset: where it came from, its licence, and what was done to it.

## What the engine and the editor gained

- **XM songs in psxsplash** (psxsplash#195, splashedit-ng#519): `Music.Play` and the editor's song list.
- **A voice for each of several sounds started at once** (psxsplash#217).
- Used as they came: fixed-camera backgrounds, the agent component, the memory card API, `Persist`.

## Milestones

1. Done. This document, and the repository.
2. Done. The graph generator and lock solver in Lua, with the desktop seed check in CI. Two blocks, walking
   between them in Redux.
3. Done. All blocks, one scene per room; a whole floor plays start to finish in Redux and from the CD image.
4. Done. Seven books, the candle, the keeper, music and sound; a floor that plays itself on an SCPH-5501.
5. In progress. Four nights, the pages, the save, and a disc image to download.
