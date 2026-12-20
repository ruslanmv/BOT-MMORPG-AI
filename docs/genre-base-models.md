# AutoTeach Smart Base (design)

Status: **design, plus experiment B0 in `devtools/` only.** Strictly additive:
nothing that exists today changes unless someone picks a Smart Base.

![Smart Base](images/diagram-base-models.svg)

## Two kinds of model

| | **AutoTeach model** (exists today) | **Smart Base** (new, optional) |
|---|---|---|
| What it is | An AI for **one game**: it sees or plays that game | General "eyes" for **a type of game**, with no answers of its own |
| Used for | Predictions in the app (Try it, Run Bot, GamePilot) | Only as a **starting point** to train a new AutoTeach model |
| Made by | AutoTeach on one game's recordings | The Smart Base factory, from many free games of one genre |
| Required? | — | **Never.** "Start from zero" always works, exactly as today |

In one line: learn once, transfer the knowledge, improve with every game. Players
just see "Choose a game → Teach AI → Test → Use".

## What changes and what doesn't

| Component | Action |
|---|---|
| AutoTeach training, gate, fresh test | Preserve |
| Existing AutoTeach models, plans, plan hashes | Preserve |
| ModelHub, Model Store, `approved.json` | Preserve |
| Game connectors, capture, Run Bot | Preserve |
| Smart Base factory and benchmark (`devtools/`) | Add |
| Smart Base registry, resolver, loader (`plugins/ai_training/smartbase/`) | Add |
| Optional `base_model` in a plan | Add (default: none) |
| Base versioning and rollback | Add |

The app must work fully without any Smart Base.

## Six families, two sizes

| Family | Learns from (free games) | Good start for |
|---|---|---|
| Racing | SuperTuxKart, MetaDrive, CarRacing, highway-env | karts, cars |
| Flying | FlightGear, LunarLander (+ PyFlyt later) | planes, drones, space |
| RPG / MMORPG | Flare, NetHack, Knights Archers Zombies | screens, menus, top-down fights |
| Open world | Luanti, Crafter, Miniworld | block and sandbox worlds |
| Shooter | ViZDoom (+ future first-person games) | first-person enemies |
| Universal | every eligible recording | anything else |

- Each family has two sizes: **MobileNetV3-Small** (about 1.1 M parameters, the
  default) and **EfficientNet-simple** (about 4.3 M, only where benchmarks show it
  pays off).
- That's 12 variants internally, but **players never pick among 12**: the resolver
  picks one.

## Keeping bases apart from playable models

Today's store finds any repo whose name starts with `autoteach-` and carries the tag
`bot-mmorpg-ai`, including community repos not on the approved list (see
`plugins/ai_training/store.py`). A base named `autoteach-base-*` would show up as a
broken "community model" in today's app. So bases are kept apart in every property:

| Property | AutoTeach model | Smart Base |
|---|---|---|
| Repo name | `autoteach-…` | `smartbase-<family>-<network>` |
| Discovery tag | `bot-mmorpg-ai` | `bot-mmorpg-ai-base` (never `bot-mmorpg-ai`) |
| Manifest | `student_manifest.json` | `base_manifest.json` |
| Weights | `model.pth` | `backbone.safetensors` |
| Approved list | `approved.json` | `approved-bases.json` |
| Purpose | predictions | training start only |

Example: `ruslanmv/smartbase-racing-mobilenet`, `ruslanmv/smartbase-openworld-efficientnet`.

`base_manifest.json` gives:
- kind `smartbase`, family, network, input size and preprocessing
- version and parent version
- SHA-256 of the weights and of the manifest
- the exact tensor names and shapes
- every source game with its licence and recording ids
- the benchmark results

The approved list pins an exact Hugging Face revision and both hashes, and it can
be signed with the same admin key as `approved.json`.

## How an AutoTeach model starts from a base

