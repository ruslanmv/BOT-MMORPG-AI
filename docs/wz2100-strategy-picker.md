# Warzone 2100 — strategy picker (written before any picker test, 2026-12-19)

Warzone 2100 4.4.2 (GPL-2.0+, apt, https://wz2100.net/), offline, headless:
`warzone2100.real --skirmish=<file> --autogame --headless` plays a whole game with the game's own
AI scripts (about 15-60 s per game here). Runner: `devtools/sim_games/wz_match.py`.

## Feasibility findings
- Debian's launcher wraps the game in bubblewrap and needs `/dev/dri`; we run `warzone2100.real`.
- Slot 0 is the local player's slot and plays handicapped in `--autogame` (NullBot vs NullBot on
  Sk-HighGround: slot 0 lost 3/3, also with difficulty set). So the two compared AIs take slots
  1 and 2 on 4-player maps and slot 0 is a third team (NullBot) that both face alike.
- The game ends when slot 0 is knocked out, usually before either compared AI is beaten
  (3 of 4 test games on Sk-Rush).

## Task
Before a game, the **picker** chooses which of the game's 5 AI playstyles plays for us
(SemperFi, NullBot, Cobra, BoneCrusher, Nexus), knowing the opponent's playstyle. The chosen
script plays; the picker only chooses. Honest scope: a decision model on top of the game's AIs.

**Match result (pre-declared):** if exactly one of the two compared AIs is defeated, the other
wins; otherwise the one with more extracted power at the end wins (a proxy for "ahead").

## Data and splits
Every ordered pair of different playstyles (20) once per map, so each pair plays both sides.
- **Training maps (8):** Sk-Rush, Sk-Rush2, Sk-Mountain, Sk-Valley, Sk-FishNets, Sk-GreatRift,
  Sk-RollingHills, Sk-Basingstoke.
- **Test maps (5), used once:** Sk-LittleEgypt, Sk-Pyramidal, Sk-cockpit, Sk-Urban-Chaos,
  Sk-UrbanDuel.
Picker = for each opponent, the playstyle with the best training win rate against it.
Baselines on the test maps: **fixed** = the playstyle with the best overall training win rate;
**random** = the average over all 5 choices (exact, from the test games).

## Pass rule (pre-declared)
On the test maps the picker's win rate is **≥ random + 0.10** AND **≥ fixed**. If the picker
only ties fixed, it is reported as "no gain over always picking the best AI".

## Result (2026-12-19): FAIL (no gain over always picking the best AI)
160 training games on 8 maps, 100 test games on 5 new maps (all decided; no errors or
timeouts). Training win rates: SemperFi 0.88, Cobra 0.88, NullBot 0.41, Nexus 0.34,
BoneCrusher 0.00. The picker chose SemperFi against everyone except SemperFi (→ Cobra).

| On the 5 test maps | Win rate |
|---|---|
| picker | 0.78 |
| fixed (always SemperFi) | **0.85** |
| random | 0.50 |

Rule: ≥ random + 0.10 ✅ (0.78 ≥ 0.60), ≥ fixed ❌ (0.78 < 0.85). **FAIL.** With one or two
playstyles clearly strongest against everyone, counter-picking has little to win here; the one
counter-pick (Cobra vs SemperFi) did worse on the new maps. Data: `docs/wz2100-results/`.
Honest note: matches that ended with neither AI beaten were decided by extracted power (proxy).
