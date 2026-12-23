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
- **Round 0 recording (2026-12-23):** 20 maps, 9,393 steps, recovery kept (runs continue after a line touch while
  recording only). Pilot r0: held-out check 0.81.
- **Validation, maps 500-504 (strict MetaDrive rules, no help):**

  | Driver | Reached the end | Mean route completion |
  |---|---|---|
  | pilot r0 | 0 / 5 | 0.26 |
  | straight | 0 / 5 | 0.34 |
  | IDM teacher, 30 km/h | 2 / 5 | 0.65 |
  | IDM teacher, 20 km/h | 2 / 5 | 0.68 (one more at 0.92 when time ran out) |

  **Finding:** under MetaDrive's strict rules (a run ends at the first solid-line touch), even the teacher reaches the
  end on only 2 of 5 maps, at either speed. The pass rule above (pilot arrives on ≥ 5 of 10) asks more than the teacher
  does, so it is very likely out of reach for a student of this teacher. The rule is **not** changed here after seeing
  data: that is the owner's call. Possible next rule (only if the owner agrees, written before any final test): pilot
  mean route completion ≥ 0.8 × the teacher's AND ≥ straight + 0.25 on the 10 final maps. The final maps 1000-1009
  have not been used. Pilot work is paused until then (DAgger recording is ready: `md_pilot.py record --bundle`).

## Rule v2 (owner, 2026-12-23: "yes use the new MetaDrive rule") — written before any final-test game

Reason: under MetaDrive's strict rules even the teacher reaches the end on only 2 of 5 validation maps, so rule v1
(pilot arrives on ≥ 5 of 10) asked more than the teacher can do. Rule v1 is replaced, not loosened after a final:
no final-test map (1000-1009) has been played.

- Final test, run once after the pilot is frozen: maps 1000-1009, strict MetaDrive rules, no help, ≤ 700 steps,
  speed rule 30 km/h for every driver. Drivers: pilot, straight, IDM teacher (reference, same maps).
- **Pass: pilot mean route completion ≥ 0.8 × the teacher's mean on the same 10 maps AND ≥ straight's mean + 0.25.**
- Before the final: DAgger round 1 (the pilot drives half the steps, the teacher labels every step) on new training
  maps 20-39, train on rounds 0+1, check on validation maps 500-504, freeze (sha256 written here), then the final.

## DAgger round 1 (2026-12-23): not good enough, final NOT run

Round 1 recorded 20 more maps (seeds 20-39) with the round-0 pilot driving half the time and the teacher correcting it
(`record --bundle pilot-r0 --beta 0.5`), then trained on rounds 0 + 1 (12 epochs; check accuracy peaked 0.78 at epoch 10
and the LAST epoch, 0.63, was kept). Validation on the same 5 practice maps (500-504), mean route completion:

| Driver | Reached the end | Mean route completion |
|---|---|---|
| pilot r1 | 0/5 | **0.28** (0.26, 0.10, 0.68, 0.18, 0.16) |
| pilot r0 | 0/5 | 0.26 |
| straight | 0/5 | 0.34 |
| teacher (30 km/h) | 2/5 | 0.65 |

Rule v2 needs at least 0.8 x teacher (0.52) and straight + 0.25 (0.59): far off, so the final on maps 1000-1009 was
**not** run (it stays unused). Next ideas, in order: keep the best epoch instead of the last one; more DAgger rounds with
the pilot driving more (beta 0.3); slower target speed (20 km/h); train on the Windows PC's GPU. MetaDrive is a plain-looking
game, so per the owner's priority it waits behind the good-looking games.

**Best-epoch retrain (2026-12-23, late):** the same data with the trainer now keeping its best epoch (epoch 10, check 0.78)
drove **0.24** mean route completion on 500-504 (0.28, 0.10, 0.27, 0.29, 0.24): no better. So the last-epoch issue was
not the cause; copying the teacher from the picture + minimap is not enough here. MetaDrive is paused (plain-looking game,
owner priority); next time, try feeding the route direction / lane offset the teacher uses, or a slower target speed.
