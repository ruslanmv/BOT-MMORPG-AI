# DareFightingICE — our fighting-game AI (feasibility, 2026-12-24; no rule or final yet)

DareFightingICE 6.3 (Ritsumeikan University's fighting game made for AI competitions, IEEE CoG; Java 17+), downloaded from
the official GitHub releases into `.dev-data/sims/fightingice/` (never redistributed). **Rights:** the game repository has
no licence file, so it counts as research-only for publishing (local work fine; nothing public without the owner). The
Python client `pyftg` is MIT.

## What works (2026-12-24)
- Headless: `xvfb-run ... java -cp "FightingICE.jar:./lib/*:./lib/lwjgl/*:./lib/lwjgl/natives/linux/amd64/*:./lib/grpc/*"
  Main --limithp 400 400 --fastmode --disable-window --mute --grey-bg --grpc-auto` (it still needs a display; a game is 3
  rounds; results in `log/point/*.csv`, replays in `log/replay/`).
- Our Python AI connects with **pyftg 2.1.1** (released the same day as the game; 2.3 does not talk to 6.3) through the
  gRPC gateway on port 50051: `devtools/fightingice/probe.py` (walk forward, kick when close) played a full game vs the
  built-in `MctsAi23i` (the 2023 competition's MCTS AI, shipped in `data/ai/`).
- Built-in AI vs itself (fast mode): 3 close rounds (HP left 322/330, 267/372, 345/362).

## Open before a rule is written
- The probe **won all 3 rounds** vs MctsAi23i (95/0, 26/0, 12/0 HP), which is not believable for a 2-rule bot. Likely the
  MCTS AI gets too little thinking time with our setup (fast mode / remote control). Check first: MctsAi23i vs a
  do-nothing AI and vs itself through the same gRPC path, and with and without `--fastmode`; only then pick the opponent
  and write the pass rule (characters ZEN / GARNET / LUD; new seeds for the final; sides swapped).

## Opponent check (2026-12-24 05:30)
Same probe vs MctsAi23i at **normal speed** (no `--fastmode`, rounds 34-39 s): MctsAi23i won 1 round, the probe 2
(0/80, 50/0, 23/0 HP). So fast mode was not the main cause: MctsAi23i is a modest opponent in this setup (it was built for
the competition's sound/blind track). That is why the rule below also compares against the probe.

## Task and pass rule (written before our real AI exists)
- Our AI = a new rule-based fighter (`devtools/fightingice/fighter.py`; may later be distilled into a small network).
- **Design:** any number of games on character ZEN at normal speed.
- **Final, run once after our script is frozen (sha256 written here first):** 10 games = 30 rounds vs MctsAi23i at normal
  speed, character ZEN on both sides, our AI as P1 in 5 games and P2 in 5; the probe (frozen as it is now) plays the same 10
  games as a baseline.
- **Pass:** our AI wins **≥ 70% of the 30 rounds** AND wins **more rounds than the probe** in the same 10 games.

## Design results and rule v2 (2026-12-24 06:00; no final has been run)
Design games, fast mode, 1 game per side (6 rounds) vs MctsAi23i:
| AI | Rounds won |
|---|---|
| fighter v1 (guards a lot, specials, throws) | 1 / 6 |
| fighter v2 (pressure + specials + anti-air, guards only fireballs) | 3 / 6 |
| **probe** (walk forward, kick when close) | **6 / 6** |

MctsAi23i loses every round to non-stop kicking, so it cannot tell a good fighter from a 2-rule one, and rule v1
("≥ 70% vs MctsAi23i AND more rounds than the probe") cannot be passed when the probe wins all 30. Rule v1 was written
before the probe was measured properly; that was the mistake (lesson recorded). **Rule v2 (replaces v1, written before
any further tuning and before any final):** final = 10 games (30 rounds) of our fighter **vs the frozen probe**, ZEN on
both sides, our fighter P1 in 5 games and P2 in 5, normal speed; **pass: our fighter wins ≥ 70% of the 30 rounds**, AND in
a further 10 games vs MctsAi23i it also wins ≥ 70% of rounds. Probe frozen now: `probe.py` sha256 prefix written at
freeze time below.
- Probe frozen: `probe.py` sha256 prefix `f4661215084f318b`.

## Tuning log vs the frozen probe (design, fast mode, 6 rounds each; no final run)
| Version | Rounds won | HP left (ours / probe), typical |
|---|---|---|
| v3 guard-on-incoming + punish | 0 | 0 / 160-390 |
| v4 spacing with long kick (prediction bug: back-stepped almost always) | 0 | 0 / 244-400 |
| v5 spacing, prediction fixed | 0 | 0 / 346-395 |
| v6 rhythm-timed punish | 0 | 0 / 400 |
| **input fix 1:** send the first key of a command the same frame (guards were held every other frame) | 0 | 0 / 388 |
| **input fix 2:** no control gate (late data said "no control" exactly when the guard had to be held) → v6 | **1** | 12/0 win; others 0 / 39-168 |
| v6 with a wider punish window (18) | 0 | 0 / 57-200 |
| spacing with both input fixes | 0 | **80-190** / 280-400 (all go to time) |
Lessons: the game's data is 15 frames late, so reacting to a 5-frame kick is impossible; guarding works only when the
back key is held continuously. Rhythm punishing does damage but leaves us open; spacing defends but rarely hits. Next:
combine them (guard by default in range, punish only in the predicted recovery window, long kick in its band), then a
small parameter search (window, punish move, band edges) as the hourly step.
- **Combo mode (design, 2026-12-24 07:30):** guard by default in range, punish in the predicted recovery window (data is 15
  frames late: a kick seen as just started is really in recovery), long kick in its band, and walk-in-and-kick pressure when
  the opponent has not attacked for 20 frames. Fast mode: 6/6 and 5/6 vs the probe, 4/6 vs MctsAi23i. **Normal speed: 6/6 vs
  the probe, 4/6 vs MctsAi23i** (all 3 losses as P1, all 3 wins as P2: a side effect to find before freezing).
- **Side effect confirmed (2026-12-24 06:50):** combo vs MctsAi23i, 2 games per side (fast): **P1 1/6, P2 6/6** (7/12). The
  built-in AI shows the same bias against itself (its mirror match: P2 won all 3 rounds), so P2 looks advantaged in this setup
  (MctsAi23i plays better as P2). The final plays 5 games per side, so the fighter must improve as P1 to reach 70%. Tried: a
  high/high/low kick mix + throws vs a guarding opponent (`use_mix`): 3/6, worse, kept off. Next: find what MctsAi23i does
  differently as P2 (replay files in log/replay), and try P1-specific spacing.
- **Side-specific pressure (2026-12-24 07:45):** pressure after 5 quiet frames as P1, 20 as P2 (a single value of 5 gave P1
  3/6 but P2 4/6). Fast mode, 2 games per side: **vs MctsAi23i 10/12 (P1 5/6, P2 5/6); vs the probe 12/12.** Next: a
  normal-speed check, then freeze (sha256 here) and the final under rule v2.
- **Normal speed check (07:55):** the same fighter vs MctsAi23i at normal speed, 1 game per side: **3/6** (P1 1, P2 2).
  Fast mode makes MctsAi23i weaker (less thinking time per frame), so fast-mode tuning over-estimates us. Not frozen; all
  further tuning vs MctsAi23i at normal speed (slower: ~3 min per game).
- **Normal-speed tuning, 2026-12-24 08:00-08:40.** Reference: the probe beats MctsAi23i **6/6 at normal speed** too, so vs
  MctsAi23i relentless pressure is the answer. New `read` mode (guard-and-punish only vs a repetitive attacker, else the probe's
  walk-and-kick) scored **0/6** vs MctsAi23i at normal speed, three times (also with the probe's exact centre-distance
  trigger, and with a release-then-press rule for attack buttons). Choice counts show it IS in pressure mode (~2,500-3,000 kick
  choices per round) yet MctsAi23i keeps 370-400 HP, while the probe with the same choices wins. **Open bug: the fighter's
  key pipeline (same-frame first key + no control gate + release logic) does not deliver kicks like the probe's simple
  alternate-frame loop.** Next session: compare the two pipelines key by key (log the Key sent each frame), e.g. by running the
  probe's processing() inside Fighter for the pressure branch only. Default mode back to `combo` (best normal-speed result so
  far: 6/6 vs probe, 4/6 vs MctsAi23i).
- **Input bug FIXED (2026-12-24 09:30):** sending a command's first key the same frame was right for guards (they must be
  held) but wrong for attacks: the kick button stayed pressed and new attacks did not start. Now only guards go out the same
  frame; everything else uses the probe's rhythm (queued, sent next frame, button pressed/released on alternate frames).
  Read mode at **normal speed: 6/6 vs the probe** (three rounds without taking damage) and **4/6 vs MctsAi23i** (both losses
  by 14 HP); fast mode 5/6 vs MctsAi23i.
- **Stricter opponent reading (6 identical attacks in a row instead of 4), normal speed, 1 game per side:** **6/6 vs
  MctsAi23i** and **6/6 vs the probe**. Design target reached on both opponents; next: freeze `fighter.py` (sha256 written
  here) and run the rule-v2 final once (10 games vs the probe + 10 vs MctsAi23i, normal speed, sides swapped).

## Frozen before the final (2026-12-24 10:00)
`devtools/fightingice/fighter.py` sha256 prefix `7aa21686fad37e20` (read mode, strict reading, side-specific pressure); probe `f4661215084f318b`
(unchanged since its freeze: f4661215084f318b). Final per rule v2: 10 games vs the probe and 10 vs MctsAi23i, normal speed,
ZEN both sides, 5 games as P1 and 5 as P2 each; pass = ≥ 70% of the 30 rounds vs each. Run once:
`duel.py --ours fighter --vs Probe --games 5 --out docs/fightingice-results/final-probe.jsonl` and the same with
`--vs MctsAi23i` (`final-mcts.jsonl`).

## Final result (2026-12-24, run once, normal speed): **PASS**
Fighter `7aa21686fad37e20`, probe `f4661215084f318b`, 10 games each (5 as P1, 5 as P2), 30 rounds per opponent:
| Opponent | Rounds won | as P1 | as P2 | Rule |
|---|---|---|---|---|
| Probe (frozen 2-rule kicker) | **30/30 (100%)** | 15/15 | 15/15 | ≥ 70% ✓ |
| MctsAi23i (the game's built-in AI) | **26/30 (87%)** | 13/15 | 13/15 | ≥ 70% ✓ |
Data: `docs/fightingice-results/final-probe.jsonl`, `final-mcts.jsonl`. Controller kind: **scripted** (hand-written
rules that read the opponent), not a trained network. **Rights: research-only** (the game's repository has no licence
file), so nothing is published (no package, video or page) until the owner approves the exact material.
