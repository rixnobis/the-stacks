#!/bin/bash
# build.sh [out]: generate the project, bake its fixed cameras, export the game.
#   SPLASHEDIT=<splashedit binary>  SPLASHPACK_CLI=<splashpack-cli binary>
#   ENGINE_CD=<psxsplash-cdrom.ps-exe>  also builds a disc image, out/thestacks.bin + .cue
#   ONLY="reading chapel"  bakes just those scenes (and exports nothing), to look at a room
# The bake is the editor's own (Fixed camera -> Bake), run headless under xvfb, four scenes at a time.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
out=${1:-$here/build}
: "${SPLASHEDIT:?set SPLASHEDIT to the splashedit editor binary}"
: "${SPLASHPACK_CLI:?set SPLASHPACK_CLI to splashpack-cli}"
export SPLASHEDIT out
python3 "$here/gen/stacks.py" "$out/project"
mkdir -p "$out/bake"

bake() {   # scene file, then its cameras, one editor run each
    IFS=$'\t' read -ra f <<< "$1"
    local cam log
    for cam in "${f[@]:1}"; do
        log="$out/bake/${cam// /_}"
        LIBGL_ALWAYS_SOFTWARE=1 LP_NUM_THREADS=2 timeout 600 xvfb-run -a -s "-screen 0 1600x960x24" \
            "$SPLASHEDIT" --size 1600x960 --project "$out/project" --scene "${f[0]}" --select "$cam" --wait 20 \
            --wait-export --scroll-to @fcbake --click @fcbake --wait 10 --wait-export --key ctrl+s --wait 10 \
            --screenshot "$log.png" > "$log.log" 2>&1 < /dev/null || true
        grep -q "fixedcam: $cam .*status Baked" "$log.log" || { echo "bake of $cam failed, see $log.log" >&2; return 1; }
        echo "baked $cam"
    done
}
export -f bake
only=${ONLY:-.*}
grep -E "^(${only// /|})\.scene" "$out/project/scenes.txt" > "$out/bake/list.txt"
tr '\n' '\0' < "$out/bake/list.txt" | xargs -0 -P 4 -I{} bash -c 'bake "$1"' _ {}
[ -z "${ONLY:-}" ] || exit 0

python3 "$here/tools/tops.py" "$out/project"
mapfile -t scenes < <(cut -f1 "$out/project/scenes.txt" | sed "s|^|$out/project/|")
"$SPLASHPACK_CLI" build "${scenes[@]}" -o "$out/game" | tee "$out/export.txt"
python3 "$here/tools/floors.py" "$out"
if [ -n "${ENGINE_CD:-}" ]; then
    "$SPLASHPACK_CLI" disc "${scenes[@]}" --engine "$ENGINE_CD" --project "$out/project" -o "$out/thestacks.bin"
fi
