# Claude Code handoff — AI Training Studio
Read docs/ai-training-studio.md, current repository instructions, pyproject.toml, existing CI, trainer, collector, models registry, sidecar and ModelHub. Check current master and open PRs. Goal: optional AI-assisted training plugin for authorized offline demonstrations and simulators; not a new repo or replacement trainer.
First implementation: P0/P1 only. Inspect actual data loading trust boundary and episode split, run baseline tests, implement safe fixture dataset inspector and validated deterministic plan proposal; add regression tests. No external model calls, downloads, GPU jobs or real gameplay required. Report evidence and small reviewable PR.
Then follow P2-P6 in order: provider-neutral advisor with mock tests, bounded local runner on synthetic CPU fixture, optional Optuna and independent held-out comparison, review-only ModelHub integration, existing native UI, optional read-only MCP. Reuse existing trainer and job manager. Keep legacy/manual mode working. No automatic activation or arbitrary shell from AI. Reject unauthorized cloud egress and unsafe data/checkpoints. Never enable prohibited multiplayer automation, input injection or anti-cheat evasion. Do not train from video-inferred exact actions without trustworthy labels. All actual game/simulator use must be permitted. No spending, publication, deployment or merge without owner approval.
Every handoff: mission/scope, baseline and candidate SHAs, source findings, exact commands and exit codes, test counts, dataset provenance and split, actual metrics vs unknowns, privacy/compatibility risks, failed/unrun checks, PR and next task. Documentation-only RFC; no implementation or runtime validation has occurred.

## AutoTeach extension
Read docs/autoteach-platform-bridge.md. Start with fixture capture/capability discovery, then PS5 Elgato GTA V Story Mode observation, official Remote Play alternative and Switch/Steam/PC profiles. Prove teacher-generated training on an authorized isolated simulator first. Console action learning requires verified permitted telemetry/interface. OllaBridge Local/Cloud vision and route policy must pass synthetic contract tests; offline student must work disconnected. No unapproved control, API calls or model downloads. Coordinate GamePilot PR #2 and gateway compatibility PRs; no duplicate adapters.

## Premium AutoTeach UI
Read docs/premium-autoteach-roadmap.md. Implement existing launcher tab and three-step wizard incrementally, M0/M1 fixture only first. Premium is feature label, not billing authorization. Use truthful capability gates, typed local jobs, bounded improvement, independent evaluation and offline export. GTA V capture before GTA VI PS5; Steam GTA VI waits for official availability. No unverified console control or online automation. Coordinate gateway and GamePilot PRs. Record actual test evidence.

