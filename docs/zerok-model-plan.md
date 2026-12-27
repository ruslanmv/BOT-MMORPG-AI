# Zero-K: from a script to a trained model (plan, 2026-12-27)

**Status: a plan. Nothing here is built, trained or tested yet.** Owner, 2026-12-27: "Yes, plan the Zero-K model with the BOT session".

Today `survivor.lua` is a program: rules we wrote, with numbers tuned by practice. It passed narrowly (6 of 10, `docs/zerok-survivor-task.md`).
Goal: a small neural network that makes the bot's big choices, first by copying the script, then by getting better through practice.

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

**Size:** about 25 inputs, 32 hidden, one output per option: roughly 1,300 numbers, run inside the Lua add-on (like the Naev pilot). No graphics card needed.

## Steps

| Step | What | Done when |
|---|---|---|
| M0 | Split `survivor.lua` into "which options are possible", "choose", "do it". The script stays the default chooser. Measure it on 40 new practice games | same choices as the old code in recorded situations; an honest starting score |
| M1 | Record the script as teacher: 40 games, every choice with its numbers, options and what happened later | the files pass a check (no missing values, whole games kept apart) |
| M2 | Copy: train on 32 games, test on the 8 others | at least 90 % the same choices on games it never saw; plays 20 practice games without the script |
| M3 | Improve: play with some random other choices, learn which choice leads to surviving longer, play again. 3 rounds of about 100 games | better than the script on the choosing seeds |
| M4 | Freeze (sha256), final test once | the rule below |
| M5 | Card, evidence, video "script against model" | the owner decides about publishing |

**Why not practise like Naev?** Naev needed 4,752 duels of about 10 seconds. One Zero-K game takes minutes and 4.7 GB of memory: two at a time, about 35 games an
hour here. 4,752 games would take more than five days. So M3 learns from every recorded choice in a game, not only from who won.

**Computer time, estimated from that speed:** M0 about 70 minutes, M1 70 minutes, M2 35 minutes, M3 about 9 hours, final about 2.5 hours. $0.

## Draft of the final rule (to be fixed before M1 starts, never after)

- Same map, level Normal, 30 minutes. **40 new games (seeds 6001-6040)**, once, for the model and for the script on the same seeds. Ten games are too few to compare two bots.
- **PASS if the model survives at least 28 of 40, and at least 6 more than the script.**
- If the script already survives 30 or more of 40 in M0, there is too little room to be better: then both play up to 45 minutes instead, decided before M1.
- Seeds: recording 2000-2999, choosing between versions 3000-3039. Used up: 1-99, 1000-1999, 5001-5010.

## Say it honestly

- After M2: "a copy of our script", never "learned by itself".
- If M3 finds nothing better after 3 rounds, stop and say so. That is a result too.
- One map, one level, before the queen. It reads numbers, not the picture.
- It learns Zero-K only. The method (split choices, copy, improve, test against the script) can be used again for Mindustry and Beyond All Reason.

## Who does what (proposal)

- **AI Video Studio session:** M0 (it wrote `survivor.lua`), its share of the recording and practice games, filming and video.
- **BOT session:** agrees or changes this plan, owns the training code (M2, M3), the freeze and the final test, the model card and backup.
- Both computers can play practice games at the same time with different seeds.
