# The Stacks

A small fixed-camera adventure for the PlayStation, built on [psxsplash](https://github.com/psxsplash/psxsplash).
The library is generated anew each run, and every piece of the game is produced by code: a Python
generator writes a splashedit-ng project, and splashedit-ng's exporter builds the disc.

Status: two blocks, the reading room and a stacks aisle, joined by one door, walking in PCSX-Redux.
See [DESIGN.md](DESIGN.md).

![The archivist walks from the reading room through the door into the stacks](shots/milestone-3-door.png)

## Building

    SPLASHEDIT=<splashedit> SPLASHPACK_CLI=<splashpack-cli> ./build.sh [out]

writes `out/project` (open it in splashedit-ng), bakes its fixed cameras with the editor under
xvfb, and exports the game to `out/game`. `tools/walk.sh out/game shots/` boots it in a headless
PCSX-Redux and walks the archivist through the door.