## Implementation status — M0/M1 and simulator proof (2026-12-11, Claude Code)
Branch `claude/brave-tesla-anes7c` (contains PR #95's docs at b82cd21 plus the implementation). Evidence, commands, measured numbers and unrun checks: **docs/premium-autoteach-m0-m1-evidence.md**.

Done:
- M0 audit (findings F1-F6 in the evidence doc): legacy loader unpickles before validating; `random_split` over temporal windows leaks adjacent frames between train/val and windows cross recordings; `load_model` uses `torch.load(weights_only=False)`; MobileNetV3 BN momentum 0.01 collapses eval after short from-scratch runs; `pretrained=True` default downloads weights; ruff 0.17 default rules report 376 pre-existing findings. Legacy trainer/collector left unchanged (owner decision; see "Decisions needed").
- Plugin `src/bot_mmorpg/plugins/`: `platform_bridge` (capability records with "unknown is false", 7 connectors incl. PS5 Elgato, PS Remote Play window, Switch/Switch 2 dock, Steam/PC window, Steam Remote Play, research simulator; game profiles GTA V / GTA VI / custom / simulator; session policy; frame sources with health checks and single-owner device claim; CourierGrid simulator) and `ai_training` (typed plan + hash approval, effort presets with ceilings, pickle-free episode datasets + inspector + episode-level split, deterministic and gateway advisors behind an allowlist, OllaBridge Local/Cloud client with verified contract, trusted runner reusing `train_epoch`/`validate`/`get_model`, independent evaluation, bounded improvement, cancellation, wall-time/storage limits, rejection + lineage rollback, offline bundle with network-denied parity, ModelHub `testing` candidate registration, `/premium/*` sidecar routes, CLI).
- Launcher: "Premium · AutoTeach" tab (3-step wizard, plan review, approve, timeline, cancel, results, rollback) and Rust `premium_api` command with a method/path allowlist.

Not done / next missions (keep at most two active):
1. M2 hardening: run Balanced/Advanced evidence on owner hardware (GPU optional), add teacher-quality report and per-episode outcome table to the UI; consider Optuna only if the fixed LR variants plateau (not added: no new dependency without approval).
2. M4 capture: wire `UVCCaptureSource`/`WindowCaptureSource` into a preflight endpoint and a "record approved footage" flow for GTA V Story Mode on PS5 (Elgato) and Steam/PC; visual labels must be human-reviewed (`human_reviewed` provenance). Report actual card/OS/game revision.
3. M5 gateway: run `POST /premium/gateway/preflight` against a real OllaBridge Local with an owner-approved vision model; record route source, latency and image result. Cloud only with consent; spend stays $0 until approved.
4. M6/M7 GTA VI: PS5 visual-only first; Steam stays blocked until an official release is verified.

Decisions needed from the owner:
- Whether to change the legacy trainer to `allow_untrusted=False` + episode-level split (behavior change for existing users' datasets).
- Whether to add `httpx` to the `dev` extra so FastAPI route tests (existing `/jobs` tests and new `/premium` tests) run in CI instead of skipping.
- Whether to fix or pin ruff in CI (lint job currently reports pre-existing findings with ruff 0.17 defaults).

Ecosystem coordination (no changes pushed to other repos from this mission):
- GamePilot #2: reuse `platform_bridge.frame_source` (FrameSource, FrameHealth, `claim_device`) for read-only capture so the same capture card is never opened twice; GamePilot stays read-only.
- OllaBridge #54: client relies on `/v1/models` `source` for local-only proof and on 501 `unsupported_capability` for images (verified in source at 6a49b4f). Gap to raise: chat responses do not expose serving route/fallback, so per-request no-fallback cannot be proven client-side.
- OllaBridge Cloud #73: client maps 503 `provider_unavailable`, 400 alias errors and refuses model substitution; cloud requires consent, https and $0 budget. Needs: published vision model + tenant-scoped key for an approved synthetic test.
- Ecosystem #17 ("Ecosystem v4: repository intelligence, research and verified repair", ruslanmv/ecosystem, not attached to this session, not read): register this mission's evidence doc and the two-active-missions rule there; no changes made from this mission.

### Claude Code developer connector (2026-12-11)

`.mcp.json` registers `bot-mmorpg-dev` (`devtools/claude_connector/server.py`): tests, lint,
sidecar start/status/logs/errors, AutoTeach jobs/lineage/policy/plan/demo, ModelHub listing
and OllaBridge models/preflight/chat. Project guidance is in `CLAUDE.md`; slash commands in
`.claude/commands/`. Live OllaBridge Cloud results and two client fixes (User-Agent, route
aliases) are in `docs/premium-autoteach-m0-m1-evidence.md`.

Voice tools (SonicAgent, `ruslanmv/sonicagent`): `voice_status`, `voice_list`, `speak`,
`transcribe`, `voice_roundtrip` (speak → transcribe → word error rate). Configure with
`BOTMMO_SONIC_URL` and `BOTMMO_SONIC_API_KEY`. Tested against a fake loopback service; the
live Space is ready (Whisper Tiny, 54 voices) but rejected the key saved on 2026-12-11 with 401,
so no live round trip is claimed yet.

## Cross-app capture lock with GamePilot (2026-12-11)

`platform_bridge/capture_lock.py` implements `capture-ownership/1`, shared verbatim
with GamePilot (`gamepilot/guide/capture_lock.py`; keep the copies identical).
`claim_device("uvc:N", owner)` now also takes an OS lock on `uvc-N.lock` in
`%LOCALAPPDATA%\GameCaptureLocks` (or `~/.cache/gamecapture-locks`, override
`GAMECAPTURE_LOCK_DIR`) and writes an owner note, so BOT-MMORPG-AI and GamePilot
never open the same capture card at once; the error names the app that holds it.
Verified in both directions with the two real code bases (Linux `flock`; the
Windows `msvcrt` path is not run yet). GamePilot's Premium area reads
`GET /premium/status` and `GET /premium/jobs` (with the sidecar token) to show
AutoTeach status read-only; it never starts, cancels or activates anything.
Test: `tests/test_autoteach_platform.py::test_uvc_source_respects_another_apps_capture_lock`.


## Optional OllaBridge sign-in and CI on ultimate (2026-12-11)

- **Optional** "Sign in with OllaBridge" in the Premium tab (teacher step, shown
  only when the OllaBridge Cloud teacher is chosen). Nothing offline needs it:
  recording, training, the simulator teacher, evaluation and export work as
  before. Device-code flow (`/device/start`, approve on app.ollabridge.com,
  `/device/poll`), as in GamePilot; the key goes to `~/.config/botmmo/pair.json`
  (0600, the file the Claude Code connector reads) and never reaches the page.
  `BOTMMO_OLLABRIDGE_CLOUD_KEY`/`_URL` still win; the local route never uses it.
  Signed in, the teacher model is a picker of the account's models (free first,
  Free Fast pre-selected). Sidecar routes `GET/DELETE /premium/ollabridge/account`,
  `POST/GET /premium/ollabridge/signin`, `GET /premium/ollabridge/models`, added
  to the Rust `premium_route_allowed` allowlist (+ tests).
- Live: start and poll against app.ollabridge.com (pending), the account's
  models listed, and the Cloud teacher preflight passed with only the sign-in
  (route verified, image input confirmed). The approve step needs the owner's
  login, so the full UI loop ran against a local stand-in: signed in, models
  listed, sign out deleted the key file; 0 page errors.
- CI now runs on `ultimate`. Before enabling it, CI's checks were run locally
  with CI's versions: the plugin did not load on Python 3.9 (`str | None` in
  FastAPI signatures) and ruff 0.15 (uv.lock) flagged 3 E402; both fixed. The
  first run on GitHub passed everything except Python 3.9 on Ubuntu, because
  `ubuntu-latest` (26.04) has no 3.9: that job now runs on ubuntu-24.04. Owner
  decision: drop Python 3.9 (end of life) or keep it.

