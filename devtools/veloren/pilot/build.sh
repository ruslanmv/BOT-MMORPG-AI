#!/usr/bin/env bash
# Build our own copy of the Veloren client with the pilot channel (Windows PC, dev only, GPL-3.0, never shipped).
# usage: build.sh <veloren source at the game's commit> <cargo target folder>
set -euo pipefail
src=$1; target=$2; here=$(cd "$(dirname "$0")" && pwd)
vs="/c/Program Files/Microsoft Visual Studio/2022/Community/Common7/IDE/CommonExtensions/Microsoft/CMake"
export PATH="$PATH:$vs/CMake/bin:$vs/Ninja:$HOME/.cargo/bin"
"${PY:-python}" -I "$here/patch_client.py" "$src"
cd "$src"
CARGO_TARGET_DIR="$target" cargo build -j 4 --profile no_overflow -p veloren-voxygen --bin veloren-voxygen \
  --no-default-features --features simd,shaderc-from-source
echo "$target/no_overflow/veloren-voxygen.exe"
