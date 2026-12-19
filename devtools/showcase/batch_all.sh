#!/usr/bin/env bash
# Re-make the 30 fps showcase video for every published model (see devtools/showcase/README).
# Logs go to .dev-data/showcase/logs/. Videos stay local; uploading is a separate step
# (showcase.py upload <dir>, needs HF_TOKEN and the owner's OK).
#   devtools/showcase/batch_all.sh
set -uo pipefail
cd "$(dirname "$0")/../.."
LOGS=.dev-data/showcase/logs; mkdir -p "$LOGS"
# screen-recorded games (need an X display) and step-by-step games (gym style)
for spec in flare:flare-screens supertux:supertux-world luanti:luanti-look openttd:openttd-climate \
            endless_sky:endless-sky-screens carracing:carracing-road lunar:lunar-pad highway:highway-lanes \
            kaz:kaz-danger vizdoom:vizdoom-monster miniworld:miniworld-box crafter:crafter-facing; do
  g=${spec%%:*}; r=ruslanmv/autoteach-${spec##*:}
  echo "=== $g $(date +%T)"
  timeout 3600 .venv/bin/python devtools/showcase/showcase.py make "$g" --repo "$r" --seconds 30 \
    > "$LOGS/$g.log" 2>&1 || echo "  failed: see $LOGS/$g.log"
done
