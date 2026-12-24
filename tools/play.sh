#!/bin/bash
# play.sh <build dir> <out dir>: boots the game in a headless PCSX-Redux and plays one floor
# start to finish on the pad (tools/play.lua). Exits 0 only when the last book is shelved.
#   REDUX=<pcsx-redux>  BIOS=<openbios.bin>  ENGINE=<psxsplash.ps-exe>   (all in the splashedit-ng bundle)
#   START_FRAME=600  another frame is another floor     DISC=1  boot thestacks.cue instead, with CD timing
set -eu
here=$(cd "$(dirname "$0")" && pwd)
b=$(cd "$1" && pwd); rm -rf "$2"; mkdir -p "$2"; out=$(cd "$2" && pwd)
if [ -n "${DISC:-}" ]; then boot=(-iso "$b/thestacks.cue"); else boot=(-loadexe "$ENGINE" -pcdrv -pcdrvbase "$b/game"); fi
rc=0
PLAY_LUA=$b/project/scripts PLAY_OUT=$out timeout "${WALL:-900}" xvfb-run -a -s "-screen 0 1280x720x24" \
    "$REDUX" -testmode -stdout -lua_stdout -safe -bios "$BIOS" -memcard1 "$out/card1.mcd" -memcard2 "$out/card2.mcd" "${boot[@]}" -run -dofile "$here/play.lua" \
    > "$out/redux.log" 2>&1 < /dev/null || rc=$?
python3 -I "$here/conv.py" "$out/redux.log" "$out"
rm -f "$out"/*.raw
grep -aE '^(PLAY|stacks:|Lua )' "$out/redux.log" || true
grep -aq '^PLAY .*FINISHED' "$out/redux.log" && [ "$rc" = 0 ]
