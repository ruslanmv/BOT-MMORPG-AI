# Premium AutoTeach — M0/M1 implementation evidence

Date: 2026-12-11. Branch `claude/brave-tesla-anes7c`. Baseline `master` = `1bbe2aae4adff2ed8c7966f7c3f591b39f4ae47b`; PR #95 head (docs only) = `b82cd2176bb4c7700fe6556feb84b07ca0db41cd`, merged into this branch before the implementation.

Environment for every number below: Linux container, 4 vCPU, **no GPU**, Python 3.11.18, torch 2.15.0 (CPU execution), torchvision 0.29.2, numpy 1.26.4, FastAPI 0.167.0, Node 22, headless Chromium (Playwright). No console, capture card, OllaBridge instance or paid API was used. All plugin runs below had outbound sockets denied in-process (`export.deny_network`).

## 1. M0 audit — findings

| ID | Finding | Where | Action in this branch |
|---|---|---|---|
| F1 | Legacy training data is unpickled **before** structure validation: `GameplayDataset` calls `load_training_data_secure(..., allow_untrusted=True)`, which runs `np.load(allow_pickle=True)` | `src/bot_mmorpg/scripts/train_model.py`, `utils/secure_loader.py` | Plugin uses `.npz` shards loaded with `allow_pickle=False` only; test proves an object-array shard is rejected even with a matching hash. Legacy path unchanged (owner decision). |
| F2 | `random_split` over temporal windows from all files concatenated: adjacent near-identical frames fall in both train and val; windows can span two recordings | `train_model.py` `main()` | Plugin splits whole episodes (deterministic, seeded) before building samples; samples never cross episodes. Legacy unchanged. |
| F3 | `load_model` uses `torch.load(weights_only=False)` | `models_pytorch.py` | Plugin bundles load with `weights_only=True` and a sha256 check. Legacy unchanged. |
| F4 | MobileNetV3 BatchNorm momentum is 0.01 (torchvision); after short from-scratch training eval-mode predictions collapse. Measured: 88.7% train-mode vs 25.0% eval-mode accuracy on the same 601 frames | `models_pytorch.MobileNetV3Model` | Plugin re-estimates BN statistics after each epoch (`runner.recalibrate_batchnorm`); measured eval accuracy 98.3% on the same frames afterwards. |
| F5 | `get_model(..., pretrained=True)` default downloads ImageNet weights | `models_pytorch.get_model` | Plugin always passes `pretrained=False` (no downloads). |
| F6 | `ruff check src/ tests/` with ruff 0.17.7 (CI installs "latest") reports 376 findings at baseline | CI lint job | Not changed. New plugin files and tests are ruff-clean and ruff-formatted. |
| F7 | Generic `/jobs` sidecar route accepts arbitrary argv from an authenticated caller | `modelhub/jobs/routes.py` | Not used by Premium. `/premium/*` accepts only typed plans; Rust `premium_api` allowlists method+path. |

## 2. Baseline tests (before any code change)

```
uv venv -p 3.11 .venv && uv pip install -e ".[dev,backend]" && uv pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
PYTHONPATH=$PWD .venv/bin/python -m pytest tests/ -q          # at b82cd21
=> 610 passed, 3 skipped (Windows-only / installed-bundle checks), exit 0, 116 s
```

## 3. What was implemented

- `src/bot_mmorpg/plugins/platform_bridge/`: `capabilities.py` (verified/declared/unknown/unavailable; privileged capabilities need *verified*; console control can never be granted), `platform_profiles.py` (PS5 Elgato HDMI, PS5 official Remote Play window, Switch and Switch 2 dock HDMI, Steam/PC window, Steam Remote Play window, research simulator; GTA V Story Mode, GTA VI (PS5 only; Steam blocked pending verified release), custom, CourierGrid), `session_policy.py`, `frame_source.py` (UVC/OBS-virtual-camera and window sources, health checks for black/frozen/resolution change/disconnect, process-wide single-owner device claim), `simulator.py` (CourierGrid: original, in-process, deterministic, bounded).
- `src/bot_mmorpg/plugins/ai_training/`: `schemas.py` (plan, effort presets, ceilings, $0 spending cap, hash approval, job state machine), `dataset.py`, `advisor.py` (deterministic + gateway advisor through an allowlist), `gateway.py` (OllaBridge Local/Cloud), `runner.py`, `evaluation.py`, `export.py`, `api.py` (`/premium/*`), `cli.py`.
- Sidecar: `modelhub/tauri.py` mounts `/premium/*` with the same soft-fail pattern as `/jobs`; the manager is created lazily on first use (nothing is written at startup).
- Launcher: `tauri-ui/js/premium.js`, `tauri-ui/styles/premium.css`, Premium nav button + tab in `index.html`, title/hook in `main.js`, Rust `premium_api` command with `premium_route_allowed` allowlist + unit tests in `src-tauri/src/main.rs`.
- Existing Teach / Train Brain / ModelHub / Run flows are untouched; the full existing suite still passes (section 6).

