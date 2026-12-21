# Armagetron Advanced: early, mid or late in the round? (model factory, 2026-12-20)

**Game:** [Armagetron Advanced](https://www.armagetronad.org/) 0.2.9 (apt `armagetronad`), free, GPL-2.0. 🟢 distribution eligible.
Runs under Xvfb on CPU at about 80-95 FPS. Look: retro Tron style, so by the owner's rule it is a **🧪 test world**
(model only, no tutorial).

**Recorder:** `devtools/sim_games/armagetron_run.py`. AI cycles only, our player spectates (`SPECTATOR_MODE_1 1`).
The game's own ladder log goes to stdout (`CONSOLE_LADDER_LOG 1`, `LADDERLOG_GAME_TIME_INTERVAL 0.5`); on each
`GAME_TIME` line the screen is grabbed, label = time since the round started: `early` < 4 s, `mid` 4-12 s,
`late` ≥ 12 s. Frames after `ROUND_WINNER` are skipped. A fresh config/var dir each session, so the first-run
local game starts after three Return presses (language, first setup, welcome).

| Split | Sessions | AI cycles | Pictures | early / mid / late |
|---|---|---|---|---|
| Train | 6 × 150 s | 6 | 1,376 | 160 / 300 / 916 |
| Fresh test | 3 × 150 s (new sessions) | 5 | 619 | 109 / 172 / 338 |

## Result

AutoTeach gate **accepted** (held-out macro-F1 0.71 vs baseline 0.19). Fresh test: **421 / 619 (68%)**, macro-F1
**0.69**; always-"late" guessing 55% / macro-F1 0.24 (bar 0.34). Per class F1: early 0.87, late 0.73, mid 0.49.
Mistakes are mostly mid ↔ late (the chase camera may look away from the walls). 3.6 ms per picture on CPU.

✅ Published `ruslanmv/autoteach-armagetron-phase` (🧪 Test world, GPL-2.0), approved (dev), evidence video
(45 s, 189/270 frames right), Game Library card.

**Next idea:** a "who is still riding" or "danger ahead" label from ladder-log deaths, or a top-down camera mode.