1. **Resolve before approval.** `SmartBaseResolver` suggests a base from the game's
   genre, the measured transfer results, the network, licence eligibility, app
   compatibility and what is cached locally. It suggests Universal if that measures
   better than the genre base, and "from zero" if nothing compatible is approved.
2. **Pin.** The approved plan carries `base_model = {id, version, revision,
   weights_sha256}`. The system never swaps it for another during training.
3. **Hash stays the same when unused.** `base_model` is left out of the plan hash
   when it's empty, the same pattern `label_source` uses, so old plans keep their hashes.
4. **Load safely.** The base is downloaded and verified before training; training is
   fully offline. Loading checks the network type, input contract, tensor names,
   shapes, data types, size limits and hashes, with `weights_only` /
   `safetensors`. Then a fresh answer layer is added for this game.
5. **Train:** the answer layer alone first, then light fine-tuning of everything.
6. **Same gate, same fresh test.** A model built from a base is checked exactly like
   one from zero, and stays `testing` until a person activates it.

| Situation | What happens |
|---|---|
| Smart Base off (default) | Exactly today's path |
| No approved base | Offer "from zero" |
| Offline | A cached, verified base, or "from zero" |
| Download interrupted | Existing files untouched |
| Hash or shape mismatch | Base rejected, nothing loaded |
| Pinned base missing at training time | Stop safely; offer a revised plan |
| Training fails | Current model untouched |

## Improving with every new game, never destroying

- **Every version is kept.** Racing v1, v2, v3… are separate repos/revisions. A
  failed v4 never replaces an approved v3.
- **Each new version replays earlier recordings.** A new version always trains on
  representative recordings of the earlier games too, so it doesn't forget them.
- **A new game can feed several families.** For example, a new block game feeds both
  Open world and Universal.
- **A new base never touches a player's active model.** It can only be used to
  train a *candidate*: "Improved AI knowledge is available — Keep current model /
  Train improved version". No forced retraining, no automatic activation.

## Proof before a base is promoted

"Leave one game out": build the base without the target game, then train the target
from zero and from the base with the same loop, pictures and seeds. Score both on
the target's **fresh recording**.

| Requirement | Value |
|---|---|
| Better generalisation | +0.03 fresh macro-F1, **or** the same score with half the pictures |
| Previous games | no big drop |
| Seeds | at least 3 |
| Independence | separate games, tracks/worlds and recording sessions |
| Integrity | hashes verified; training offline |

The answer can be "this base doesn't help this game", and it's reported as such.
Validation recordings tune settings; the final fresh test is used once.

## B0 results (2026-12-13): the Racing base did not help

Racing base built from MetaDrive (1,308 pictures), CarRacing (2,500) and highway-env
(1,300), with SuperTuxKart left out. SuperTuxKart "kart close ahead" was then trained
from zero and from the base with the same loop, pictures and seeds (BatchNorm
re-estimated for both), and scored on 1,782 pictures from 6 unseen tracks.
Guessing scores 0.35.

| Training pictures | From zero (macro-F1, 3 seeds) | From base | Gain | Base won |
|---|---|---|---|---|
| 2,984 (all) | 0.800 | 0.756 | **-0.044** | 0 of 3 |
| 746 (a quarter) | 0.749 | 0.677 | **-0.072** | 0 of 3 |

**Verdict: no transfer; the base made SuperTuxKart worse**, most of all with less data.
Likely reasons: the three source games look very different from SuperTuxKart's 3D
view (two are top-down, one is a tiny 96x84 picture), and the base fitted its
source tasks almost perfectly (loss 0.06), so its features are narrow. Nothing is
published. Next: a universal base from all other games (more variety) is tried once.
The first run's +0.46 "gain" was an artefact of missing BatchNorm re-estimation and
has been discarded.

### Second try: a universal base (14 games, SuperTuxKart left out)

Same test, base learned from MetaDrive, CarRacing, highway-env, FlightGear,
LunarLander, Flare, NetHack, KAZ, Luanti, Crafter, Miniworld, ViZDoom, SuperTux and
OpenTTD (up to 1,200 pictures each, 4 epochs).