Pipeline: `queued → preflight → collecting → training → evaluating → [improving → collecting → training → evaluating]* → exporting → review_ready`, or `rejected` (gate failed, previous model kept), `failed`, `cancelled`, `blocked`. Training calls the existing `train_model.train_epoch` / `train_model.validate` with the legacy `BCEWithLogitsLoss` and `models_pytorch.get_model`. Candidates are written in ModelHub's `trained_models/<game>/<model_id>/` layout with `metadata.json` status `testing`; `active_model.json` is never touched.

## 4. OllaBridge contract (verified in source, exercised with a fake transport only)

- ollabridge `6a49b4f` `src/ollabridge/api/main.py`: `GET /v1/models` entries carry `source` (`ollama | homepilot | relay | direct_endpoint | open_webui | byok:<name>`); `POST /v1/chat/completions` returns 501 `unsupported_capability` / `messages.content.image_url` when the route cannot carry images.
- ollabridge-cloud `4c7e6af` `gateway/routes/v1_chat.py`: 503 `provider_unavailable` instead of invented text; 400 on alias errors.
- Client policy: local-only requires loopback **and** `source == "ollama"`; proxies bypassed; synthetic red PNG probe must be read back as red; served `model` must equal requested; request budget; cloud needs consent + https; no secrets or image bytes in the audit log. **No live gateway call was made.**

## 5. Runs (actual output)

All runs: `python -m bot_mmorpg.plugins.ai_training.cli demo ...` (network denied), CPU only.

| Run | Plan | Result | Held-out evidence |
|---|---|---|---|
| Visual fixture (M1 vertical slice) | scene recognition, Quick, 6 epochs | `review_ready`, ~10 s | macro-F1 **0.520** vs majority baseline 0.134 on 96 frames / 8 test episodes (split 34/8/8 episodes). Bundle reload parity with network denied: max abs diff 0.0. |
| Simulator Quick v1 | 60 teacher episodes, 4 epochs, 1 improvement round | **`rejected`** (gate), 36 s | student 0.175 (7/40) vs random 0.100 (4/40) on test seeds 900000–900039: below the +0.10 margin, nothing registered. Led to resizing the presets. |
| Simulator Quick v2 | 150 teacher episodes, 6 epochs, 1 improvement round | `review_ready`, 177 s (CPU shared with a concurrent run) | val success 0.10 → **0.325** after the on-policy round; test (once, teacher disconnected): student **0.325 (13/40)** vs random 0.100 (4/40), mean steps 17.9 vs 23.1; frame-level macro-F1 0.509 on 325 frames / 34 test episodes; network-denied rollout of the reloaded bundle 4/10. |
| Simulator Balanced | 300 teacher episodes, 6 epochs, ≤2 improvement rounds | `review_ready` (two runs, section 5.1) | held-out success **0.825–0.90** vs random 0.10 |
| UI end-to-end | Playwright drives the real `index.html` → live sidecar | `review_ready`, 3 min, 0 page errors | Same plan as the visual CLI run gave the identical 0.5197 macro-F1 (deterministic). It was accepted as a new version because the gate then only required "not worse"; the gate now requires strict improvement over the previous accepted model. |

Exploratory feasibility script (scratch, not the plugin): mobilenet_v3 + teacher demonstrations + two on-policy rounds reached 0.43 → 0.75 → 0.85 held-out success in 166 s, which motivated the improvement-round design.

