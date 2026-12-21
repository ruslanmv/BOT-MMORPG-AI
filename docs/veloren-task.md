# Veloren: time-of-day screen model (2026-12-21: recorder works, first model not published)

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

## Recorder fixed (2026-12-21, second check-in)

`devtools/sim_games/veloren_run.py` v2: Escape twice, then `/` opens the chat box, numeric times (`/time 06:00`,
`12:00`, `18:45`, `00:30`) so a stray key can do little, fly up after spawning, screen grabs in a thread, no pictures
while a command is typed. Run it with `.venv/bin/python`. Gotcha: world seed 101 made the client quit every time
(twice); seeds 202 and 303 worked.

| Split | World seed | Pictures | dawn / noon / dusk / night |
|---|---|---|---|
| Train | 303 (4 cycles × 24 s per time) | 242 | 60 / 65 / 60 / 57 |
| Fresh test | 202 (new world, 2 cycles) | 227 | 63 / 31 / 70 / 63 |

AutoTeach gate **accepted**. Fresh test on the new world: **88 / 227 (39%)**, macro-F1 **0.304**; guessing 0.118
(bar 0.218). Per class F1: dawn 0.57, noon 0.44, night 0.20, **dusk 0.00**. Mistakes: dusk → noon (47), night → dawn
(38), dusk → dawn (23).

**Decision: not published.** It clears the numeric bar, but it never recognises dusk and only 39% of answers are right:
not good enough for a ✅ Recommended model of a good-looking game. Likely causes: one training world and only 242
pictures (Lab-2 showed small datasets are unstable), and dusk/dawn skies look alike in a new biome.
**Next:** record 3-4 training worlds (many more pictures), maybe merge dawn+dusk into "twilight", then the same
fresh test on world 202.

## Version 2: three training worlds → published (2026-12-21)

Two more training worlds (seeds 404: 144 pictures, 505: 176 pictures) plus 303 → 562 training pictures. Same fresh
world 202. AutoTeach gate **accepted**. Fresh test **102 / 227 (45%)**, macro-F1 **0.501** (guessing 0.118, bar 0.218).
Per class F1: noon 0.94, dusk 0.47, dawn 0.31, night 0.29 (no class near zero). More worlds took macro-F1 from 0.30 to
0.50. A 3-class version (day / twilight / night, `train_from_sim.py veloren3`) scored macro-F1 0.51 but only 61% vs 59%
for always-"twilight", so the 4-class model was kept.

✅ Published `ruslanmv/autoteach-veloren-time` as **public** (✅ Recommended; Veloren looks good, owner rule), evidence
video, Game Library card, benchmark entry. Tutorial: a clean capture is still to be made.
