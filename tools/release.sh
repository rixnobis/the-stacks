#!/bin/bash
# release.sh <build dir with thestacks.bin> <psxsplash checkout of the engine on it> <version>
# Packs <build dir>/the-stacks-<version>.zip: the disc image, how to play it, and the licences.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd); b=$(cd "$1" && pwd); e=$(cd "$2" && pwd); n=the-stacks-$3
n3=$e/third_party/nugget/third_party
rm -rf "$b/$n" "$b/$n.zip"; mkdir "$b/$n"
cp "$b/thestacks.bin" "$b/thestacks.cue" "$b/$n/"
{
    echo "THE STACKS $3"; echo
    echo "Open thestacks.cue in an emulator, or burn it (4x or slower) for a console that boots copies."
    echo "A memory card in slot 1 keeps the night you have reached."; echo
    sed -n '/^| Up, Down/,/^$/p' "$here/README.md" | sed 's/^| *//; s/ *|$//; s/ *| */: /'
    echo "Source: https://github.com/rixnobis/the-stacks"
} > "$b/$n/README.txt"
{
    title() { printf '\n==== %s ====\n\n' "$1"; }
    title "The Stacks: scripts, rooms, texts, song and sounds"; cat "$here/LICENSE"
    title "psxsplash, the engine"; cat "$e/LICENSE"
    title "nugget: psyqo, xmplayer"; cat "$e/third_party/nugget/LICENSE"
    title "EASTL"; cat "$n3/EASTL/LICENSE"
    title "EABase"; cat "$n3/EABase/LICENSE"
    title "arith64"; cat "$n3/arith64/LICENSE"
    title "Lua 5.2 (psxlua)"; sed -n '/^\* Copyright (C)/,/^\*\{20,\}/p' "$n3/psxlua/src/lua.h" | sed 's/^\*\{1,\} \{0,1\}//; s/\*\{20,\}\///'
} > "$b/$n/LICENSES.txt"
grep -q "Permission is hereby granted" <(sed -n '/Lua 5.2/,$p' "$b/$n/LICENSES.txt") || { echo "no Lua licence" >&2; exit 1; }
(cd "$b" && python3 -c 'import shutil, sys; shutil.make_archive(sys.argv[1], "zip", ".", sys.argv[1])' "$n")
ls -l "$b/$n.zip"; sha256sum "$b/$n/thestacks.bin"
