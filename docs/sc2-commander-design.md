# StarCraft II Commander: a learned AI that wins whole games (design, 2026-12-23)

**Owner's goal (2026-12-23):** "design a complete gameplay of a complete session of StarCraft 2 such that we create a
model capable to win a complete session; record this session once we created the best model, so it can become viral
on YouTube; design the best architecture possible, create this model, upload it and use it with our BOT-MMORPG AI — it
is our insignia. Do whatever you need on Windows; don't spend money, don't use my email, don't delete personal things."

## 1. Where we start (facts)

- **Skyfleet** (`devtools/sc2/bots.py`, frozen `fac31bd1`): a hand-written Protoss bot (economy, production, an air
  fleet of void rays, attack/sweep). Round 1 final: **24/24 vs Medium, 24/24 vs Hard**. Round 2: **Harder 16/24
  (needed 17: FAIL), VeryHard 19/24**. It has one plan; it doesn't adapt to what the enemy builds.
- Hardware: cloud sandbox (4 CPU cores, Linux StarCraft II 4.10 package, no graphics) and the owner's Windows PC
  (RTX 4080 Laptop 12 GB, 32 CPU cores, the current StarCraft II, real graphics, live recording).
- Rights: StarCraft II is **🔵 official_ai_license** (Blizzard's AI and Machine Learning License). We develop and train
  freely; every public item (model, video, screenshot) is reviewed by the owner first.

## 2. The goal, measurable

| Level | Built-in AI | Pass (pre-declared, run once, new maps × 3 races) |
|---|---|---|
| L1 (done) | Medium / Hard | ≥ 95% / ≥ 70% (Skyfleet: 24/24, 24/24) |
| L2 | Harder / VeryHard | ≥ 70% each |
| L3 | **Elite** | ≥ 60% |
| L4 (stretch) | CheatVision / CheatMoney / CheatInsane | reported, no promise |

"Wins a complete session" = the YouTube session: a best-of-5 against **Elite** on maps the model never trained on,
played live on the PC in the real game and recorded from the first second to "Victory". Only after L3 passes.

## 3. Architecture: "Commander" (learned) on top of "Skills" (scripted)

End-to-end learning of every click (AlphaStar-style) needs thousands of GPU-days; we have one laptop GPU and $0. The
best architecture for our budget is **hierarchical**: a small learned model makes the **decisions that win games**
(what to build, when to expand, when to attack or retreat, which army counters the enemy), and proven scripted
**skills** carry them out precisely.

```
 game state (python-sc2 raw API, no pixels)
   ├─ scalars: time, minerals, gas, supply, workers, bases, tech, upgrades, army value by type (ours / seen enemy)
   ├─ enemy memory: every enemy unit type ever seen + last-seen positions (fog of war remembered)
   └─ map planes 32×32: our units, enemy units seen, our buildings, enemy buildings known, pathable, creep
            │
   Encoder: MLP(scalars) + small CNN(planes) → 256-d  ──►  GRU(256) over decisions (memory of the game)
            │
   Heads (one decision every ~4 game-seconds):
     • macro    : expand / tech up / more workers / more army / save        (5)
     • army comp: void ray / carrier / stalker / immortal / colossus / mix   (6)
     • stance   : defend / harass / attack main army / attack base / retreat (5)
     • target   : one of 16 map regions                                      (16)
     • value    : chance to win from here (for training and the video's "win meter")
            │
 Skills (scripted, from Skyfleet, split into callable parts): economy, build order steps, production queue,
 army movement, focus fire, retreat-when-weaker, scouting, defense of the main.
```

Size: ~1.5 M parameters; one decision ≈ 2 ms on CPU. It runs anywhere the app runs; the GPU is for training only.

## 4. How it learns (all $0)

1. **S0 Imitation:** play many games with Skyfleet *and* its variants (different army mixes and attack timings),
   log (state, decision) every 4 s, train the Commander to copy them. It starts as good as Skyfleet, never worse.
2. **S1 Reinforcement learning vs the built-in AI** (PPO, reward = win/loss + small shaped terms: army value traded,
   bases), curriculum Hard → Harder → VeryHard → Elite. Runs on the **Windows PC**: 32 cores ≈ 8-12 games in parallel
   at full game speed, GPU for the updates. One full curriculum is days of PC time, not months.
3. **S2 League:** past versions of the Commander as extra opponents, so it doesn't overfit one built-in AI.
4. Every version is **additive**: Skyfleet stays frozen and published results stay as they are; a version replaces the
   previous champion only if it beats it on validation maps.

## 5. Honest testing

- Training maps ≠ validation maps ≠ final maps (Blizzard's ladder packs give 7+ maps; final maps never touched before).
- Rule per level written in `docs/starcraft2-task.md` **before** its final; the model is frozen (sha256) first;
  run once; PASS/FAIL recorded with every game (`.jsonl` + replays).
- Same game build for the final and the video (the PC's Windows build).

## 6. The YouTube session (only after L3 passes)

Recorded live on the PC with `devtools/windows_pc/sc2_live.py` (real window, 30 fps, no overlay) + per-decision events
(the Commander's choice, its confidence and its win-chance value), so the AI Video Studio can show "what the AI is
thinking". Best-of-5 vs Elite on unseen maps. Owner reviews before anything is public.

## 7. In the app ("our insignia")

Packaged like the Kart Pilot: `model.pth` + manifest (architecture `sc2_commander`, controller **hybrid** = learned
Commander + scripted skills) + the skills code + the play manifest with its final test. Runnable; ▶ Play works on a PC
with StarCraft II installed (local games vs the built-in AI only, never Battle.net ladder). Uploaded **private** first;
public only after the owner reviews it (licence rule).

## 8. Plan

| Step | Where | Output |
|---|---|---|
| P1 State encoder + decision set + skills split out of Skyfleet; game logger | sandbox | code + tests, no game needed |
| P2 Windows build check of Skyfleet (running now on the PC) | PC | baseline on the PC's build |
| P3 Imitation data: Skyfleet + variants, ~500 games | PC | dataset |
| P4 Commander v0 (imitation) ≥ Skyfleet on validation | PC GPU | model v0 |
| P5 RL curriculum Hard→Elite, league | PC GPU, days | v1, v2, … |
| P6 L2 final, L3 final (rules first) | PC | PASS/FAIL |
| P7 Elite best-of-5 session recorded | PC | the video's raw capture |
| P8 Package, private upload, owner review, app ▶ Play | both | "our insignia" |

Never: Battle.net ladder or online play, memory reading, anything paid, the owner's email, deleting the owner's files.

## Progress log

- **P1 done (2026-12-23):** `devtools/sc2/commander/` — `decisions.py` (decision set + Skyfleet's plan as the teacher, 5
  variants), `features.py` (snapshot of the raw game state → 58 numbers + 5 maps of 32×32), `model.py` (the Commander
  network, ~1.5 M params, hash-checked save/load), `bot.py` (CommanderBot: a decision every 4 game-s, carried out by
  Skyfleet's skills, which also support carriers / stalkers / immortals / colossi), `play.py` (one game + the decision
  log for imitation). Smoke game in the sandbox: teacher "skyfleet" vs Easy on Acropolis → **Victory** (516 game-s,
  126 decisions logged). Skyfleet itself (`bots.py`) is untouched. Tests: `tests/test_sc2_commander.py`.
- **P3 done (2026-12-23):** 252 imitation games: 78 in the sandbox (Medium/Hard, teacher won 77) + 174 on the PC
  (Medium 43/43, Hard 45/45, Harder 33/43, VeryHard 36/42), ~40,000 decisions; training maps only (final maps refused).
- **P4 done (2026-12-23):** Commander v0 trained on the PC's RTX 4080 in 78 s (`devtools/sc2/commander/train.py`, 30 epochs,
  split by game, weights sha256 `1b3a1dcc9096c7da…`, backed up). Copying the teacher on 37 held-out games: macro 0.96,
  army 0.85, stance 0.99, target 0.97, win prediction at the end 1.0. **Real games vs Hard** on the training maps (design
  check, seeds 3001-3006, same seeds for both): **v0 6/6**, Skyfleet teacher 6/6; v0 is a bit slower (mean 663 game-s vs
  626). So v0 plays whole games by itself at the teacher's level vs Hard. Next: P5, learning to beat Harder / VeryHard
  (where the teacher only wins 77% / 86%), on the PC.
- **P5 code ready (2026-12-24):** `devtools/sc2/commander/improve.py`: expert iteration. Each round the champion plays
  games vs Harder/VeryHard on the training maps, sampling its choices (temperature 0.7) to explore; a candidate is
  fine-tuned from the champion on the WON games only (`train.py --only-won --init`); champion and candidate then play the
  same fixed check games (greedy); the candidate is promoted only if it wins more (ties keep the champion). Resumable per
  round; final-test maps refused. Smoke-tested in the sandbox (a sampled game vs Harder; a one-epoch fine-tune from v0).
  Queued for the PC as job `sc2_improve` (4 rounds x 48 games, 18 check games, 8 at once). The L2 final (Harder/VeryHard
  ≥ 70%) and its rules are written before any final is run.
- **P5 done (PC, 2026-12-24 10:06):** expert iteration, 4 rounds. Champion = round-2 candidate (beat the previous
  champion 16-13 in 18 check games), kept through rounds 3 (14-10) and 4 (11-10; 6 games crashed when SC2 ran on the
  Intel iGPU, now pinned to the NVIDIA GPU). Weights `ebc18a52`, in the private handoff `sc2-commander/models/p5-champion/`.
  18 check games is noisy, so next is a paired design check (champion vs the Skyfleet teacher, same 6 seeds, training
  maps) vs Harder and vs VeryHard (jobs 803e02, 60918a, at most 6 games at once). The L2 final rule goes into
  `docs/starcraft2-task.md` before any final.
