#!/bin/bash
# repack.sh <build dir>: writes the project again with the current scripts, texts and sounds, keeps the
# baked cameras of the build and exports it. Stops when a room changed: that needs build.sh.
set -eu
here=$(cd "$(dirname "$0")/.." && pwd); out=$(cd "$1" && pwd)
python3 "$here/gen/stacks.py" "$out/project.new"
for s in "$out/project.new"/*.scene; do     # as the editor saves it, as the baked ones are
    "$SPLASHPACK_CLI" resave "$s" "$s.saved" && mv "$s.saved" "$s"
done
python3 "$here/tools/keepbakes.py" "$out/project" "$out/project.new"
python3 "$here/tools/tops.py" "$out/project.new"
rm -rf "$out/project"; mv "$out/project.new" "$out/project"
mapfile -t scenes < <(cut -f1 "$out/project/scenes.txt" | sed "s|^|$out/project/|")
rm -f "$out"/thestacks.*
"$SPLASHPACK_CLI" build "${scenes[@]}" -o "$out/game" | tee "$out/export.txt"
python3 "$here/tools/floors.py" "$out"
if [ -n "${ENGINE_CD:-}" ]; then
    "$SPLASHPACK_CLI" disc "${scenes[@]}" --engine "$ENGINE_CD" --project "$out/project" -o "$out/thestacks.bin"
fi