## Owner decisions (2026-12-11)

- **Legacy datasets and split: left as they are.** The recorder saves pickled
  `.npy` object arrays and the trainer unpickles them (the "secure" loader only
  warns for untrusted files); the trainer's `random_split` over overlapping
  windows leaks near-duplicate frames into validation. The owner trains only
  on recordings they made, so neither is changed. Do not change them without a
  new owner decision. (AutoTeach's own datasets already load with
  `allow_pickle=False` and split by episode.)
- **httpx: no change needed.** CI installs `.[dev,backend]`, which brings
  httpx, so the route tests run (only installer-only checks skip).
- **Python 3.9: kept.** Tested on ubuntu-24.04 because ubuntu-latest has no 3.9.
- CI on `ultimate` is green (run on 09ab4ae: all test jobs, lint, security,
  build).

## AI teacher labels (2026-12-11)

Owner-approved, simulator first. Plan field `label_source` ("genuine" default,
"teacher"); rules: visual_only, OllaBridge teacher, research_sim only.
`AutoTeachManager._teacher_label` labels training frames; `_train(...,
train_arrays=)` uses them; val/test stay genuine. UI: checkbox in the teacher
step plus "Training labels" in the review. Tests:
`tests/test_autoteach_teacher_labels.py` (fake teacher that reads the PNG).
Results in `docs/premium-autoteach-m0-m1-evidence.md`. Next (needs owner
decision): approved real recordings, which need a human-labeled test set to
score the student honestly.

## Settings -> Capture card (2026-12-11)

