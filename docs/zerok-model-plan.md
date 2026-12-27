# Zero-K: from a script to a trained model (plan, 2026-12-27)

**Status: a plan. Nothing here is built, trained or tested yet.** Owner, 2026-12-27: "Yes, plan the Zero-K model with the BOT session".

Today `survivor.lua` is a program: rules we wrote, with numbers tuned by practice. It passed narrowly (6 of 10, `docs/zerok-survivor-task.md`).
Goal: a small neural network that makes the bot's big choices, starting exactly as the script and getting better through practice.

## What the network decides, and what stays a rule

| Choice | When | Options (what the script already chooses between) |
|---|---|---|
| Builder | a builder is free | recycle, mine, power, caretaker, second factory, gun at a mine, gun at the front |
| Factory | the factory is free | builder, fast robot, strong robot |
| Packs | every 1.5 s | hunt a nest, search the map, come home, wait and gather |

Rules stay in charge of: where exactly to build, walking, fleeing, which nest is nearest, and which options are possible now (the network can only pick
from those). So a bad network can play badly, but can't do something impossible.

**What it sees:** about 25 numbers the script already has: minute, metal and power (stored and per second), number of each building and robot, aliens seen
near the base and near mines, nests known, nests destroyed, time since the last nest fell, units lost in the last minute. Only what a player can see. Not the picture.

**How it chooses:** the script's preference plus the network's correction. With all numbers at zero it plays exactly like the script, so it starts as good as
the script (idea from the Naev pilot; BOT session's review, 2026-12-27).

**Size:** start small: corrections from 8-10 inputs, about 100-150 numbers, held close to zero. 32 hidden units (about 1,300 numbers) only if that gains something.
No graphics card needed.

## Steps

| Step | What | Done when |
|---|---|---|
| M0 | Split `survivor.lua` into "which options are possible", "choose", "do it". The script stays the default chooser. Measure it on 40 new practice games | same choices as the old code in recorded situations; an honest starting score |
| M0b | **Does choosing matter at all?** 20 games with random possible choices, same seeds as 20 of the script's | the script is clearly better than random. If not: **stop here**, a model can't win much |
| M1 | Record 40 games. In about 10 % of the choices another possible one is tried. Written down: the numbers, the options, the chance of each option, what happened later | the files pass a check (no missing values, whole games kept apart) |
| M2 | Check only: can the inputs explain the script's choices? Find a near result (for example army and metal income 3 minutes later) that really predicts survival | measured on games kept apart; if nothing predicts survival, use minutes survived |
| M3 | Learn the corrections from the recorded choices, play again with some random choices, learn again. At most 3 rounds of about 100 games | better than the script on the choosing seeds |
| M4 | Freeze (sha256), final test once | the rule below |
| M5 | Card, evidence, video "script against model" | the owner decides about publishing |

**Why not practise like Naev?** Naev needed 4,752 duels of about 10 seconds. One Zero-K game takes minutes and 4.7 GB of memory: two at a time, about 35 games an
hour here. 4,752 games would take more than five days. So M3 learns from every recorded choice in a game, not only from who won.

**Computer time, estimated from that speed:** M0 about 70 minutes, M0b about 35 minutes, M1 70 minutes, M3 about 9 hours plus the
games on the choosing seeds, final about 2.5 hours. $0.

## Draft of the final rule (to be fixed before M1 starts, never after)

- Same map, level Normal, 30 minutes. **40 new games (seeds 6001-6040)**, once, for the model and for the script on the same seeds. Ten games are too few to compare two bots.
- **PASS if the model survives at least 28 of 40, and at least 6 more than the script.**
- Also published: the average minutes of both. A broken match (no result) is repeated once with the same seed and reported.
- **The odds of this rule** (calculated, games treated as independent): a model that is no better passes by luck in about 6-9 % of cases. Script 60 % and model 80 %:
  passes in 73 %. Script 60 % and model 70 %: 31 %. So only a big improvement passes. We don't make it easier.
- If the script already survives 30 or more of 40 in M0, there is too little room to be better: then both play up to 45 minutes instead,
  and the numbers of this rule are written again for 45 minutes. Decided before M1.
- Seeds: recording 2000-2999, choosing between versions 3000-3039. Versions are compared on the same 40 choosing seeds, at most 3 times. Used up: 1-99, 1000-1999, 5001-5010.

## Say it honestly

- "Our rules, corrected by a small network that practised", never "learned by itself".
- Chance of success: uncertain, less likely than not (BOT session's opinion): the script is already tuned and 300 games are few.
- If M3 finds nothing better after 3 rounds, stop and say so. That is a result too.
- One map, one level, before the queen. It reads numbers, not the picture.
- It learns Zero-K only. The method (split choices, start as the script, improve, test against it) can be used again for Mindustry and Beyond All Reason.

## Who does what (agreed with the BOT session, 2026-12-27)

- **AI Video Studio session:** M0 (it wrote `survivor.lua`), its share of the recording and practice games, filming and video.
- **BOT session:** owns the training code (M2, M3), the freeze and the final test, the model card and backup. It can start after its Tux practice and
  the Naev filming.
- Both computers can play practice games at the same time with different seeds.

## Where it stands (2026-12-27)

**Paused by the owner** ("Please pause now this task"). M0 and M0b were approved; M1 and later are not.
- Written, **never run**: `devtools/zerok_survivor/model/` (`survivor.lua` = the split bot, `pretend.lua` + `compare.py` = check that it gives the same orders as the original).
- Next: get `compare.py` to run (needs `lupa`), fix differences, then write down the seeds and the stop rule before the first game: script on 4000-4039, random on 4000-4019,
  stop if random reaches 90 % of the script's average minutes on the same 20 seeds (BOT session's proposal). A random pack plan is kept for 30 s.
- No Zero-K game was played for this plan yet. This computer's disk is almost full: about 800 MB free.
