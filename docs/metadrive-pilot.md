# MetaDrive Pilot (play factory, game #2 of the Kart Pilot recipe) — rule written before any training

**Goal:** a Runnable MetaDrive driver: the AI steers from the camera picture (last 4 frames) and the minimap (MetaDrive's
own top-down view, heading up); speed follows a shared rule (the same for every driver). Model:
`bot_mmorpg.plugins.gameplay.kart_pilot` (unchanged). Tool: `devtools/sim_games/md_pilot.py`.

**Earlier result (kept):** a single-picture student drove 0.226 of the route on new maps vs straight 0.249 (FAIL).

**Data:** teacher = MetaDrive's IDM driver; round 0 on maps 0-19 (3 blocks, light traffic 0.1) with small injected
mistakes (DART). Training maps and test maps never overlap.

**Validation (choose the pilot, may be run several times):** maps 500-504.

**Final test (run once, after the pilot is frozen):** maps 1000-1009, no help, max 700 steps each.
Pass rule: **the pilot arrives on ≥ 5 of 10 maps AND its mean route completion ≥ straight's + 0.25.**
Baselines: straight, random steering; the IDM teacher as a reference only.

## Progress log
- **Round 0, first try (2026-12-23): unusable data, not a test.** With SuperTuxKart-sized mistakes the teacher left the
  road on 18/20 maps, and MetaDrive ends a run at the first solid-line touch, so only 3,464 short steps were recorded.
  Fix (recording only): runs continue after a line touch / off-road / crash so the teacher shows the recovery, and the
  mistakes are milder (±0.15-0.3 for 0.2-0.5 s). Tests keep MetaDrive's strict defaults. Rule above unchanged.
