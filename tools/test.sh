#!/bin/sh
# Runs the solvability suite. tools/test.sh [seeds] [lua]
seeds=${1:-20000}
cd "$(dirname "$0")/.."
python3 gen/stacks.py build/project
exec "${2:-lua5.4}" tests/library.lua "$seeds"
