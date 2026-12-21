# Next-generation model factory — AI Video Studio handoff

Date: 2026-12-14. Reviewed baseline: `cfa77247901b9547f6a2f45462c8f7476cd25834` on ultimate. This document is an implementation brief for existing BOT-MMORPG-AI Claude Code sessions, not evidence that new policies or integrations already exist. Preserve CLAUDE.md, all existing gates, the overnight queue and existing models.

See the [Factory + Lab operating plan](factory-and-lab.md) for the 100-game coverage report, approved queue continuity, experiment cards, matched comparisons and reserve intake.

## Mission and repository boundaries

Continue building the intelligence factory while the separate AI Video Studio session develops its media pipeline. The goal is genuine software adoption and education, not simply 100 classifier repositories.

- BOT-MMORPG-AI owns game discovery, installation, datasets, model training, optimization, evaluation, controller certification, desktop ModelHub/Play integration and raw evidence.
- [AI Video Studio](https://github.com/ruslanmv/ai-video-studio) owns script, essay-style Kokoro narration, AI YouTuber Michael, timeline/render/QA, editorial review and private publication preparation. Read its docs/GAME_MEDIA_FACTORY.md, docs/AI_YOUTUBER.md, docs/MASTER_DEVELOPMENT_INSTRUCTIONS.md and current handoff at a pinned revision.
- Hugging Face connects the two through immutable approved model revisions, evidence and versioned manifests. Use the existing approved registry and evidence dataset; the Studio private Space and media dataset are separate destinations, not model publication targets.
- ruslanmv.com and YouTube are downstream discovery and education surfaces. Preserve accurate authorship, credits, model links and installation instructions; no unauthorized website deployment or uploads.

Target 100 distinct eligible free games, at least 100 approved model packages and eventually three distinct main videos per certified game (silent gameplay, real-time hosted gameplay, reproducible tutorial). One game with multiple variants counts once. Perception-only models may have accurate tutorials and evidence but are not playable policies. Start with one genuine bounded gameplay package and then five flagship games before expanding toward 20, 50 and 100.

## Read and reconcile before work

Read CLAUDE.md, docs/claude-session-handoff.md, docs/overnight-plan.md, docs/free-games-ai-play-plan.md, docs/adding-a-free-game.md, docs/genre-base-models.md, docs/model-store.md and docs/which-model.md. Inspect current ultimate, your working branch, dirty files, active jobs and existing PRs. Use the connector project_map, environment_check, factory_status, factory_advise, factory_scores and factory_job. Check actual processes and persisted job state before assuming work stopped. Finish or safely resume the current authorized job before starting another heavy job; do not kill another session's jobs.

The reviewed repository reports 16 models and 16 evidence videos; only SuperTuxKart and FlightGear are recommended public models. The 776 passed / 4 skipped test result is historical, not a new run. Reconcile documentation, local bundles, published revisions and approved list. In particular older handoff text conflicts with later overnight notes on Luanti/Endless Sky; verify instead of treating either as authoritative. Widelands was in progress in the recorded handoff; check its current state. Do not duplicate training just because a sandbox was restarted.

## Prioritized execution queue

These G-batches supplement the overnight plan. Finish existing active authorized work first, then select the highest-priority unblocked batch; do not start all simultaneously. Continue the breadth lane when it does not delay a playable flagship.

| Batch | Deliverable | Acceptance evidence |
|---|---|---|
| G01 | Reconcile existing models and artifacts | Inventory of exact revisions, hashes, audience, evaluation, evidence and blockers; no inflated counts |
| G02 | SuperTuxKart flagship | Preserve kart detector; independent action policy, fresh tracks, real completed-lap outcomes vs baselines, trace and capture |
| G03 | FlightGear bounded pilot | Reproduce wing recovery; expand stable flight/heading only if tested; distinguish learned and classical control |
| G04 | Reusable offline adapter/events | Tested reset, observe, allowed actions, step, status, stop; action-source trace, monotonic events and recorder |
| G05 | Closed-loop research worlds | CarRacing, LunarLander, Crafter/Miniworld bounded tasks; actual outcomes vs baseline, reusable methods |
| G06 | Model Ready Exporter | Versioned schema, verified approved registry binding, source/eval/rights hashes, fixtures and Studio compatibility test |
| G07 | Desktop Play mode | Compatible model selection, first prediction, explicit offline connection, Stop/watchdog and allowlist tests |
| G08 | Luanti | Address weak classes; validate a small gathering/navigation task, then larger survival tasks only if supported |
| G09 | OpenTTD / Endless Sky | Probe authorized interface, implement bounded profitable route or navigation task, compare outcome baselines |
| G10 | Smart Base research | New method only; matched-data held-out comparison, reproducible gains before any promotion |
| G11 | Five-game portfolio | Distinct real capabilities, media-ready evidence, onboarding links and known limitations |
| G12 | Scale | 20, 50, 100 distinct eligible games only after quality, compute and demand review |

G04 and G06 can be developed in small independent CPU-light commits while a training job runs, provided resource limits and session boundaries are respected. Start with a schema/fixture and review with the Studio session early; do not wait for all controllers to exist. First produce one complete certified challenge with a reproducible manifest.

## G02 — SuperTuxKart autonomous racing (highest flagship priority)

Current published kart-close-ahead model was reported at 1283/1782 (72%) on six unseen tracks; many false positives are adjacent rather than ahead. Keep it as a perception model. Prior road-ahead and steering-copy attempts failed on unseen tracks (37% and 34% respectively). Do not relabel those models as drivers.

Use the existing stk_run.py, track recorder and approved game API (pystk2/pystk2-gymnasium). Verify actual interface/version and working tracks first. Collect timestamp-aligned observations, teacher controls, route/track identity, actions, outcomes and recovery examples. Ground truth and teacher state are allowed for data collection/evaluation only; disclose all inputs used by the deployed controller. Separate entire tracks/sessions into train, validation and final test. Preserve existing held-out tracks; choose an additional untouched final split if historical tests influenced design.

Compare simple baseline and teacher reference with a lightweight behavioral-cloning candidate; try temporal context, corrective imitation or reinforcement learning only when justified by validation failures. Prefer measured CPU-friendly models; do not pay for GPU or cloud APIs. Evaluate closed loop on unseen tracks, record lap completion, route progress, collisions, recovery, lap time and inference/tick latency. Record failed trials as well as successes. A proposed initial gate is at least five independent held-out episodes, a declared challenge completion threshold and improvement over a simple baseline, no unauthorized actions/interventions. Predeclare thresholds per task before final test; five episodes is a pilot, not statistical proof of general competence.

Keep student gameplay distinct from built-in game AI, teacher, scripted baseline and human demonstrations. If the driver fails, preserve the incumbent and report failure; publish only the actual perception capability.

## G03 — FlightGear bounded flight

Reuse fg_run.py and fg_pilot.py. The handoff reports 391/427 banking classifications and a limited recovery test (6/6 vs 2/6 hands-off). The model controls ailerons; elevator uses classical height hold. This is a hybrid wing-level recovery experiment, not full autonomous flight.

Reproduce with fresh scenarios, pinned simulator and aircraft. Compare hands-off and appropriate simple controller baselines on equivalent scenarios. Record recovery success, level-time share, time-to-level, altitude/heading deviation and interventions. Expand from recovery to stable flight and then heading/waypoint tasks only when separately tested. Clearly label classical versus learned controls. Do not infer full takeoff/landing or general navigation capability from recovery.

## G04/G05 — Shared control and evaluation

Keep the fast local controller independent of OllaBridge, voice synthesis, recording and uploads. Use the game's own authorized offline API; only use screen input on allowlisted local free games where explicitly permitted. Add a watchdog, action bounds, stale observation handling, cancellation, safe release of controls and offline verification. Do not touch commercial/public multiplayer games, anti-cheat, consoles or process memory.

Define a versioned adapter interface with reset(seed, challenge), observe(), allowed_actions(), step(action), status(), stop(), and evaluator-only truth. Do not send evaluator truth into a vision-only student. Record controller mode (policy/hybrid/teacher/baseline/human), exact model and controller revisions, actions, outcomes and timestamps. Use monotonic event/frame references; bounded nonblocking event ingress. Keep game sound and speech separate. No LLM output can silently control real-time inputs. The Studio owns commentary/TTS.

Use CarRacing (route progress), LunarLander (landing outcome), Crafter/Miniworld (bounded objective) as cheap research environments; test-world status remains dev. Compare against a meaningful baseline and report outcome metrics rather than only frame accuracy. A certified bounded task is not certification of an entire game.

## G06 — Model-ready exchange

Coordinate the schema with AI Video Studio before freezing v1. Its existing model intake is not yet a full model-ready importer; do not assume a proposed file triggers jobs or that it grants gameplay capability. Build an additive exporter under devtools, using existing store/admin, model manifest and evaluation code. Support a local dry-run/validate command and fixture tests; only owner-authorized external writes. Avoid copying weights or videos into Git.

Proposed model-ready.v1 fields:

- Stable event ID, creation time, schema version, source repository/commit, factory job ID.
- Game ID, title, version/build digest, official URL, license/asset/recording rights, offline interface.
- Approved model repo, exact HF revision, weights SHA-256, student manifest digest, registry revision and approved fingerprint/audience (dev or public).
- Model kind: perception, policy or hybrid. Task, architecture, input/preprocessing and label/action contract. Record limitations and actual runtime inputs.
- Training and validation provenance, separate final test session/track/seed IDs, evaluation metric definitions, scores, baseline, per-class results, evaluation report hash and immutable evidence references.
- Nullable control certification: controller revision/digest, challenge, evaluation conditions, baseline, outcomes, intervention count, timing and report hash. Perception-only must have no certification.
- Rights/credits and explicit approval status; provenance signature if supported by existing trusted signing mechanism. Never fabricate a signature.
- Optional actual gameplay/session/event/action trace references only if recorded and validated. Preserve provenance separately from media approval.

Proposed logical package (artifact references may point to pinned HF revisions instead of duplicate bytes):

    model-release/
      model.pth
      student_manifest.json
      model-ready.json
      evaluation.json
      benchmark.json
      training-history.json
      evidence.mp4
      controller-report.json   # only if certified
      gameplay.mp4             # only if genuine, rights-cleared
      game-events.jsonl       # if captured
      action-trace.jsonl      # if captured
      README.md
      credits.json
      SHA256SUMS

Reuse existing evidence_video step and admin publication requirement; evidence clips remain 30–60s of fresh predictions, not necessarily gameplay. For control sessions include source-of-action labels and actual outcomes; ensure same session/frame IDs across traces and video. Coordinate Studio game-event schema (monotonic timestamps, sequence, frame, source, kind and evidence reference) and actual versioned import path. Distinguish model approval from editorial/publication approval. Do not export credentials, raw private user data, arbitrary executable files or untrusted pickle.

Acceptance: serialize deterministic fixture; reject unapproved/changed revision or hash, traversal, missing rights, perception advertised as control and mismatched evidence. Show Studio consumer can read fixture and actual approved model package once authorized. A file alone does not mean cross-repository automation has been deployed.

## G07–G09 — Product and game expansion

Use existing ModelHub and preserve safe loading, testing status and explicit activation. Implement offline Play mode for certified eligible games only, with visible game/controller capability and Stop control. Test failure/release paths and onboarding from clean install to first prediction. No default automatic activation or unrelated input capture.

Luanti: 376/713 fresh classification, tree/sand weak; two prior retrains rejected. Audit labels and class balance, target new forest/desert validation worlds; compare against incumbent on identical independent data. Probe a small authorized resource-gathering/navigation challenge before survival. OpenTTD climate recognition (164/240) is not route planning; use approved AI scripting interface to test bounded route economics. Endless Sky screen classifier (104/108) is not a pilot; probe a permitted interface for bounded navigation/landing first. If unavailable, keep perception and report the blocker.

Keep Widelands, Freeciv (nonroot requirement), Red Eclipse/Xonotic, 0 A.D. and other current candidates in the existing backlog. Verify licenses, runtime, meaningful task and cost before adding. Do not spend repeated cycles on low-value labels or failed setups.

## G10 — Better models, not repeated failed experiments

Racing and universal Smart Base experiments lost all 12 reported comparisons on SuperTuxKart. Leave the feature off by default and do not publish those bases. Try a materially different approach only: licensed pretrained visual encoders, domain randomization, broader representation learning, frozen/lower-rate backbones or better temporal features. Compare against MobileNetV3 from scratch under matched budgets, multiple seeds and independent final test data. Follow the existing Smart Base gate (+0.03 fresh macro-F1 or equivalent performance with half data, no large regression, at least three seeds). Use validation for tuning, do not repeatedly select on final test. Keep failed attempts and existing approved models unchanged.

For perception models maintain existing AutoTeach gate and fresh macro-F1 >= majority baseline +0.10, and beat incumbent when optimizing on the same independent data. Add gameplay metrics as a separate gate; never substitute accuracy for game outcomes. Preserve default MobileNetV3; compare larger models only when CPU latency, memory and validation gains justify them.

Extend factory_advise additively with a separate flagship/playability ranking; retain current make/optimize/measure semantics. Proposed weights (planning judgment, not measured demand): control feasibility/outcomes 30%, generalization 20%, user/learning value 20%, visual potential 15%, compute efficiency 10%, reusability 5%. Rights, offline safety and integrity are hard gates. Prioritize a verified playable challenge above a new low-value classifier. Reuse factory_status, factory_scores, factory_start and factory_job; do not call nonexistent new tools as if implemented.

## Session operating contract

- Work from ultimate on a dedicated branch and open PRs targeting ultimate; do not merge master/main, deploy or spend without owner approval. Do not overwrite another Claude session's files or branch.
- Free, legally eligible games only, offline. Existing commercial capture-only rules remain unchanged. No unauthorized farming, multiplayer automation or anti-cheat bypass.
- $0 paid API expenditure unless explicitly authorized; no quota/timeout loosening to make failed training pass. One heavy job per resource-constrained sandbox. Use existing dependency lock, cached artifacts and documented Xvfb/D-Bus setup.
- Existing models stay intact on candidate rejection. New dev audience by default, public recommendation only by owner. Admin publish/approve only with explicit authorization and verified evidence; do not assume a prior permission applies to new models.
- Keep secrets out of Git, logs and tool results. Use existing safe weight/data loading and exact approved plan hash. Never weaken tests or quality gates.
- Run actual focused tests for each implementation change, then full suite/lint when feasible. Follow CLAUDE.md commands and Python 3.9 compatibility; record exact commands, counts and skipped tests.
- Update docs/claude-session-handoff.md, overnight queue, docs/which-model.md and Game Library when verified outcomes warrant it; keep historical log entries and never mark work complete from a mock.
- End each session with batch, model/revision, actual data split and metrics, gameplay capability, evidence/hash references, test results, approval state, commit/PR, blockers, next reproducible command. If blocked by hardware, credentials or rights, continue an independent eligible task; no invented completion.

## First session commands and tasks

Use the existing connector: project_map → environment_check → factory_status → factory_advise → factory_scores; inspect running job IDs with factory_job. Do not start a second job while a heavy job runs. From a trusted checkout inspect git status and latest ultimate, preserve local changes, branch according to CLAUDE.md. Use existing focused tests and `.venv/bin/python -m pytest tests -q`; lint with pinned ruff as documented.

1. Reconcile G01 against actual approved registry, factory scoreboard and evidence. Record current job and resource state.
2. Resume the active authorized job if any. Select G02 closed-loop STK feasibility and a fresh evaluation plan; use G03 as the bounded fallback if STK is blocked.
3. In an independent small development commit, define G06 schema fixture and coordinate with Studio, using existing actual interfaces, not imaginary automation.
4. Implement and measure the first unblocked task. Record results including failures. Do not delay the first certified challenge until all 100 models exist.

## Reusable continuation prompt

> Continue BOT-MMORPG-AI development from CLAUDE.md and docs/claude-session-handoff.md. Read docs/next-generation-model-factory.md. Inspect actual active jobs and finish or safely resume authorized work before starting another heavy task. Prioritize SuperTuxKart playable racing, FlightGear bounded control, reusable offline adapters and the Model Ready Exporter. Keep generating useful new models when resources permit. Preserve incumbent models, existing gates and the overnight queue. Use verified held-out outcomes, real evidence and scoped approvals. Coordinate with AI Video Studio via pinned artifacts and a tested schema, not shared conversation context. Work on a branch from ultimate; open PRs into ultimate, never merge master. Run tests and update handoff with actual results and the next task. Continue independent unblocked work, not another design-only session.
