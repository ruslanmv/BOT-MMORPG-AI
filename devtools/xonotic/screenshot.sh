#!/bin/sh
# Real Xonotic screenshots without a GPU: the game's own client on a virtual screen (software
# OpenGL, llvmpipe), watching 4 built-in bots on our local listen server. Verified 2026-12-20.
# Gotchas: cl_allow_uid2name 0 skips the stats-consent popup; "togglemenu 0" closes the welcome
# dialog (the game pauses while it is open); "cmd spectate" + attack follows a player.
# Output: $OUT/data/screenshots/*.jpg (1280x720).
XON=${XON:-/home/user/Xonotic}; OUT=${OUT:-/tmp/xonshot}; MAP=${MAP:-stormkeep}
mkdir -p "$OUT"; cd "$XON" || exit 1
LIBGL_ALWAYS_SOFTWARE=1 timeout 150 xvfb-run -a -s "-screen 0 1280x720x24" ./xonotic-linux64-glx -userdir "$OUT" \
  +set vid_fullscreen 0 +set vid_width 1280 +set vid_height 720 +set cl_allow_uid2name 0 +set cl_allow_uidtracking 0 \
  +set bot_join_empty 1 +set bot_number 4 +set skill 6 +set g_warmup 0 +set crosshair 0 +map "$MAP" \
  +defer 8 "togglemenu 0" +defer 9 "cmd spectate" +defer 11 "+attack" +defer 11.3 "-attack" +defer 25 "screenshot" \
  +defer 33 "+attack" +defer 33.3 "-attack" +defer 40 "screenshot" +defer 48 "+attack" +defer 48.3 "-attack" \
  +defer 55 "screenshot" +defer 57 quit > "$OUT/log.txt" 2>&1
ls "$OUT/data/screenshots/"
