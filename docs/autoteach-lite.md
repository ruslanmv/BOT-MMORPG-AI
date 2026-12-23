# AutoTeach Lite implementation and Claude Code handoff

Base: ultimate at 9bbec018. Scope: training memory and offline temporal inference.
No plan, model key, checkpoint, label, activation or promotion changes.

## What changed

- Opt in with `AutoTeachManager(private_root, compact_batches=True)` in an isolated Lab job. The default stays eager. The opt-in runner keeps the collected frame arrays in their original dtype for training, BatchNorm recalibration and validation. DataLoader stacks samples before converting and dividing by 255. This preserves the source and shuffled order. The existing eager helper remains a reference.
- At 9,000 RGB images of 480 × 270, the original uint8 array takes 3.26 GiB. Eager conversion adds 13.04 GiB. At batch 16 the new normalized tensor takes about 23.7 MiB per batch, plus the stacked bytes and any other live batches. These are storage calculations, not measured process peaks. Episode concatenation, teacher-selected copies and scoring still need RAM. This is not streaming from disk.
- EfficientNetWindow accepts single preprocessed CHW tensors. It keeps the last four embeddings by default, then reruns the same finite-window LSTM from zero state. One encoder call per new frame. No recurrent state carries over. This experimental helper is used only in the probe and tests. The regular forward path and state dict remain compatible.
- Use one stream per fixed eval model and episode. Reset on interruptions and recreate after changing weights, device, resolution or preprocessing. Do not mix streams. Never dispatch an action on a warm-up result.

## Reproduce and repair on this PR branch

Read AGENTS.md and CLAUDE.md. Use the existing environment with matching torch and torchvision. No downloaded weights, external services or game input required.

```bash
export PYTHONPATH=src
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
.venv/bin/python -m pytest -q tests/unit/test_autoteach_lite.py tests/test_autoteach_runner.py
.venv/bin/python devtools/benchmark_autoteach_lite.py --device cpu
.venv/bin/python -m pytest tests -q
uv run ruff check src/ tests/ devtools/benchmark_autoteach_lite.py
uv run ruff format --check src/ tests/ devtools/benchmark_autoteach_lite.py
```

On an available NVIDIA PC also run the probe with --device cuda. Record device, software versions, thread count and any failures. Treat missing dependencies or skipped tests as incomplete coverage.

Pass criteria: identical normalized tensors and labels including the final partial batch, source unmodified, one encoding per incoming frame in chronological order, correct warm-up and reset, and logit parity at atol 1e-6 and rtol 1e-5. Preserve cancellation, rejection, rollback, bundle safety and offline tests. If parity fails, compare preprocessing, eval mode, feature order, device and precision before changing code. Add a failing regression case, repair on this branch and rerun. Keep thresholds fixed. Do not merge or publish models.

## Evidence and limits

A local Python 3.12 CPU probe with torch 2.16.0+cpu, two threads, 32 synthetic 480 × 270 frames and a random 9,921,689-parameter model measured 28 post-warm-up windows. Median full-window latency was 210.49 ms and cached latency was 44.19 ms. Maximum absolute logit difference was zero. Random encoders can be insensitive to frames, so a separate ordered-feature test checks eviction. This single run excludes capture, transfers to the device and action decoding. It establishes no gameplay or GPU speedup.

## Next experiments, in order

1. Measure process peak RSS and wall time in separate baseline and candidate processes using identical recorded training splits, seeds and batches. Check validation scores and BatchNorm statistics. If raw storage dominates, implement bounded shard reading while retaining episode boundaries, integrity checks, label masks and deterministic sampling.
2. Before enabling cached inference, replay authorized held-out recordings through a trained checkpoint. Compare logits and decoded decisions, including near ties, resets and pauses. Report p50/p95 end-to-end latency over at least three repeats. Require identical decisions and lower p95. Keep the original path on failure.
3. AutoTeach currently selects CPU. Add optional device selection across training, recalibration, evaluation and export together. Test AMP and CUDA memory under game load. Preserve the CPU fallback and existing plan hashes.
4. Compare a scratch MobileNetV3-Small with a 576-to-128 projection and causal temporal convolution against single-frame and existing LSTM baselines. Cache only fixed eval encoders keyed by weights, preprocessing, split and episode. Invalidate after fine-tuning. The [Smart Base experiments](genre-base-models.md) found negative transfer, so keep scratch as the control. Benchmark optional distillation and calibrated INT8 separately, including teacher costs and offline bundle parity.

Use supervised learning only. Follow the [factory rules](next-generation-model-factory.md), freeze configurations before final evaluation, preserve the incumbent and report recognition separately from task completion.

## Mission for Claude Code: 100 runnable references and evolving genre bases

Follow [Factory + Lab](factory-and-lab.md) and [Smart Base](genre-base-models.md).
Use one reference per distinct eligible game. Record perception and controller evidence separately.
The branch snapshot at 32327e22 lists 23 packages (5 public, 18 dev) for 23 games and
82 eligible IDs. At least 18 additional eligible games are needed. Recompute each session.

    python -m devtools.intelligence_lab.report progress
    python -m devtools.intelligence_lab.report cards /path/to/jobs /path/to/private/cards
    PYTHONPATH=src python -m devtools.intelligence_lab.reference_check /path/to/bundle1 /path/to/bundle2

