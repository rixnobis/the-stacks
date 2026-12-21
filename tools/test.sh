#!/bin/sh
# Runs the solvability suite. tools/test.sh [seeds] [lua]
seeds=${1:-20000}
exec "${2:-lua5.4}" "$(dirname "$0")/../tests/library.lua" "$seeds"