### 5.1 Simulator Balanced

Both runs: CPU alone, network denied, test seeds 900000–900039 (disjoint from teacher 0–99 999, improvement 100 000–199 999 and validation 500 000–599 999 ranges); the student plays alone with the teacher disconnected.

| | v1 (same data root as Quick v2) | v2 (fresh root, after the split-stability fix) |
|---|---|---|
| Job | `job_0397f8c32971`, 290 s | `job_3c714799380a`, 269 s |
| Validation success by round (0 / 1 / 2) | 0.45 / 0.60 / 0.80 | 0.525 / 0.625 / 0.70 |
| Training frames by round | 1111 / 2831 / 3955 | 1070 / 2751 / 3758 |
| **Held-out test success (student alone)** | **0.90 (36/40)**, mean 6.3 steps | **0.825 (33/40)**, mean 7.7 steps |
| Random baseline, same seeds | 0.10 (4/40), mean 23.1 steps | 0.10 (4/40) |
| Previous accepted (lineage) | Quick v2 model: 0.325 (13/40) | none |
| Frame-level test (secondary) | macro-F1 0.863 on 775 frames (see note) | macro-F1 0.891 on 788 frames / 84 episodes |
| Gate | accepted | accepted |
| Offline check | parity max abs diff 0.0; reloaded bundle with network denied 8/10 | parity 0.0; reloaded bundle with network denied 8/10 |
| Weights sha256 | `55e4367f…7c4c0` | `9a3cb40e…b6923` |

Note on v1's frame-level number: before the fix, the episode split was rank-based over the growing dataset, so an episode trained on in round 0 could fall in a later test split. That affects only the secondary frame-level metric; the primary rollout metric uses disjoint seed ranges. `split_episodes` now assigns each episode from its own hash, so adding episodes never moves existing ones (regression test `test_split_is_stable_when_episodes_are_added`). v2 was run after the fix.

After these runs two stopping rules were tightened (tests cover both): a new version must strictly beat the previous accepted model, and improvement rounds stop at the first round that doesn't raise validation success. Rounds were monotonic in both Balanced runs, so neither rule would have changed their outcome.

## 6. Test evidence after the change

```
PYTHONPATH=$PWD .venv/bin/python -m pytest tests/ -q        # final tree, Python 3.11, httpx installed locally
=> 681 passed, 3 skipped (the same 3 as baseline), exit 0, 131 s
```

New tests: 71 (`test_autoteach_platform.py` 17, `test_autoteach_contracts.py` 29, `test_autoteach_runner.py` 13, `test_autoteach_api.py` 7, `test_autoteach_ui.py` 5). Highlights:

- HDMI connectors never grant telemetry or control; no connector grants console control; declared privileged capabilities are not enough; GTA VI on Steam blocked; online/multiplayer and console control denied for every game/platform; simulator teacher only after the preflight probe.
- Frame health catches black, frozen, resolution-change and disconnect; a UVC device can't be opened by two owners; BGR→RGB; the simulator is deterministic and bounded, and the planner teacher solves 50/50 seeds.
- Plan validation (ceilings, NaN, unknown fields/argv, path characters, $0 spend, cloud consent); the hash changes on any edit and survives a JS JSON round trip (regression found by the Playwright run).
- Pickle/object shards and tampered shards rejected; ids/paths/symlinks contained; episode split disjoint, deterministic and stable as episodes are added.
- Gateway: local-only refuses relay/BYOK/Open WebUI/direct sources; 501/503/substitution/budget/consent/https/credential-in-URL; no secrets or image bytes in the audit; advisor output allowlisted and clamped, including a prompt-injection case.
- Runner: offline end-to-end with the network denied; `active_model.json` untouched; candidate `testing`; `weights_only=True` load; approval hash required; idempotent start; Busy; cancel mid-run (no registration, worker thread gone); wall-time failure; gate rejection keeps the previous model; previous-model comparison + rollback; human demonstration blocked for HDMI; gateway teacher blocked without a gateway; interrupted jobs marked failed on restart; teacher→student loop with improvement round; BN recalibration; tampered bundle rejected.
- API: auth, catalog, plan→hash→start (409 on mismatch/edit, 422 on argv), blocked selection explains why, rollback 409 without history, gateway egress/consent refusals, and the real sidecar app mounts `/premium/*` lazily while `/jobs` keeps working.

