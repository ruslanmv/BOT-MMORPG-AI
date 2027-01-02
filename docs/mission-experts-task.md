# MissionWorld • one set of eyes, three action heads

## Protocol agreed before any new run

Base `ultimate` at c435c317. Reference design on `feature/walk-with-map`
at e3e5471d. This is an offline MissionWorld experiment. No reserved finals,
public releases or game inputs. Scores below refer to the current manager.
All raw rows and weights stay outside source control, in private HF storage.

**Question.** V2 already shares a mission-conditioned MobileNetV3-Small,
3×3 grid, 128-wide projection and causal 15-picture TCN. Does replacing its
one action layer with three jointly trained layers help? The known mission
routes the output. Keep the existing mission embedding in both arms. No
learned gate, privileged state, new map, extra rules or scripted fallback.

**Before training.** Check the teacher on development IDs 3600–3619 (all three
missions). Require at least 19/20 per kind and zero budget breaches. Retain the
actual score. Freeze the original v2 round-zero image encoder, already taught
all three missions together on 180 episodes (100–279, 16,200 frames,
10 epochs). Regenerate those same demonstrations with the current teacher.
Train the shared spatial projection, mission embedding, TCN and all action
weights together. Frozen convolution features can be cached on CPU.
This tests specializing a joint base, not learning all convolutions anew.

**Paired lessons.** Starting from that same round-zero checkpoint, duplicate
its readout into each expert. Use 90 DAgger episodes in each round (raw worlds
300–389, 390–479), 90 steps maximum, teacher drives with probability 0.5
and labels every pre-action picture. Round one uses the common initial
student. In round two split driving episodes evenly between the two round-one
students of seed 17 within each mission. Give every arm the identical pooled
lessons. No unseen label is treated as a negative. Reset memory on a new
episode and tick cooldowns only for actions actually taken. Match v2's
180 + 90 + 90 lessons, six epochs per correction round over cumulative
recordings, 16-step clips, AdamW. Equal mission weight in each joint update.
Run training seeds 17, 29 and 43. The primary seed is 17, fixed in advance.
Also train three independent copies per seed on their respective mission's
clips for diagnostic action AUC and speed. Checkpoint hashes (SHA-256):

* Initial 4e17fb510141bd654d68cd91737caf17f8ed5ebf136c190248e3e8fc88775608
* Archived v2 99c43f7f21fa2a733b41a26e07e4448b9765e380852fc7e3ee29172736d7ff57

**One comparison after freezing.** Use only fresh MissionWorld IDs 3900–3959
for these 180 missions, same order and limits for each policy. Exclude old
900–959, 1900–1959, 2900–2959 and every reserved game test. Manager attempt
seeds are ID × 1000 + zero-based attempt. Check both raw and expanded splits.
Compare teacher, RandomPlayer(0), archived v2, paired one-head and three-head
players for each seed. Replace learned action scores with uniform random
choices (seed 17) through the same cooldown and recovery layer as an ablation.
Keep 8 herbs, 10 monsters, 3 flags, two attempts, 150 steps per attempt,
400 actions and 600 seconds. Report accumulated completion, first attempt,
single-attempt goals, interventions, falls and overruns. Only the farming
HUD supplies independent loot verification.

**Pass gates.** Each expert run must get at least 36/60 AND at least 18
more completions than random **per kind**, and no budget breach. Each must
beat both archived and paired v2 in total completions and worsen when its
scores are randomized. A tie is not a win. Report paired changes across
worlds and the range across training seeds. Do not pool replays of a world
as independent data. The old 63/37/58% are context, never the comparator.

For each mission compare mean macro one-vs-rest teacher-action AUC across
three seeds with the separate model on the same fresh teacher traces (raw
3900–3959). Include classes with both labels, report support and exclusions.
Missing evidence gives no pass. Maximum loss 0.02 per mission. Median
single-image CPU time for all three outputs together must be ≤70% of three
separate models, warm, one thread, same input, 15-frame history. Also report
one routed read versus v2. These diagnostics cannot substitute for playing.
Use exact values for decisions. Freeze source and weights before this check,
run once, retain failures. Only a full pass permits considering Luanti, then
Veloren. App Play and publication are separate checks.
