# AutoTeach Lite implementation and Claude Code handoff

Base: ultimate at 9bbec018. Scope: training memory and offline temporal inference.
No plan, model key, checkpoint, label, activation or promotion changes.

## What changed

- AutoTeach runner keeps the collected frame arrays in their original dtype for training, BatchNorm recalibration and validation. DataLoader stacks samples before converting and dividing by 255. This preserves the source and shuffled order. The existing eager helper remains a reference.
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
