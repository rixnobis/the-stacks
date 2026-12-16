#!/bin/bash
# build.sh [out]: generate the project, bake its fixed cameras, export the game.
#   SPLASHEDIT=<splashedit binary>  SPLASHPACK_CLI=<splashpack-cli binary>
# The bake is the editor's own (Fixed camera -> Bake), run headless under xvfb.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
out=${1:-$here/build}
: "${SPLASHEDIT:?set SPLASHEDIT to the splashedit editor binary}"
: "${SPLASHPACK_CLI:?set SPLASHPACK_CLI to splashpack-cli}"
scene=$(python3 -I "$here/gen/stacks.py" "$out/project")
for cam in "Reading cam" "Stacks cam"; do
    LIBGL_ALWAYS_SOFTWARE=1 timeout 300 xvfb-run -a -s "-screen 0 1600x960x24" \
        "$SPLASHEDIT" --size 1600x960 --project "$out/project" --select "$cam" --wait 20 --wait-export \
        --scroll-to @fcbake --click @fcbake --wait 10 --wait-export --key ctrl+s --wait 10 \
        --screenshot "$out/bake-${cam// /_}.png" > "$out/bake-${cam// /_}.log" 2>&1 < /dev/null
    grep -q "fixedcam: $cam .*status Baked" "$out/bake-${cam// /_}.log" || { echo "bake of $cam failed, see $out/bake-${cam// /_}.log" >&2; exit 1; }
done
"$SPLASHPACK_CLI" build "$scene" -o "$out/game"