Other checks:

- `ruff check` and `ruff format --check` (0.17.7) on all new Python files: clean.
- `rustc --edition 2021 --test` on the extracted `premium_route_allowed` + tests: 2 passed.
- Python 3.9.25: plugin modules import and `propose_plan` works (numpy only).
- Playwright UI e2e (`scripts/premium_ui_e2e.js`) against a live sidecar: wizard → plan → approve → timeline → `review_ready`, no page errors; GTA VI on Steam/PC shown disabled. Screenshots: `docs/images/premium-autoteach/`.

![Step 1 (PS5 + GTA V capabilities)](images/premium-autoteach/ps5-gta5-capabilities.png)
![Step 3 review](images/premium-autoteach/step3-review.png)
![Result](images/premium-autoteach/result.png)

## 7. Not run / limitations (truthful list)

- Full Tauri crate build and `cargo test`: not possible here (no WebKitGTK). The allowlist functions and their two tests were compiled and run standalone with `rustc --test` (2 passed). Windows build/installer not run.
- No real hardware: no Elgato, PS5, Switch/Switch 2, Steam game, OBS. `UVCCaptureSource` is tested only with a fake OpenCV capture.
- No live OllaBridge Local/Cloud call; no paid API; no model downloads.
- Python 3.9: modules import and plan creation checked (`py39 import+plan OK`); full suite only on 3.11. CI was not triggered (it runs on pushes to main/master/develop and on PRs; no PR was opened).
- FastAPI route tests need `httpx`, which is not in the `dev` extra; they were run locally with `httpx` installed and skip in CI like the existing `/jobs` route tests.
- Optuna/MLflow not added (no new dependency without approval). Improvement is bounded on-policy rounds (simulator) or fixed learning-rate variants (visual), selected on validation only.
- Simulator success rates are research-simulator results only. They do not transfer to GTA V, GTA VI or any console title, and nothing here automates a real game.
- The first Balanced attempt was stopped by the 30-minute session limit while sharing the CPU; its persisted job record is marked `failed (interrupted)` on the next start, by design.

## Live OllaBridge Cloud check (2026-12-11)

The owner paired a device to their OllaBridge Cloud account (`https://app.ollabridge.com`,
device `dev_hSi9Q2hh1Sdw`, label "BOT-MMORPG-AI dev (Claude Code)"). The device token is
stored outside the repository (`~/.config/botmmo/pair.json`, mode 600) and was never
printed or committed. Only free routes were exercised, plus `homepilot-vision`, whose
paid rungs are used only if the account's policy authorises paid fallback.

**Listed routes (`GET /v1/models`, 9):** `homepilot-auto`, `homepilot-vision`, `free-best`,
`free-fast`, `qwen2.5:1.5b`, `free-flex`, `free-reasoning`, `cheap-reasoning`, `grok-best`.
All are `x_kind: route`, `x_source: route_alias`, status healthy. `homepilot-auto`,
`cheap-reasoning` and `grok-best` were not called (they may use paid providers).

**Two client bugs found only by the live call, both fixed with regression tests:**

1. Every request returned **403 "error code: 1010"**: the gateway's Cloudflare edge rejects
   Python's default `Python-urllib/x.y` User-Agent. The client now sends
   `bot-mmorpg-ai-autoteach/0.1`, and 403 maps to a `forbidden` error.
2. After that, every call was refused as **`model_substituted`**: Cloud route aliases answer
   with the upstream model (`free-best` → `openai/gpt-oss-120b`). The client now learns from
   `/v1/models` whether the id is a route alias; for an alias the served model is accepted and
   recorded (`served_model` in the preflight and the audit). A concrete model, or an id not
   yet looked up, stays strict.

