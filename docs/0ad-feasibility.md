# 0 A.D. in the sandbox: feasibility (2026-12-18)

0 A.D. is a free, open-source historical real-time strategy game (Wildfire Games; code GPL-2.0,
art CC-BY-SA 3.0). Official site: https://play0ad.com/. It is never bundled with BOT-MMORPG-AI.

**Works here (measured):**
- Installed from Ubuntu: `apt-get install 0ad` → 0 A.D. **0.0.26 (A26)**, about 3.4 GB on disk.
- It refuses to run as root, so it runs as an unprivileged `gameplay` user (`useradd -m gameplay`,
  then `runuser -u gameplay -- env XDG_RUNTIME_DIR=/tmp xvfb-run -a ...`). `-nonvisual` still opens
  an SDL window and crashes without a display, so it runs on Xvfb.
- The **official RL interface** (`pyrogenesis -mod=public --rl-interface=127.0.0.1:<port>`) answers
  the official Python client `zero_ad` (A26: `source/tools/rlclient/python`, stdlib only; not on PyPI,
  fetched from the official GitHub mirror at tag A26).
- Sample scenario "Arcadia": `reset` in 3.7 s; 9 units per side (Spartan spearmen, javelin cavalry,
  women, civic centre); `step()` works; ~0.47 s per step on this CPU while another game was recording.

**Plan (next, not done):** a small "unit micro" fight on a scenario map: our soldiers vs the same
number of enemy soldiers. Baselines: do nothing (units defend themselves), "everyone attacks the
nearest enemy", random. Score: fights won and health left, over new seeds, rule written first.
OllaBridge stays the slow "smart brain" (build order, advice), never the real-time hand.

## Unit-fight harness (written before any result, 2026-12-18)

`devtools/sim_games/zad_fight.py`: in "Arcadia", the enemy army attacks ours; our side is played
by a **rule**: `idle`, `nearest` (each soldier hits the nearest enemy), `focus` (everyone hits
the weakest enemy), `random`. Score: wins (every enemy soldier gone, some of ours left) and
our soldiers' health left, over seeds 1-5, max 300 steps. **This batch measures baselines only**;
no learned or OllaBridge player is claimed. A future player is compared with these numbers under
a rule written before its test.

Harness fixes before any valid fight (2026-12-18): the first try sent every order as a
(player, action) pair, which the A26 client ignores (it takes actions and player ids as two lists),
so nothing moved; the armies also start ~700 m apart and one RL step is a 200 ms turn. Now every
fight opens the same way (both armies walk to the middle for 30 s, then the enemy attacks), our rule
gives orders every 2 s, and a fight lasts 600 steps (2 minutes of game time).

## Baseline fights (run 2026-12-19, seeds 1-5, 4 vs 4 soldiers, max 600 steps = 2 min)

| Our rule | Fights won | Our health left (mean) |
|---|---|---|
| focus (everyone hits the weakest enemy) | 5/5 | **0.52** |
| nearest (each soldier hits the nearest enemy) | 5/5 | 0.43 |
| idle (no orders; units defend themselves) | 5/5 | 0.35 |
| random (new random target every 2 s) | 1/5 | 0.08 |

Honest notes: these are rules, not a learned AI. The scenario barely changes with the seed
(`nearest` and `focus` give the same result on seeds 2-5), so before a learned or OllaBridge player
is compared, the starting positions and army sizes need to vary per seed. Our side wins with any
sensible rule because the enemy attacks into our defence; switching targets at random loses.
Data: `docs/0ad-results/baseline-fights.json`.

## Varied fights (`--variety`, seeds 1-10, 4 rules, 2026-12-19) — setup not good enough yet
| Rule | Wins | Our health left (mean) |
|---|---|---|
| idle | 1/10 | 0.11 |
| nearest | 1/10 | 0.50 |
| focus | 1/10 | 0.53 |
| random | 1/10 | 0.55 |

What the per-fight data shows (`docs/0ad-results/variety-design-fights.jsonl`): most `focus`,
`nearest` and `random` fights hit the 2-minute limit with the enemy still at full strength (e.g.
7 of 7 enemy soldiers left) while our soldiers kept 77-80 % health, so often **no real fight
happened**; probably our soldiers chased an extra enemy soldier spawned in an awkward place. Idle
soldiers usually died (0 left) after the enemy attacked. So wins are rare for every rule and
"health left" is not comparable when no fight took place: **no conclusion about tactics** from
this batch. A batch takes ~2 h here.

