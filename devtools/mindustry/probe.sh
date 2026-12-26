#!/usr/bin/env bash
# Mindustry feasibility probe (dev only): the official free headless server (GPL-3.0, github.com/Anuken/Mindustry),
# a survival map, forced waves, and the server's own JavaScript console reading the game state.
#   bash devtools/mindustry/probe.sh [Fortress]
set -u
D=${MINDUSTRY_DIR:-.dev-data/games/mindustry}; MAP=${1:-Fortress}
mkdir -p "$D"; [ -f "$D/server-release.jar" ] || curl -sL -o "$D/server-release.jar" https://github.com/Anuken/Mindustry/releases/latest/download/server-release.jar
cd "$D"
(sleep 7; echo "host $MAP survival"; sleep 8
 echo 'js Vars.state.wave + " " + Vars.state.rules.waveTeam + " core=" + Vars.state.teams.cores(Team.sharded).first().tile + " copper=" + Vars.state.teams.cores(Team.sharded).first().items.get(Items.copper)'
 sleep 2; echo runwave; sleep 2; echo runwave; sleep 10; echo status; sleep 2; echo exit) | timeout 90 java -Xmx1g -jar server-release.jar 2>&1 | sed 's/\x1b\[[0-9;]*m//g' | grep -E "\[I\]|\[E\]"