Run the last command in a separate process on trusted local copies of pinned classification
bundles. Use explicit bundle directories. Keep JSON reports private. Exit 1 means at least
one failure. The check uses the repository network guard, validates the local weights digest,
loads on CPU and checks output shape and finiteness for a blank RGB image. Multi-input
controllers need dedicated replay tests. A smoke pass says nothing about accuracy, rights,
Claude training origin or whether the local manifest matches an approved release.

For each game keep a private evidence record keyed by canonical game, task and weights digest.
Require all of the following before crediting a Claude Sandbox reference:

1. Link the original Claude Sandbox training job, code revision, environment lock, CPU/RAM,
   plan and split hashes, dataset fingerprint, seed, resource budget and training command.
   Mark missing provenance unknown. A later inference run cannot establish training origin.
2. Match the approved pinned revision, manifest and digest. Verify rights, audience, fresh
   held-out gate and prior incumbent comparison. Preserve all originals and closed tests.
3. Rebuild in a clean sandbox, run the offline check plus a real saved fixture with expected
   output and task tolerance. For controllers, require an approved simulator rollout against
   the task baseline. Store metrics, failure cases and reproduction instructions.
4. Count each eligible game once. Report missing evidence separately. Extra checkpoints,
   variants, bases and renamed copies earn no additional games.

### Evolution after each wave

Group recipes by Racing, Flying, RPG/MMORPG, Open World, Shooter and Universal.
Record the Smart Base reference separately from the prior game model and retain each
version's source-game list, training split fingerprints and immutable weights hash.
Start new games with the nearest recipe and a scratch control. Keep the target game out
of base training. Use only cleared training episodes from compatible source games.
Compare frozen and fine-tuned candidates with scratch on identical target subsets over
at least three seeds. Apply the existing G10 criterion (+0.03 fresh macro-F1 or equivalent
performance with half the data), family regression checks and all existing task gates.
Select on design data, freeze before the one final test and retain negative results.
Never reopen the closed kart trial or silently replace a published model. A failed
transfer keeps the previous base and the scratch recipe available. A successful one is
a new version for review. Record how many unseen games benefited and which regressed.

## Claude Code verification (2026-12-23, branch claude/brave-tesla-anes7c with #194 merged)

Environment: Python 3.11.18, torch 2.15.0, torchvision 0.29.2, 4 vCPU, `OMP_NUM_THREADS=MKL_NUM_THREADS=2`, no GPU.

- **Focused tests:** `tests/unit/test_autoteach_lite.py` + `tests/test_autoteach_runner.py`: 19 passed.
- **Probe:** `devtools/benchmark_autoteach_lite.py --device cpu`: 28 windows, max abs logit error 0.0, median
  full 282.4 ms vs cached 71.0 ms (random weights, this CPU).
- **Full suite:** first run 996 passed, 4 skipped, **1 failed**: `test_versioned_models_pytorch_carries_the_same_fix`.
  #194 changed `src/bot_mmorpg/scripts/models_pytorch.py` but not `versions/0.01/models_pytorch.py`, the copy the
  packaged app imports. **Fixed** by syncing the copy (the existing test is the regression test).
- **Lint:** ruff 0.15.0 check + format pass on `src/ tests/` and the new devtools files.
- **Matched peak RSS / wall time on real recordings** (`devtools/benchmark_autoteach_memory.py`; each mode in its own
  fresh process, same recordings, same seed 7, effort quick, through `train_from_sim.py --compact-batches`, which is
  opt-in and off by default):

  | Recording | Frames | Mode | Peak RSS | Wall | Held-out macro-F1 / accuracy |
  |---|---|---|---|---|---|
  | ViZDoom (160x120) | 3,472 | eager | 1,795 MiB | 180.8 s | 0.9199 / 0.9288 |
  | | | **compact** | **1,153 MiB (-36%)** | 172.5 s (-5%) | **0.9199 / 0.9288 (identical)** |
  | Luanti (224x126) | 3,416 | eager | 2,278 MiB | 260.9 s | 0.6337 / 0.7574 |
  | | | **compact** | **1,342 MiB (-41%)** | 234.9 s (-10%) | **0.6337 / 0.7574 (identical)** |

  Files: `docs/autoteach-lite-results/{vizdoom,luanti}.json`. Two recordings, one seed each; the saving grows with
  frame size, as the storage calculation predicts. Compact batches stay opt-in.
- **Not done here (honest):** CUDA parity (no GPU in this sandbox) and cached-inference replay through a *trained*
  EfficientNet-LSTM checkpoint (no such checkpoint exists among the approved models; all are single-frame
  MobileNetV3 classifiers or the Kart Pilot). Both stay open before any live use of `EfficientNetWindow`.

## Reference audit (2026-12-23)

`devtools/intelligence_lab/reference_audit.py` on every approved model, downloaded at its pinned revision
(public summary: `docs/autoteach-lite-results/reference-audit-2026-12-23.json`):

- **27 packages, 27 pass** the offline check (classifiers via `reference_check`; the two-input Kart Pilot via its own
  controller check). All weights match the approved digests.
- **23 distinct games**; **4 runnable** (the AI plays, play package PASS): CarRacing, FlightGear, Miniworld,
  SuperTuxKart. 5 games have public models. **Toward the 100 runnable references: 4.**
- **Gaps found:** 26 of 27 manifests say `game_id: custom` (the game is known only from the catalog), and none record
  the training job, code revision, environment or resources. From now on `train_from_sim.py` writes a
  `training-provenance.v1` record (game, recordings fingerprint, seed, code revision, software, CPU/RAM, wall time,
  peak RSS, $0) to `<data-root>/premium/provenance/`. Older models keep "unknown"; nothing is back-filled by guessing.