Fix to try next (new rule first): spawn the extra soldiers inside each army's group, fight for
longer (e.g. 1,500 steps = 5 min), and score the **exchange** (enemy soldiers killed minus ours
lost) instead of wins only.

## Fight setup v2 (written before running it, 2026-12-19)
Fixes for the varied fights: the enemy is a fixed scripted opponent that re-orders every soldier
to attack the **nearest** of ours every 2 s (so a fight always happens); extra soldiers spawn
tightly inside their own army (3 m apart); fights last up to **1,500 steps (5 min)**; every fight
records the **exchange** = enemy soldiers killed − our soldiers lost, plus wins and health left.
This batch checks the setup, not a model: seeds 1-5, rules idle / nearest / focus / random.
**The setup is good enough** if ≥ 80 % of fights end before the limit (one side wiped out) and
the rules do not all get the same exchange. Only then is a learned or OllaBridge player compared,
under its own rule written first.

### Setup v2 result: **not good enough** (2026-12-19)
19 of the planned 20 fights finished (the last one, `random` on seed 5, never reported).
Only **13 of 19 (68 %)** ended with one side wiped out; the rule needed 80 %. Even if the
missing fight had been decided it would be 14 of 20 (70 %).

| Rule | Wins | Mean exchange | Decided |
|---|---|---|---|
| idle | 1 / 5 | −1.8 | 5 / 5 |
| nearest | 0 / 5 | −1.8 | 3 / 5 |
| focus | 1 / 5 | +0.2 | 3 / 5 |
| random | 1 / 4 | −1.0 | 2 / 4 |

The rules do get different exchanges (focus best), but the undecided fights are the problem:
in seed 5 both sides stood still with 3 of ours and 7 of theirs alive for the full 5 minutes,
so the scripted enemy's "attack the nearest" orders are not always taken up. No model is
compared on this setup. Next fix to try (new rule first): re-issue the enemy order whenever a
soldier is idle, not only every 2 s, and count a timeout as a loss for the side with fewer
soldiers. Data: `docs/0ad-results/setup-v2.jsonl`.

### Setup v3: investigation notes (2026-12-20, no fights run)
Idea: re-order only **idle** enemy soldiers (re-ordering all of them every 2 s may cancel attacks
already under way, which would explain armies standing still), and score a timeout as a loss
for the side with fewer soldiers. The A26 Python client has no idle flag on `Entity`, so the
game's script hook was tried: `game.evaluate("Engine.QueryInterface(id, IID_UnitAI).IsIdle()")`
returns `None` (the hook gives back no values this way), and a second probe wrapping the result
hung past 5 minutes. Next session: read UnitAI state another way (e.g. compare each soldier's
position and health between steps: an enemy that neither moved nor lost/caused damage for
~2 s is treated as idle), then write the v3 rule and run seeds 1-5 one seed per run (each
fight can take up to ~12 minutes here, and the sandbox is reclaimed while idle).

## Fight setup v3 (written before running it, 2026-12-20)
Same as v2 (`--variety`, up to 1,500 steps), with one change to the scripted enemy
(`--enemy-policy stalled`): every 2 s, an enemy soldier that **has not moved more than 1 m in
the last 2 s while our soldiers lost no health** gets a new "attack our nearest soldier" order;
soldiers that are fighting or walking are left alone (re-ordering them cancels their attack).
A fight that reaches the step limit is **scored as a loss for the side with fewer soldiers**
(draw if equal), next to the existing "decided" flag.
**Check (setup only, no model):** seeds 1-5, rules `idle` and `focus` (10 fights), run one seed
at a time. **The setup is good enough** if ≥ 80 % of fights end with one side wiped out
**and** the two rules do not get the same mean exchange. Only then is a learned or
OllaBridge player compared, under its own rule written first.

### Setup v3 result: **good enough, just** (2026-12-20)
10 fights (seeds 1-5 × idle/focus), one seed per run. **8 of 10 (80 %)** ended with one side
wiped out (rule: ≥ 80 %), and the rules got different mean exchanges, so the setup passes,
at the bar exactly.

| Rule | Wins | Mean exchange | Decided | Results (timeouts scored by soldiers left) |
|---|---|---|---|---|
| idle | 1 / 5 | −1.8 | 5 / 5 | loss, loss, win, loss, loss |
| focus | 1 / 5 | **0.0** | 3 / 5 | loss, loss, win, loss, loss |

