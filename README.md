# The Stacks

A small fixed-camera adventure for the PlayStation, built on [psxsplash](https://github.com/psxsplash/psxsplash).
The library rearranges itself every run, and every piece of the game is produced by code: a Python
generator writes a splashedit-ng project (scenes, meshes, textures, Lua), and splashedit-ng's own
exporter builds the disc. There is no C or C++ in the game.

Status: a whole floor plays start to finish in PCSX-Redux and from the CD image, and on a real
SCPH-5501 with the files served over the serial port. The floor plan is
generated at runtime from a seed, guaranteed solvable; each room is its own scene, streamed as you
walk through a door; you find the keys, open the locks, and carry the chained books back to the shelf.
See [DESIGN.md](DESIGN.md).

![A floor of The Stacks, from the title to the last book shelved](shots/the-stacks-floor.png)

The same floor on the SCPH-5501, played by `tools/tour.sh`'s build:

![The Stacks on a PlayStation, from the title to the last book shelved](shots/the-stacks-ps1.png)

## Building

    SPLASHEDIT=<splashedit> SPLASHPACK_CLI=<splashpack-cli> ./build.sh [out]

generates `out/project` (open it in splashedit-ng), bakes its fixed cameras with the editor under
xvfb, and exports the game to `out/game`. With `ENGINE_CD` set it also writes a `out/thestacks.bin`
disc image. `ONLY="chapel reading" ./build.sh` bakes just those rooms, to look at one.

`REDUX=<pcsx-redux> BIOS=<openbios.bin> ENGINE=<psxsplash.ps-exe> tools/play.sh out shots/` boots the
game in a headless PCSX-Redux and plays a whole floor on the pad, start to finish.

`tools/tour.sh out tour/ [seed]` makes a copy that plays itself with no pad, for a real console: it goes
through the whole floor and prints each room's frame time and the position of the music.

## The floor

`lua/library.lua` is the graph generator and lock solver, plain Lua that runs on the console and under
a desktop Lua. `tests/library.lua` (run by `tools/test.sh`, and in CI) rolls thousands of floors and
checks every one is finishable, with a second solver that shares no code and two red arms that must be
caught. `gen/` writes the project; `lua/` is the game.
