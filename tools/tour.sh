#!/bin/bash
# tour.sh <build dir> <out dir> [seed] [night] [card]: a copy of an already baked build that plays itself (tools/tour.lua),
# exported as <out dir>/game. Same environment as build.sh.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd); rm -rf "$2"; mkdir -p "$2"; out=$(cd "$2" && pwd)
cp -r --reflink=auto "$1/project" "$out/project"
cp "$here"/lua/*.lua "$out/project/scripts/"
lua5.2 "$here/tools/tour.lua" "$out/project/scripts" "${3:-4242}" "${4:-3}" "${5:-none}" > "$out/ticker.lua"
mv "$out/ticker.lua" "$out/project/scripts/ticker.lua"
mapfile -t scenes < <(cut -f1 "$out/project/scenes.txt" | sed "s|^|$out/project/|")
"$SPLASHPACK_CLI" build "${scenes[@]}" --project "$out/project" -o "$out/game" | tee "$out/export.txt"
