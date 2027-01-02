#!/bin/bash
# Copy the driver into the game source and build it: build.sh [SR_ROOT] (dev only)
set -e
R=${1:-/dev/shm/sr}
export CPATH=$R/dep/inc TMPDIR=${TMPDIR:-/dev/shm/tmp}
python3 "$(dirname "$0")/patch_game.py" "$R/src"
ninja -C "$R/src/build/Release" -j4 | grep -E "error|FAILED|ninja:|Linking" | tail -5
