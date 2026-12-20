#!/bin/sh
# Xonotic headless check (dev only, local server, built-in bots).
# 1) Unpack the official release once:  curl -LO https://dl.xonotic.org/xonotic-0.8.6.zip; unzip -> $XON (default /home/user/Xonotic)
# 2) This script builds the server game code from the source shipped IN the release
#    (source/gmqcc + source/qcsrc; GitLab may rate-limit, never work around it),
#    installs it as a userdir override and runs a 45 s match with 4 built-in bots.
# Verified 2026-12-20: 4 bots join, kills appear in the event log, ~3-4% of one CPU core.
set -e
XON=${XON:-/home/user/Xonotic}
WORK=${WORK:-/tmp/xonotic-work}
mkdir -p "$WORK"
[ -d "$WORK/gmqcc" ] || cp -r "$XON/source/gmqcc" "$WORK/"
[ -d "$WORK/qcsrc" ] || cp -r "$XON/source/qcsrc" "$WORK/"
(cd "$WORK/gmqcc" && make -j4 >/dev/null)
(cd "$WORK/qcsrc" && make QCC="$WORK/gmqcc/gmqcc" QCCFLAGS_WATERMARK=${WATERMARK:-botmmo} ../progs.dat >/dev/null)
mkdir -p "$WORK/home/data" && cp "$WORK/progs.dat" "$WORK/home/data/"
rm -f "$WORK/fifo"; mkfifo "$WORK/fifo"
(sleep ${SECONDS_PLAY:-45}; echo status; echo quit) > "$WORK/fifo" &
# bot_join_empty 1 is required: without it bots never join a server with no humans.
"$XON/xonotic-linux64-dedicated" -userdir "$WORK/home" +set sv_eventlog 1 +set sv_eventlog_console 1 \
  +set bot_join_empty 1 +set bot_number ${BOTS:-4} +set g_warmup 0 +map ${MAP:-stormkeep} < "$WORK/fifo" > "$WORK/server.log" 2>&1 || true
echo "kills: $(grep -c '^:kill' "$WORK/server.log")"; grep -E 'SVQC version|timing' "$WORK/server.log" || true
