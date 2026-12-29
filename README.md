# The Stacks

A small fixed-camera adventure for the PlayStation, built on [psxsplash](https://github.com/psxsplash/psxsplash).
The library rearranges itself every run, and every piece of the game is produced by code: a Python
generator writes a splashedit-ng project (scenes, meshes, textures, Lua), and splashedit-ng's own
exporter builds the disc. There is no C or C++ in the game.

You are the night archivist. Find the keys, open the locks, and carry the chained books back to the shelf
in the reading room before your candle is out. Someone else walks the library at night: when he is in the
room, leave. There are four nights, and each floor is made on the console from a seed, always one that can
be finished. See [DESIGN.md](DESIGN.md).

| Pad | |
|---|---|
| Up, Down, Left, Right (or the left stick) | walk and turn |
| Square | run |
| L1, R1 | step sideways |
| Cross | take, shelve, close a page |
| Left, Right on the title | pick a night already reached |
| L2 + R2 held on the title | Right picks any night |

![The last night: the title, a candle stub, a page, the keeper, a key, and the way home](shots/last-night.png)

The disc image is on the [releases page](https://github.com/rixnobis/the-stacks/releases).

A floor of an earlier build on the SCPH-5501, played by `tools/tour.sh`'s build:

![The Stacks on a PlayStation, from the title to the last book shelved](shots/the-stacks-ps1.png)

## Building

    SPLASHEDIT=<splashedit> SPLASHPACK_CLI=<splashpack-cli> ./build.sh [out]

generates `out/project` (open it in splashedit-ng), bakes its fixed cameras with the editor under
xvfb, and exports the game to `out/game`. Both programs come from splashedit-ng: the editor is in its nightly
bundle, `splashpack-cli` is built from its source (the `cli` target of the same name). With `ENGINE_CD` set it also writes an `out/thestacks.bin`
disc image. `ONLY="chapel reading" ./build.sh` bakes just those rooms, to look at one.

`REDUX=<pcsx-redux> BIOS=<openbios.bin> ENGINE=<psxsplash.ps-exe> tools/play.sh out shots/` boots the
game in a headless PCSX-Redux and plays a whole floor on the pad, start to finish. `PLAY_NIGHT=3 PLAY_DODGE=1 PLAY_BLIND=1` plays the third
night, keeps away from the keeper, and knows only the rooms it has walked into.

Both builds end with `tools/floors.py`, which fails when an exported room has a floor off the ground or in the
furniture, and `PLAY_PUSH=1 tools/play.sh out shots/` walks at every piece of furniture on the pad.

`tools/repack.sh out` exports again after a change to scripts, texts or sounds, and keeps the baked cameras.

`tools/tour.sh out tour/ [seed] [night] [card]` makes a copy that plays itself with no pad, for a real console: it goes
through the whole floor and prints each room's frame time and the position of the music. Seed 1403 on night 1 sees every kind of
room in ten doors. It leaves the memory card alone unless the last argument is `save`; `read` and `delete` print what the card holds.

## The floor

`lua/library.lua` is the graph generator and lock solver, plain Lua that runs on the console and under
a desktop Lua. `tests/library.lua` (run by `tools/test.sh`, and in CI) rolls thousands of floors and
checks every one is finishable, with a second solver that shares no code and two red arms that must be
caught. `gen/` writes the project; `lua/` is the game.
