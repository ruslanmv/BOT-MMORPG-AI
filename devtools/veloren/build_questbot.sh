#!/usr/bin/env bash
# Build the headless quest player against the Veloren source that matches the installed game (dev only, GPL-3.0).
# usage: build_questbot.sh <veloren source checkout at the game's commit> <cargo target folder>
# The commit is the hash printed by `veloren-server-cli --version` (3c8b90d2 for weekly 2026-12-18).
set -euo pipefail
src=$1; target=$2; here=$(cd "$(dirname "$0")" && pwd)
rm -rf "$src/questbot"; cp -r "$here/questbot" "$src/questbot"
grep -q '"questbot"' "$src/Cargo.toml" || sed -i 's/^    "client",$/    "client",\n    "questbot",/' "$src/Cargo.toml"
cd "$src"
CARGO_TARGET_DIR="$target" cargo build -j 4 --profile no_overflow -p questbot
echo "$target/no_overflow/questbot"
