# Veloren: time-of-day screen model (work in progress, 2026-12-21)

**Game:** [Veloren](https://veloren.net/) nightly (official build, `/home/user/Veloren`, ~0.7 GB unpacked), GPL-3.0, 🟢 eligible.
Server side: `devtools/veloren/setup_and_check.sh` (headless server works, see that file).

## What works (verified 2026-12-21)

- The graphical client (`veloren-voxygen`) renders under Xvfb on CPU with `WGPU_BACKEND=gl` (llvmpipe); no Vulkan needed.
- Menu path at 1280x720: Singleplayer (640,361) → New (152,634) → select world (150,107) → seed field (430,89) →
  Play (458,155), about 90 s of world generation → **Spectate World** (481,692): free camera, no character.
- The game's own chat command `/time dawn|noon|dusk|midnight` changes the time of day ("Time changed to: …"),
  which gives labels straight from the game. F6 does not hide the HUD in this build, so pictures are a centre crop.

## What is not done yet

Recorder `devtools/sim_games/veloren_run.py` (first version) recorded only 18 pictures in a probe:
1. typing a chat command sometimes starts before the chat box has focus, so letters go to the game (the `m` of
   `midnight` opened the map); fix: open chat with the `/` key and check the screen before typing, or use `/time 0`;
2. the spectator camera starts in dark hollows; fix: `/tp` or fly up first;
3. screen grabs plus movement give ~0.4 pictures/s; fix: grab in a separate thread.
No model was trained; nothing published.