**Results (through the app's own `OllaBridgeClient`):**

| Route | Text (2+3 → JSON) | Served by | Vision preflight (red image) | Served by |
|---|---|---|---|---|
| free-fast | ok, 0.6 s | openai/gpt-oss-20b | **verified**, 1.3 s | gemini-2.5-flash |
| free-best | ok, 1.8 s | openai/gpt-oss-120b | **verified**, 1.5 s | gemini-2.5-flash |
| free-flex | ok, 1.9 s | nvidia/nemotron-3.5-lightning:free | not run | |
| free-reasoning | ok, 0.8 s | openai/gpt-oss-120b | not run | |
| qwen2.5:1.5b | ok, 0.8 s | openai/gpt-oss-120b (legacy name, not Qwen) | not run | |
| homepilot-vision | not run | | **verified**, 1.3 s | gemini-2.5-flash |

The gateway routes by capability: text and image requests to the same alias reach different
upstreams. A verified image probe therefore says the *route* handled an image at that moment,
not that every later request will reach the same model.

**Can a Cloud route act as the courier teacher?** Exploratory, 20 held-out simulator frames
(seeds 700000+, upscaled ×4), asking for the shortest-path move:

| Route | Agreed with the planner | Errors | Random baseline |
|---|---|---|---|
| free-best | 9/20 | 3 (503 provider_unavailable) | 4/20 |
| homepilot-vision | 4/20 | 8 (503 provider_unavailable) | 4/20 |

Better than chance on free-best, far below the in-simulator planner (100% by construction), and
the free tier began returning 503 after ~60 requests. Conclusion: keep the planner as the
simulator teacher; use Cloud routes for low-rate advice or labelling, with the request budget,
and treat 503 as normal back-pressure. Requests sent in total: about 100, all to free routes or
`homepilot-vision`.


## Vision models as teachers: what exists and what was measured (2026-12-11)

- **What the OllaBridge teacher does today:** in visual learning it runs the
  preflight (one synthetic image) and `gateway_advice` (bounded
  hyperparameter suggestions from dataset metadata, no frames). It does
  **not** label frames: every training label comes from the simulator state
  or the approved dataset. The roadmap's "teacher supplies semantic labels"
  (M5) is designed, not built.
- **Measured, live, free route** (`free-fast`, served by `gemini-2.5-flash`,
  after preflight): direction of the goal relative to the agent on 30
  CourierGrid frames (the visual-learning classes up/down/left/right, ground
  truth from simulator state): **27/30 correct (90%; chance ~25%)**, median
  1.7 s, 1 request failed (provider unavailable), errors: 2 x up -> left.
- Earlier, choosing the next *action* on simulator frames: free-best 9/20,
  homepilot-vision 4/20 (chance ~4/20). Vision models describe a scene well
  and choose actions poorly; the simulator planner stays the action teacher.
- These are simple synthetic frames; no claim about real game frames.

## AI teacher labels in visual learning: built and measured (2026-12-11)

`label_source: "teacher"` (plan field, omitted from the hash at its default):
the gateway vision model labels a bounded, seeded sample of the *training*
split; only answers naming a class are used; validation and the held-out test
keep genuine labels; per-frame audit in `runs/<job>/teacher_labels.json`
(label, served model); request budget, 5 consecutive failures (with growing
backoff) and cancellation stop it; too few labels -> blocked. Research
simulator only for now (genuine labels exist to score the teacher).

Live runs, real gate, same quick plan, research simulator:

| Training labels | Frames | Agreement with genuine | Held-out macro-F1 | Baseline | Gate |
|---|---|---|---|---|---|
| Genuine (simulator state) | 396 | 100 % | 0.47 | 0.14 | accepted |
| Fake teacher, perfect, same size (control) | 99 | 100 % | 0.35 | 0.14 | accepted |
| Fake teacher, 12 % wrong, same size (control) | 99 | 88 % | 0.29 | 0.14 | accepted |
| `free-fast` via OllaBridge Cloud, run 1 | 91 | 86.8 % | 0.27 | 0.14 | accepted |
| `free-fast` via OllaBridge Cloud, run 2 | 44 | 88.6 % (all gemini-2.5-flash) | 0.31 | 0.14 | accepted |

Most of the gap to genuine labels is fewer frames (0.47 -> 0.35 at equal label
quality); label noise costs the rest. Run 2 stopped early after 5 consecutive
free-tier failures; the backoff was added afterwards. Run 1's served models
included `openai/gpt-oss-20b`, most likely for the text-only advisor request;
per-frame tracking since then shows which model labeled each frame.