Both undecided fights are `focus` on seeds 1 and 5: both armies stood still for the full
5 minutes with ours at ~80 % health, so "everyone hits the weakest enemy" can still stall
(the weakest enemy may be out of reach). Data: `docs/0ad-results/setup-v3.jsonl`.
**Next:** a learned or OllaBridge-planned player can now be compared on this setup, under its
own rule written first; a sensible first step is a `focus` that falls back to the nearest enemy
when the weakest one is not reached within a few seconds.

## First player: `focus_near` (rule written 2026-12-20, before any run)
Our rule `focus_near`: everyone attacks the weakest enemy soldier **within 40 m of our army's
centre**; if none is that close, the nearest enemy soldier. Setup v3 (`--variety`,
`--enemy-policy stalled`, 1,500 steps), compared with the `idle` and `focus` baselines.
**Design:** seeds 1-5 (the setup-check seeds). **Final (once):** seeds 101-110 for
`focus_near`, `focus` and `idle`. **Pass:** `focus_near` has a higher mean exchange than both
baselines on the final seeds **and** at least as many fights won as `focus`.

### `focus_near` design notes (2026-12-20, seeds 1-2 only; no final run)
- v1 (re-sends its order every 2 s): seed 1 undecided (4 vs 6, same stall as `focus`),
  seed 2 exchange −1 (better than `focus` −2, `idle` −3).
- v2 (order only when the target changes): seed 1 **still** undecided, exactly the same
  (4 of ours, 6 untouched enemies, 5 minutes). So the seed-1 stall is not about which enemy
  we pick or how often we order; something on that map keeps the armies apart (likely the
  meeting point, terrain or vision). Next: watch seed 1 in a replay (the RL interface can save
  one: `reset(..., save_replay=True)`) before changing the player again. The final seeds
  101-110 are untouched.

### Why seed 1 stalled, and `focus_near` v3 (2026-12-20, design seeds only)
A position log of seed 1 showed it: after the first clash both armies stood **98.4 m apart
and never moved again** for 1,300 steps, although both kept receiving attack orders. An
attack order on an enemy out of sight is dropped. `focus_near` v3 **walks toward a target
farther than 60 m** before attacking (the v3 enemy script is unchanged).

| Seed | 1 | 2 | 3 | 4 | 5 | Mean exchange | Decided |
|---|---|---|---|---|---|---|---|
| focus_near v3 | −2 | −2 | +5 | −1 | −1 | **−0.2** | 5 / 5 |
| focus | −1 (timeout) | −2 | +5 | −1 | −1 (timeout) | 0.0 | 3 / 5 |
| idle | −4 | −3 | +5 | −4 | −3 | −1.8 | 5 / 5 |

`focus_near` now settles every fight and clearly beats `idle`, but not `focus` on the design
seeds (focus's two stalls stop at −1 because nobody fights). Its rule needs it to beat both,
so it is **not frozen and the final seeds 101-110 stay unused**. Next: keep our soldiers
together (retreat wounded units behind the line) and re-test on the design seeds.

### `focus_retreat` (design seeds 1-5) and freeze before the final (2026-12-20)
`focus_retreat` = `focus_near` v3, plus soldiers below 30 % health step 25 m back behind
our line. Design: −2, −2, +5, **+3 (a win; every other rule lost seed 4)**, −1 → mean exchange
**+0.6**, 2 wins, 5/5 decided (focus 0.0 / 1 win; idle −1.8 / 1 win).
**It is the player sent to the final** under the `focus_near` rule above (higher mean
exchange than both `focus` and `idle` on seeds 101-110, and at least as many wins as
`focus`). **Frozen:** `devtools/sim_games/zad_fight.py` sha256 `71ba50906d4bb466…` (it holds the player
and both baselines). The final runs one seed at a time.

### Final result (2026-12-20): **PASS, narrowly**
Seeds 101-110, one seed per run, `zad_fight.py` hash unchanged after the run (`71ba5090…`).

| Rule | Mean exchange | Wins | Decided |
|---|---|---|---|
| **focus_retreat** | **−0.7** | **2 / 10** | 10 / 10 |
| focus | −0.8 | 1 / 10 | 4 / 10 |
| idle | −2.8 | 0 / 10 | 9 / 10 |

Rule: higher mean exchange than both baselines (−0.7 > −0.8 and −2.8) and at least as many
wins as `focus` (2 ≥ 1): **pass**. Honest reading: the margin over `focus` is small, and
`focus` stalled in 6 of 10 fights (a stall stops its losses at about −1). Our player still
loses more soldiers than it kills on average against the scripted enemy; it is a starting
point, not a strong 0 A.D. player. Data: `docs/0ad-results/final-focus-retreat.jsonl`.
Everything ran locally; nothing online.
