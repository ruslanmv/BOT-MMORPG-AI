# Battle for Wesnoth — faction picker (written before any picker test, 2026-12-19)

Battle for Wesnoth 1.16.11 (GPL-2.0+, apt, https://www.wesnoth.org/), offline, headless:
`wesnoth --nogui --multiplayer --controller 1:ai --controller 2:ai --side 1:<faction> ...
--turns 30 --rng-seed N --nodelay --exit-at-end --log-info=ai/testing` plays a whole game with
the game's own RCA AI on both sides (about 3 s per game here) and logs `WINNER: <side>` and
`GAME_END_TURN`. Runner: `devtools/sim_games/wes_picker.py`.

Feasibility notes: the same `--rng-seed` does **not** give the same game (seed 1 twice: once the
30-turn limit, once side 2 won on turn 16), so every pairing is played several times.

## Task
Before a game the **picker** chooses our faction (Loyalists, Rebels, Northerners, Undead,
Knalgan Alliance, Drakes), knowing the opponent's faction. The game's AI plays both sides; the
picker only chooses. Classic Wesnoth "counter-pick" skill, measured honestly.

**Result (pre-declared):** `WINNER` side wins; no winner within 30 turns = draw = half a win each.

## Data and splits
Every ordered pair of different factions (30), 2 games per map (rng seeds 1 and 2), so each pair
plays both sides.
- **Training maps (12):** The_Freelands, Hamlets, Fallenstar_Lake, Silverhead_Crossing,
  Sablestone_Delta, Ruined_Passage, Den_of_Onis, Clearing_Gushes, Arcanclave_Citadel,
  Hornshark_Island, Weldyn_Channel, Tombs_of_Kesorak.
- **Test maps (6), used once:** Aethermaw, Cynsaun_Battlefield, Howling_Ghost_Badlands,
  Swamp_of_Dread, The_Walls_of_Pyrennis, elensefar_courtyard.
Picker = for each opponent faction, the faction with the best training score against it.
Baselines on the test maps: **fixed** = the faction with the best overall training score;
**random** = the average over all 5 other factions (exact, from the test games).

## Pass rule (pre-declared)
On the test maps the picker's score is **≥ random + 0.10** AND **≥ fixed**. A tie with fixed is
reported as "no gain over always picking the best faction".

## Result (2026-12-19): PASS (narrow)
720 training games on 12 maps (67 draws, no errors); 360 test games on 6 new maps (73 draws, no
errors). Training scores: Undead 0.64, Northerners 0.63, Knalgans 0.50, Rebels 0.49,
Drakes 0.42, Loyalists 0.33. Picks: vs Drakes → Undead, vs Knalgans → Northerners,
vs Loyalists → Undead, vs Northerners → Undead, vs Rebels → Knalgans, vs Undead → Rebels.

| On the 6 test maps | Score |
|---|---|
| **picker** | **0.611** |
| fixed (always Undead) | 0.583 |
| random | 0.500 |

Rule: ≥ random + 0.10 ✅ (0.611 ≥ 0.600), ≥ fixed ✅ (0.611 ≥ 0.583). **PASS**, but narrowly
(margins 0.011 and 0.028) and each counter-pick is judged on only 24 test games (6 picks x 24 = 144 picker games), so the gain is
small and noisy. Data: `docs/wesnoth-results/`.
