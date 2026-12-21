# OpenArena: which arena is this? (model factory, 2026-12-21)

**Game:** [OpenArena](https://openarena.ws/) 0.8.8 (apt `openarena`, ioquake3 engine), free, GPL-2.0. 🟢 distribution
eligible. Renders under Xvfb with llvmpipe (software OpenGL) at about 50-90 FPS. Look: Quake III era, so by the
owner's rule it is a **🧪 test world** (model only, no tutorial).

**Recorder:** `devtools/sim_games/openarena_run.py`. Bots only (`bot_minplayers`); our client joins as spectator and
follows a bot (`+team spectator`, `follownext` loop). One arena per session; label = the arena loaded:
`oa_dm1`, `oa_dm4`, `oa_dm7`, `islanddm`, `am_lavaarena`. Screen grabbed every 0.5 s after a 22 s warm-up.

| Split | Sessions | Bots / skill | Pictures |
|---|---|---|---|
| Train | 10 (2 per arena) × 90 s | 5 / 3 | 1,634 |
| Fresh test | 5 (1 per arena, new matches) × 90 s | 4 / 4 | 764 |

## Result

AutoTeach gate **accepted**. Fresh test: **506 / 764 (66%)**, macro-F1 **0.657**; guessing macro-F1 0.07 (bar 0.17).
Per arena F1: islanddm 0.84, oa_dm1 0.76, am_lavaarena 0.73, oa_dm4 0.53, oa_dm7 0.42 (often called oa_dm4: both
stone). 2.7 ms per picture on CPU.

✅ Published `ruslanmv/autoteach-openarena-arena` (🧪 Test world, GPL-2.0), approved (dev), evidence video
(45 s, 205/270 right), Game Library card.

**Next idea:** labels from the game itself during fights (for example "enemy in view" from the server's entity
state via a QVM mod or demo files), which would be more useful for a bot than arena recognition.