| Training pictures | From zero | From universal base | Gain | Base won |
|---|---|---|---|---|
| 2,984 (all) | 0.800 | 0.784 | **-0.017** | 0 of 3 |
| 745 (a quarter) | 0.749 | 0.666 | **-0.083** | 0 of 3 |

**Verdict: still no transfer.** More variety hurt less than the racing-only base with
full data, but the base never won. What we learned: "eyes" trained from zero on our
small game recordings are too narrow to give a new game a head start, especially with
little data, which is exactly when a base should help. Nothing is published, and the
app switch (B4) stays unbuilt: clients should not see an option that makes their AI
worse. The next attempt needs a different method, chosen on a validation split and
not on the fresh test: for example a much lower learning rate for the base layers,
or a base trained on far more pictures per game.

## Licence and author

**Owner decision (2026-12-12):** Smart Base models are released under
**Apache-2.0**, author **Ruslan Magana Vsevolodovna** ([ruslanmv.com](https://ruslanmv.com)).
Every base card and `base_manifest.json` carries `license: apache-2.0`, the author,
and the list of free games it learned from with each game's own licence (credit,
not bundling: no game files are ever included). Bases are uploaded private first
and made public by the owner. Commercial games never feed a base.

## Code layout

```
devtools/sim_games/
  base_benchmark.py      B0: leave-one-out experiment (exists)
  base_factory.py        build / version bases (B2)
src/bot_mmorpg/plugins/ai_training/smartbase/   (B1+)
  schemas.py   registry.py   resolver.py   loader.py   transfer.py   cache.py
tests/
  test_smartbase_compatibility.py   test_smartbase_security.py   test_smartbase_transfer.py
```

Small additive edits to existing files, each a no-op when no base is chosen:

| File | Edit |
|---|---|
| `schemas.py` | optional `base_model`, left out of the hash when empty |
| `advisor.py` | ask the resolver for a suggestion |
| `runner.py` | load a verified backbone before training |
| `api.py` | optional base availability endpoint |
| `export.py` | record the base in the model's provenance |
| AutoTeach UI | one switch: "Use existing AI knowledge" (off at first) |

## Development plan

| Step | Deliverable | Done when |
|---|---|---|
| B0 | `devtools/sim_games/base_benchmark.py`: Racing base without SuperTuxKart; 3 seeds, full and quarter data | results.json with an honest verdict |
| B1 | `plugins/ai_training/smartbase/` (schemas, safe tensor file, cache, loader, registry, resolver); optional `base_model` in plans; runner loads a verified backbone | old plan hashes and bundles unchanged; tests for hash, validation, tampering, shape/arch mismatch, end-to-end training from a base |
| B2 | `devtools/sim_games/base_factory.py` + connector tools (`smartbase_build`, `smartbase_list`); versions side by side, replay of earlier games | a base built, benchmarked and versioned by one call |
| B3 | Private HF repos `ruslanmv/smartbase-<family>-<network>` (Apache-2.0), `approved-bases.json`, `admin.py approve --kind base` | download + verify into the local cache, isolated from the store |
| B4 | Setup switch "Use existing AI knowledge" (off by default) + resolver suggestion | existing UI and buttons tests still pass |
| B5 | "Improved knowledge available" → candidate → review → rollback | no automatic activation |
| B6 | More families where B0-style tests show transfer | per-family evidence |

## Roadmap

| Step | What | Touches the app? |
|---|---|---|
| **B0** | Prove transfer: Racing base without SuperTuxKart, test on STK's 6 unseen tracks; then Open world without Luanti | No |
| B1 | `base_model` field (hash-safe), strict loader, tests that old plans and bundles are unchanged | Yes, but off by default |
| B2 | Factory: build, benchmark and version bases, with replay | No |
| B3 | Private HF repos with isolated names and tags, `approved-bases.json` | No |
| B4 | One optional switch in Setup, resolver suggestion, safe fallback | Yes, off at first |
| B5 | "Improved knowledge available" → train candidate → review → rollback | Yes |
| B6 | More families only where transfer is proven | No |

Before B4 reaches players, the full test suite must show that every existing plan,
model bundle, offline workflow, download, activation and rollback still works with
Smart Base off.

### Third try: gentle training of the universal base (rule written 2026-12-19, before any run)

Same universal base as the second try (file `b0-universal/backbone_features.pt`, sha256
`7b115d0161c28902…`, SuperTuxKart never seen), new way of training on top of it. Candidates:

| Name | New layers only first | Base layers then learn at |
|---|---|---|
| G1 | 1 epoch | 0.1× the normal rate |
| G2 | 2 epochs | 0.1× |
| G3 | 1 epoch | 0.01× |
| G4 | all 6 epochs | 0 (frozen base) |

**Choosing (validation only):** train on 7 SuperTuxKart training tracks (abyss, black_forest,
cornfield_crossing, fortmagma, gran_paradiso_island, snowtuxpeak, stk_enterprise), score
on 3 held-out training tracks (hacienda, scotland, volcano_island). Seeds 0-2, full and
quarter data. The candidate with the best mean gain over "from zero" (both data sizes
averaged) is chosen. The 6 fresh-test tracks are not touched while choosing.

**Final (once):** the chosen candidate, all 10 training tracks, scored on the 6 fresh-test
tracks, seeds 0-2, full and quarter data. **The base passes** if its mean gain is at least
**+0.03 macro-F1** at full data, or with a quarter of the pictures it is **within 0.01 of
"from zero" at full data** (0.800). Otherwise it fails and stays unpublished, and the
app switch stays unbuilt.

#### Third try, validation results (2026-12-20, 3 held-out training tracks; guessing 0.42)

| Candidate | Full data: zero → base (gain) | Quarter data: zero → base (gain) | Mean gain |
|---|---|---|---|
| G1 (1 warm epoch, base at 0.1×) | 0.871 → 0.630 (-0.241) | 0.738 → 0.659 (-0.079) | **-0.160** (best) |
| G2 (2 warm epochs, 0.1×) | 0.871 → 0.550 (-0.320) | 0.738 → 0.655 (-0.083) | -0.202 |
| G3 (1 warm epoch, 0.01×) | 0.871 → 0.409 (-0.461) | 0.738 → 0.607 (-0.132) | -0.296 |
| G4 (frozen base) | 0.871 → 0.343 (-0.528) | 0.738 → 0.567 (-0.171) | -0.350 |

The base lost on every seed of every candidate, and the **gentler the training, the worse**:
a frozen base is the worst. So the problem is the base's features themselves, not how fast
they are changed. G1 (the best on validation) is run once on the 6 fresh-test tracks, as
the rule says.

#### Third try, final result (2026-12-20): **FAIL**
G1 (1 warm epoch, base layers at 0.1x), all 10 training tracks, scored once on the 6
fresh-test tracks (1,782 pictures; guessing 0.345). Data: `docs/smartbase-results/gentle-final-G1.jsonl`.

| Training pictures | From zero (3 seeds) | From the universal base | Gain | Base won |
|---|---|---|---|---|
| 2,984 (all) | 0.800 | 0.527 | **-0.274** | 0 of 3 |
| 745 (a quarter) | 0.749 | 0.504 | **-0.245** | 0 of 3 |

The rule needed +0.03 at full data, or a quarter of the data within 0.01 of 0.800. Neither
holds, so the base stays unpublished and the app switch (B4) stays unbuilt.
Note: the sandbox machine restarted twice during the final. The run was finished one
(data size, seed) piece at a time with the same frozen settings and fixed seeds; the first
piece comes from the interrupted run.

**What we learned:** a base learned from our small game recordings hurts new games, and
the gentler we train on top of it, the worse it gets. Its features are worse than learning
from zero. Next attempts need a different kind of base (far more and more varied pictures,
or a self-supervised base), not a different training speed.