- New Settings tab: lists video devices by name without opening them
  (`platform_bridge/capture_devices.py`; DirectShow names via pygrabber on
  Windows, capture cards ranked first with GamePilot's ranking), **Test** opens
  the chosen device ~2 s through `UVCCaptureSource` (shared capture lock) and
  reports resolution, fps and a fix for black/busy/unopenable/slow, **Use this
  source** saves `<data>/premium/capture.json`. AutoTeach's capture-card sources
  show the saved card with "Change in Settings". The recorder still captures the
  screen (HDMI has no controller data to pair with frames).
- `UVCCaptureSource` now opens with DirectShow first on Windows (its numbers
  match the listed names), then Media Foundation.
- Routes `GET /premium/capture/devices|selected`, `POST /premium/capture/select|test`
  (Rust allowlist + tests). UI: `tauri-ui/js/capture-settings.js`.
- Diagrams: `tauri-ui/images/diagram-console-capture.svg` (also in the Settings
  help and both READMEs), `docs/images/diagram-autoteach.svg`.
- Browser check with a simulated device list (no card in the sandbox): Elgato
  pre-selected, test "Ready 1920x1080 59.8 fps", saved to the real sidecar,
  AutoTeach shows it; 0 page errors. Not tested with a real card.

## Label your own frames: AI labels on real recordings (2026-12-12)

Premium tab -> "🏷️ Label your own frames" (`tauri-ui/js/labeling.js`,
`plugins/ai_training/labeling.py`, routes `/premium/label/*`, allowlisted in
`premium_route_allowed`).

- **Collect:** one frame every 1/2/5 s for 2-20 min from the Settings capture card
  (else the screen), shrunk to <=256 px, saved as npz segments of 30 frames with
  no labels (`provenance=captured_frames`). Every 5th segment is reserved as
  `test`; the rest are `train`. Stops at the planned frame count, on Stop, or with
  a clear message after 15 empty reads (card unplugged or held by another app);
  frames already collected are kept.
- **Label:** the player labels only test-segment frames (keys 1-9, S skip,
  Backspace undo), spread across segments. Each label rewrites the episode
  atomically and updates its SHA-256 (`provenance=human_reviewed`). Ready at
  >=30 labels covering >=2 classes; the target is 50.
- **Train:** "Use in AutoTeach" sets `dataset_id` and `label_source=teacher`.
  `_run_visual_real` has the OllaBridge teacher label the train segments (a
  quarter of them become validation, also AI-labeled), trains the student and
  scores it **only on the player's labels**, against the majority baseline and
  the previous accepted model, through the unchanged gate. The plan schema
  refuses teacher labels outside the simulator without such a dataset.
- **Tests:** `tests/test_autoteach_labeling.py` (collector, test/train roles,
  label/undo/hash, empty-read stop, end-to-end run scored on human labels,
  blocked when too few labels, routes). Browser check with a simulated Elgato:
  collect -> 34 labels by keyboard -> undo -> "Use in AutoTeach", 0 page errors.
- **Not verified:** a real capture card or GTA frames, and AI label quality on
  real game scenes (only simulator scenes were measured).

## Test worlds, published models and the Premium page (2026-12-12)

- `devtools/sim_games/` (dev only, never shipped): MetaDrive (GTA-like driving) and
  Flare (MMORPG-like) record pictures with known truth; `train_from_sim.py` trains
  through the app's own AutoTeach runner (one model history per game in
  `.dev-data/sims/autoteach-<sim>`). Connector tools: `sim_catalog`, `sim_setup`, `sim_frames`.
- Results: Flare model 48/48 held-out screenshots (guessing 8/48, easy task);
  MetaDrive model 76/80 (guessing 42/80; first attempt rejected by the gate,
  passed after balancing classes). Free AI teacher: Flare 29/30, MetaDrive 21/30
  with a 12 m / 40 m gap rule. GamePilot answered 3/3 about a live MetaDrive window.
- Published (owner approved, public): huggingface.co/ruslanmv/autoteach-flare-screens
  (CC-BY-SA 3.0, as Flare's art) and huggingface.co/ruslanmv/autoteach-metadrive-traffic
  (Apache-2.0). Downloaded back and checked with `autoteach predict`.
- `docs/premium.html`: selling page in the same look as `docs/index.html` (untouched);
  it goes live at ruslanmv.com/BOT-MMORPG-AI/premium.html when `ultimate` is merged
  into `master`. Details live in `docs/test-worlds.md`. Games are linked to their
  official pages only; no game files are shared.
