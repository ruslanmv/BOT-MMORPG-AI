# AutoTeach Lite for offline training and replay

This builds on [PR #194](https://github.com/ruslanmv/BOT-MMORPG-AI/pull/194).
See [assistant setup](ai-assistants.md) for ChatGPT, Codex and Claude Code.
Plan hashes, model keys, checkpoint layout, metric thresholds and live control
stay unchanged.

## Training and scoring

Use `AutoTeachManager(private_root, compact_batches=True)` in an isolated Lab job.
The default stays eager. Compact mode shares the original uint8 frame arrays and
normalizes only the stacked batches during training, BatchNorm recalibration
and validation. Training still holds raw splits and any teacher-selected copies
in memory. For 9,000 RGB images at 480 × 270, the raw array occupies 3.26 GiB.
Eager conversion adds 13.04 GiB. One normalized batch of 16 takes 23.7 MiB.

For episode-based classification, one scoring pass now supplies the candidate,
the previous model, the majority baseline labels and the first 16 export samples.
Compact scoring decodes one verified shard at a time and fills 64-frame batches
in the original order, including across shard boundaries. Each prediction uses
a single frame. Labels and predictions remain in memory for whole-split macro-F1.
Dataset inspection still runs separately. Human-labeled recordings retain their
dedicated test segments. If the previous accepted bundle cannot load, the job
blocks and leaves the previous model in place.

## Temporal replay

`EfficientNetWindow(model.eval())` takes one preprocessed RGB CHW tensor per
step. It returns `None` until the window fills. It encodes each frame once and
runs the LSTM from zero state over the latest embeddings, four by default.

For CPU recordings with repeated frames try
`EfficientNetWindow(model.eval(), reuse_identical=True)`. The stream compares
the current tensor with a private copy of the preceding one. An exact match
reuses its embedding. The window advances and the LSTM still runs because
older context may change the result. A one-pixel change requires a new encoding.
The copy and comparison add overhead when every frame differs.

Keep one stream per fixed model and episode. Reset on interruptions. Recreate
after changing weights, device, precision, resolution or preprocessing. This
helper is for offline use only. Never dispatch an action during warm-up.

## Reproduce

Use the project Python environment with matching torch and torchvision.
No downloaded weights, external services or game input are required. The RSS
probe uses Linux or macOS and starts each loader in a fresh process.

```bash
export PYTHONPATH=src
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
.venv/bin/python -m pytest -q tests/unit/test_autoteach_lite.py tests/test_autoteach_runner.py
.venv/bin/python devtools/benchmark_autoteach_batches.py --frames 513 --batch-size 16
for copies in 1 2; do
  for run in 1 2 3; do
    .venv/bin/python devtools/benchmark_autoteach_lite.py --device cpu --frames 32 --repeat-run "$copies"
  done
done
.venv/bin/python -m pytest tests -q
.venv/bin/ruff check src/ tests/ devtools/benchmark_autoteach*.py
.venv/bin/ruff format --check src/ tests/ devtools/benchmark_autoteach*.py
```

Require identical normalized tensors and labels, including the final partial
batch. Check that the source stays unchanged, feature order and reset are
correct, logits are finite and close at atol 1e-6 and rtol 1e-5, and all
sigmoid decisions agree at 0.5. Even a small difference can flip a decision
near the threshold. On an NVIDIA machine use `--device cuda` to compare full and
cached replay. Repeat detection is CPU only.

## Measurements and limits

Linux, Python 3.11.18, torch 2.10.0+cpu, torchvision 0.25.0+cpu, two threads.
One matched loader run used 513 synthetic RGB frames at 480 × 270 with a
seeded shuffle, batch size 16 and a final single item. Peak process RSS fell
from 1,259.4 to 539.9 MiB (57%). Loader construction, iteration and hashing
took 1.90 and 0.73 seconds respectively. The frame and label digests matched.
This excludes model training. The separate CourierGrid regression checks
epoch metrics, held-out scores, selected weights and BatchNorm buffers.

The table reports the median of three runs for each statistic in milliseconds.
Each run used a random 9,921,689-parameter model, 32 synthetic 480 × 270 frames
and 28 timed windows after warm-up.

| Input | Path | Mean | Median | p95 |
|---|---|---:|---:|---:|
| All different | Full window | 345.24 | 335.42 | 426.76 |
| All different | Cached | 70.17 | 65.83 | 81.19 |
| All different | Cached with repeat detection | 71.69 | 67.77 | 98.01 |
| Consecutive pairs | Full window | 354.75 | 334.42 | 452.45 |
| Consecutive pairs | Cached | 68.37 | 66.09 | 88.51 |
| Consecutive pairs | Cached with repeat detection | 40.43 | 35.69 | 77.27 |

Maximum absolute logit difference was zero and all decoded decisions matched.
Random weights can be insensitive to input, so separate tests verify feature
order, mutable capture buffers, threshold crossings and reset. Timings exclude
capture, input assembly, device transfer and action decoding. Trained checkpoint
accuracy, end-to-end gameplay latency and GPU performance remain unverified.

## Next experiments, in order

1. Measure process peak RSS and wall time in separate baseline and candidate processes using identical recorded training splits, seeds and batches. Check validation scores and BatchNorm statistics. If raw storage dominates, implement bounded shard reading while retaining episode boundaries, integrity checks, label masks and deterministic sampling.
2. Before enabling cached inference, replay authorized held-out recordings through a trained checkpoint. Compare logits and decoded decisions, including near ties, resets and pauses. Report p50/p95 end-to-end latency over at least three repeats. Require identical decisions and lower p95. Keep the original path on failure.
3. AutoTeach currently selects CPU. Add optional device selection across training, recalibration, evaluation and export together. Test AMP and CUDA memory under game load. Preserve the CPU fallback and existing plan hashes.
4. Compare a scratch MobileNetV3-Small with a 576-to-128 projection and causal temporal convolution against single-frame and existing LSTM baselines. Cache only fixed eval encoders keyed by weights, preprocessing, split and episode. Invalidate after fine-tuning. The [Smart Base experiments](genre-base-models.md) found negative transfer, so keep scratch as the control. Benchmark optional distillation and calibrated INT8 separately, including teacher costs and offline bundle parity.

Use supervised learning only. Follow the [factory rules](next-generation-model-factory.md), freeze configurations before final evaluation, preserve the incumbent and report recognition separately from task completion.

## Working toward 100 runnable references and evolving genre bases

Follow [Factory + Lab](factory-and-lab.md) and [Smart Base](genre-base-models.md).
Use one reference per distinct eligible game. Record perception and controller evidence separately.
The branch snapshot at a3621f9f lists 23 packages (5 public, 18 dev) for 23 games and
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
