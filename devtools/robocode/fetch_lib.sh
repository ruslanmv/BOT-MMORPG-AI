#!/usr/bin/env bash
# Download the official Robocode Tank Royale jars (Apache-2.0) into devtools/robocode/lib/.
# Maven Central sometimes answers 429: the loop retries with a pause.
set -euo pipefail
cd "$(dirname "$0")"; mkdir -p lib
V="${ROBOCODE_VERSION:-1.6.0}"; B=https://repo1.maven.org/maven2/dev/robocode/tankroyale
for a in runner bot-api; do
  for i in 1 2 3 4 5 6; do
    c=$(curl -s -o "lib/robocode-tankroyale-$a.jar" -w "%{http_code}" -m 120 "$B/robocode-tankroyale-$a/$V/robocode-tankroyale-$a-$V.jar") || true
    [ "$c" = 200 ] && break; sleep $((i * 10))
  done
  [ "$c" = 200 ] || { echo "download failed: $a ($c)"; exit 1; }
done
javac -cp lib/robocode-tankroyale-runner.jar Bench.java
for b in bots/*/; do n=$(basename "$b"); (cd "$b" && javac -cp ../../lib/robocode-tankroyale-bot-api.jar "$n.java"); done
echo "ready: java -cp lib/robocode-tankroyale-runner.jar:. Bench Hunter Spinner 20 10"
