#!/bin/bash
# repack.sh <build dir>: puts the current lua/ into an already baked build and exports it again. For
# script changes only; anything that moves geometry, light or cameras needs build.sh.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd); out=$(cd "$1" && pwd)
cp "$here"/lua/*.lua "$out/project/scripts/"
mapfile -t scenes < <(cut -f1 "$out/project/scenes.txt" | sed "s|^|$out/project/|")
"$SPLASHPACK_CLI" build "${scenes[@]}" -o "$out/game" | tee "$out/export.txt"
if [ -n "${ENGINE_CD:-}" ]; then
    "$SPLASHPACK_CLI" disc "${scenes[@]}" --engine "$ENGINE_CD" --project "$out/project" -o "$out/thestacks.bin"
fi
