#!/bin/bash
# walk.sh <game dir> <out dir>: boots the exported game in a headless PCSX-Redux, holds Up from frame 400,
# screenshots every SHOT_EVERY frames (default 30) and writes them as PNGs.
#   REDUX=<pcsx-redux>  BIOS=<openbios.bin>  ENGINE=<psxsplash.ps-exe>   (all in the splashedit-ng bundle)
set -eu
here=$(cd "$(dirname "$0")" && pwd)
game=$(cd "$1" && pwd); mkdir -p "$2"; out=$(cd "$2" && pwd)
SHOT_OUT=$out SHOT_FROM=${SHOT_FROM:-120} SHOT_TO=${SHOT_TO:-1500} SHOT_EVERY=${SHOT_EVERY:-30} HOLD_FROM=${HOLD_FROM:-400} \
  xvfb-run -a -s "-screen 0 1280x720x24" "$REDUX" -testmode -stdout -lua_stdout -safe -bios "$BIOS" \
  -loadexe "$ENGINE" -run -pcdrv -pcdrvbase "$game" -dofile "$here/walk.lua" > "$out/redux.log" 2>&1 < /dev/null
python3 -I "$here/conv.py" "$out/redux.log" "$out"
