# Finish 100 games while improving the next model

## Decision and scope

Keep the existing Factory running on approved work. Give the Lab spare capacity to test one change at a time. Every wave should leave the next operator with more verified packages, a reproducible result and a specific decision to repeat, reject or investigate. A failed trial is useful evidence. It earns no release credit.

This change ships two opt-in local reports and one deterministic simulator check. Scheduling, training, weights, defaults, approvals, Game Scout and Studio stay unchanged. The rest of this document is a rollout proposal. Follow [CLAUDE.md](../CLAUDE.md), the [factory brief](next-generation-model-factory.md), the [handoff](claude-session-handoff.md) and [lessons](lessons-learned.md) before acting.

## Production compatibility is a release condition

**Keep every currently published model exactly as shipped.** Preserve its files, weights, repository, revision, approved hash, metadata, audience, download links and availability. Keep existing clients able to discover, install, load and run their selected version offline. Never overwrite, hide, unlist, repoint, migrate or retire a published model as part of this initiative. A challenger always has a separate version, artifact path and identity.

**All new technology is additive and disabled by default.** Keep the current app path, APIs, checkpoint formats, dependencies, configuration and saved profiles working unchanged. Isolate experimental storage, caches and lineage. No automatic upgrades, background downloads, silent settings writes, mandatory migrations or live-user experiments. Missing flags select the current behavior. A training win, approval of a package or merge of this plan cannot switch a default.

### Required evidence before proposing a default change

Use the actual desktop app on supported production platforms with disposable copies of profiles and offline or permitted test environments. Never use live customer data. Attach build IDs, model hashes, device details, outcomes and rollback evidence to a separate promotion PR. These checks are future release requirements. This reporting PR has no app rollout.

| In-app check | Required outcome |
|---|---|
| Upgrade an existing installation with experiments off, then restart offline | Previously selected model, pins, settings, bindings and installed artifacts survive unchanged. Compare representative predictions against recorded baseline fixtures. |
| Install from the existing catalog on a clean profile and reopen an older client | Published versions remain discoverable, downloadable and usable. Older clients can still read their supported catalog and files. |
| Explicitly opt a test profile into a candidate | Verify actual capture, preprocessing, inference, output mapping, stop and neutral release where applicable. Compare against the incumbent on identical scenarios and hardware. |
| Simulate unavailable network, missing dependencies, invalid weights and interrupted loading | The existing path still works independently. On active control failure stop safely and release inputs. Require explicit restart before resuming control. |
| Disable the candidate and rehearse rollback | Restore the previous default by reverting only its versioned selection. Verify the prior model works offline after restart, with no redownload, data loss or manual profile repair. |

**Promotion requires a separate owner-approved decision.** Choose the best compatible candidate for the specific game and task only after the sealed evaluation and in-app checks above pass with a meaningful measured gain and no safety, compatibility or performance regression. If any result is missing, tied or uncertain, retain the current default. Scope a future default to new profiles only. Existing installations, including profiles that previously relied on an implicit default, retain their prior effective selection until the user explicitly opts in. If the app cannot preserve that behavior, block promotion. Keep the prior version selectable. Roll back the recommendation on any regression and preserve user selections.

## Next shift

1. Read the private Studio messages and existing task records. On the authorized worker check factory_status, factory_job for known jobs, factory_scores and factory_advise. Resume existing authorized work first. Record the current job ID, target, stage, blocker and next action. Never start a second copy when state is unknown.
2. Keep the owner's sequence from CLAUDE.md. At the reviewed revision it runs from 0 A.D. to G03 steady flight, G07 Play, G06 review, G05 LunarLander, G08 Luanti and G09. Close the current acceptance test or document a concrete blocker before moving on. Preserve the overnight queue. Leave SuperTuxKart driving retries closed.
3. For each new task define a useful prediction or bounded action, legal local environment, independent ground truth, fresh scenario, baseline, pass rule, latency budget, compute limit and evidence plan before capture. Check the game, adapter and available hardware. Run factory_start only within existing authorization. AutoTeach requires the exact approved plan hash. A changed plan requires its own review.
4. Use the existing Game Scout activity start/done commands and rebuild the dashboards for actual game work. Attach failures as well as successes to the task record. Follow the existing evidence and Studio handoff process after a pass. A report run alone changes no status.
5. For the next uncovered slots review Veloren first for a runnable graphical client and reproducible position labels. A headless server alone cannot support a visual package. For Xonotic distinguish a scripted bot on a permitted local server from a trained policy. Require recorded observations and a separate evaluation opponent. If blocked, screen Stunt Rally 3 for repeatable off-track telemetry, then Pioneer for a reproducible navigation task. These are feasibility checks behind the owner's priorities.

## Count the right things

Run from the repository root with Python 3.9+.

    python -m devtools.intelligence_lab.report progress

At ultimate 7d263f2 the checked-in Game Scout snapshot gives the following planning estimate.

| Measure | Count | Interpretation |
|---|---:|---|
| Scout rows | 100 | Includes multiple capture routes and restricted entries |
| Standard model distribution rows | 83 | Uses may_publish for model rights |
| Eligible IDs after known aliases | 82 | Upper bound on distinct eligible games within this route |
| Distinct listed packages | 18 | 16 dev and 2 public, covering 18 game IDs |
| Gap from listed coverage to 100 | 82 | 64 uncovered IDs plus at least 18 more eligible games |

The command counts distinct case-insensitive repository references with AVAILABLE or PUBLISHED status. It groups known aliases and offers five unblocked candidates for review. A registry entry cannot verify a remote file. Before closing a wave, reconcile each reference against the approved list, pinned revision, weights digest, task, audience, fresh evidence and rights. Report discrepancies and actual verified totals separately. Count one game once across platforms, variants and aliases. Track public releases, dev packages, playable controllers and perception models separately. A bot, capture, trial, retry or passing test alone contributes zero packages.

**Finish line.** Verify at least 100 approved packages covering 100 distinct eligible free games. Every game needs one qualifying package. If a candidate is a framework, duplicate, unavailable or lacks clearance, increase the reserve requirement. Preserve historical rows. Keep exceptions pending separate owner review and outside the automatic estimate.

**Reserve intake.** Screen 24 prospects in batches of six while production continues. Start with these search leads only. No rights, availability, suitability or training permission is inferred from this list.

| Batch | Candidates | First feasibility question |
|---|---|---|
| A | Neverball, Neverputt, SuperTuxParty, Pingus, XMoto, Blobby Volley 2 | Can we reproduce a local start and measure completion? |
| B | Globulation 2, Unknown Horizons, Wyrmsun, OpenHV, Seven Kingdoms AA, Bos Wars | Can an independent game expose legal replay or state labels? |
| C | WarMUX, LBreakoutHD, Frozen Bubble, KGoldrunner, Kapman, KPat | Can we generate fresh levels or deals without split leakage? |
| D | Space Station 14, Space Nerds in Space, Kobo Deluxe, VDrift, Trigger Rally, Dust Racing 2D | Can the complete game run with freely distributable assets? |

For each prospect record canonical upstream ID, official sources for code and assets, bot policy, weights and media permissions separately, install proof, supported platform, task value, label source, fresh-test design and owner decision. Reject proprietary data dependencies, lookalikes of existing entries and unsupported environments. Refill until the verified gap is covered. Propose accepted additions in a separate reviewed roster change that preserves dashboard compatibility and historical IDs.

## Budget and milestones

Use waves of 10–20 delivered packages. Allocate approved compute time by device class over each wave. Start with 70% for current Factory recipes, 20% for matched challengers and 10% for failure diagnosis. For ten available GPU hours that means seven, two and one. These are budget targets. Return unused Lab time to production. If capacity is tight use 100% Factory. Never displace a running job, spend extra or launch heavy training on PR CI. Count paired reruns against the Lab budget.

| Coverage milestone | Factory work | Lab work and exit decision |
|---|---|---|
| 1–20 | Reconcile existing entries, backfill available records, close uncovered slots on current defaults | Establish compatibility fixtures and repeatable benchmarks. Keep missing histories unknown. |
| 21–50 | Maintain the working recipe for each new game | Test duplicate weighting, then idle weighting, then training-only hard examples separately. Retain only reproducible effects. |
| 51–80 | Continue delivery while testing harder control tasks | Compare temporal heads, action history, camera loss and takeover data in isolated trials. Diagnose control failures before expanding. |
| 81–100 | Fill remaining distinct gaps and audit every package | Combine independently validated changes. Compare baseline, each change alone and the combination on identical tasks, including games withheld from recipe development. |

Use the verified coverage count when entering a wave. Never restart at one or recreate a package to fill a spreadsheet. When a milestone arrives with weak evidence, carry the open question forward and keep the baseline.

## Capture experience without changing training

Export from a private snapshot of the AutoTeach jobs directory to a separate private folder.

    python -m devtools.intelligence_lab.report cards /path/to/jobs /path/to/private/cards
    python -m pytest -q tests/test_intelligence_lab.py

The exporter reads terminal job_*.json records including failures. It skips unfinished jobs, selects summary fields and creates one experiment_card.json per source file digest. Identical reruns report unchanged. Conflicting output fails without replacement. Keep these records private. The source digest identifies the job record only. Missing fields mean unknown. A stored gate result does not confer release approval. Multiple snapshots of a job must be reconciled by job ID before analysis.

The first version records job and plan identity, selected recipe fields, available dataset counts, model and split IDs, weights hash, validation trials, rollout summaries, held-out summaries and gate outcome. It cannot reconstruct unrecorded telemetry. It does not instrument the legacy trainer or write next to live checkpoints.

**Next schema and adapters.** Link immutable sidecars to checkpoints by digest for both training paths. Include failed jobs with a reason code even if weights never existed. Add the following fields before automated recipe selection.

- Hash a canonical sorted manifest of episode IDs, recording and label checksums, split membership and preprocessing version. Store separate raw and sampled fingerprints, sampling weights, action distribution, duplicate and idle fractions, and per-class counts.
- Record parent and incumbent hashes, game build, task, adapter, code revision, dependency versions, hardware, random seeds, training budget, parameter count and the single intended change.
- Separate offline validation loss, macro-F1 and per-class recall from closed-loop completion, progress, crashes, stuck events, intervention count and measured end-to-end p95 latency. Store denominators, units, scenario IDs, timeouts and the three most frequent observed failure codes with counts. Distinguish missing measurements from zero.
- Store decision, evidence reference, rejection reason and a short next hypothesis. Keep sealed evaluation data away from training and recipe selection. Never export credentials, user paths, private recordings or raw inputs to a public page.

After 30–50 comparable cards group by task family and control for data size and compute. For example, test whether repeated frames predict lower progress within the same game. Treat associations as hypotheses. Confirm on matched runs and unseen games before proposing a versioned opt-in recipe. Keep a negative-results log to prevent repeating failed interventions.

## Three evaluation gates for the Lab

Before training, freeze the task, primary metric, minimum useful gain, regression tolerances, device budget, sample size and stop conditions. Split by episode, route, recording session or level before sampling. Keep adjacent frames and augmented siblings together. Separate training, tuning, regression, paired validation and final evaluation. Do not feed held-out errors into a labeling queue for training.

The current AutoTeach runner can evaluate a test split and record candidate lineage during a run. Use disposable isolated roots and design-only datasets for Lab jobs. Verify separate job, checkpoint, lineage and cache paths. Keep the final suite physically inaccessible to the development runner. If isolation is unavailable, defer the experiment. Never point a challenger at a production store.

1. **Regression smoke.** Run fixed, non-final scenarios. Reject execution errors, invalid actions, immediate freezes and breached safety limits. The included CourierGrid control checks seeds 700000–700007, disjoint from the runner's reserved ranges. The privileged oracle must finish eight and the idle policy zero. This tests the harness only. Next add lightweight deterministic fixtures for CarRacing, LunarLander and optionally FlightGear. Run real device timings separately.
2. **Paired comparison.** Compare against the incumbent and a retrained scratch control using identical data manifests, scenario order, training seeds, hardware and compute budgets. Vary one factor, documenting any unavoidable cost change. Use at least three paired training seeds for promotion candidates. Report per-seed outcomes and paired uncertainty by independent episode or route. For binary success compare the discordant outcomes. A small or inconclusive result stays experimental. A first package must still beat the existing task baseline and gates.
3. **Sealed confirmation.** Freeze one candidate and its digest. An independent reviewer runs the candidate and incumbent on untouched scenarios with the teacher disconnected. Apply existing AutoTeach, fresh recording, safety, evidence and owner gates. Never select checkpoints on final results. Retire a revealed suite before tuning again. A failure retains the incumbent. Keep its exact revision, recipe and evidence ready for rollback.

For control tasks the primary result is actual task success. A higher frame score cannot compensate for worse landings, more crashes or an unsafe action. For perception use a task-appropriate fresh score with minority-class checks and label claims accordingly. Compare the early and late recipes by replaying the same benchmark design on fresh scenarios. Never subtract averages of unrelated games.

## Experiment backlog in dependency order

| Change | Controlled experiment | Stop or reject when |
|---|---|---|
| 1. Benchmark suite | Version scenarios and metrics per adapter. Add one offline smoke job to PR checks after dependency review. | Replay is unstable or roles overlap. |
| 2. Sampling | Reversible training indices for duplicates, then idle, menus and loading. Keep raw recordings and meaningful waiting. | Rare-action recall or recovery drops. |
| 3. Hard examples | Rank uncertain or disagreeing training clips, cap per episode, review labels and compare to equal random labeling time. Keep reserved TEST queues separate. | Gains vanish under matched budgets. |
| 4. Takeover and DAgger | First replay aligned failure windows. Log policy proposal, actual action, teacher source, delay and hand-back. Then test opt-in local takeover with stop, neutral release and watchdog. | Ambiguous labels, unbounded inputs or worse autonomous results. |
| 5. Temporal policy | Benchmark the supported baseline, then an adapter for the existing EfficientNetTransformer, then a new GRU head. Test previous executed actions and mouse history separately. Reset state per episode. | Future observations leak or latency exceeds budget. |
| 6. Action chunks | Compare horizons 1, 8 and 16. Replan frequently and invalidate buffered actions on intervention or stop. | Stale commands or slow reactions increase. |
| 7. Frozen encoder | Compare a small head on permitted, locally available DINOv2 or SigLIP weights against scratch at equal data and budget. | License, memory, offline loading or runtime fails. |
| 8. Camera control | On the continuous delta path compare Huber loss, then bounded smoothing independently. Measure overshoot, jitter and delay. Preserve discrete interfaces. | Smoother motion harms accuracy or responsiveness. |
| 9. Planner and reflex | Compare a local goal tag against the same reflex policy without guidance. Expire stale goals and test planner loss. | Slow planning can bypass local safety or prevent offline play. |

The script registry and AutoTeach have different architecture contracts. Verify actual model construction, serialization, action mapping, inference and old checkpoint loading before offering any new option. Keep extensions disabled by default and prove the legacy path still works without new dependencies.

## Investigate losses before sharing weights

- [CarRacing](g05-carracing-driving.md) recorded 0.834 then 0.820 with 17,738 corrections. Reproduce the baseline, audit time alignment and compare the same correction pool under one mixing ratio change at a time. Track recovery after turns and route progress.
- LunarLander recorded frame macro-F1 rising from 0.57 to 0.60 while both policies landed 0/10. Check teacher success, state coverage near touchdown, thrust timing and episode drift on development scenarios. Keep the reserved final seeds 1000–1019 sealed. Ten attempts cannot establish a reliable small improvement.
- [Smart Bases](genre-base-models.md) recorded 0.800 from scratch versus 0.756 racing, 0.784 universal and 0.527 gentle transfer on the historical kart comparison. Keep this as historical evidence. Do not rerun the closed kart task.

**Smart Base v2 proposal.** Transfer the recipe first. For weight transfer, train a new version using only compatible, authorized source-game training splits. Withhold the entire target game from pretraining. Fit a new target head and compare scratch, frozen and fine-tuned variants on the same target subsets. Apply the existing G10 criteria, including at least three seeds and a fresh macro-F1 gain of 0.03 or matching performance with half the data, with no major regressions. Preserve existing baseline margins and controller gates. Record negative transfer by family. Keep scratch available. Submit any broader default change for separate review with a reversal procedure.

## Deliverables and review

1. **This PR** provides the plan, local coverage report, terminal job exporter and regression controls. Disable by leaving the commands unused. No migration is required.
2. **Next PR** adds schema fixtures for legacy and AutoTeach, split isolation checks, approved-list reconciliation and a second reproducible benchmark. Demonstrate unchanged legacy predictions and no writes to production paths.
3. **Following PRs** introduce one opt-in experiment each with matched results, rollback and a documented decision. A future recipe recommender must explain its choice, confidence, scope and fallback. Never change defaults from correlation alone.
4. **At every wave boundary** log verified games and packages, new arrivals, blocked tasks, compute used, comparable wins, losses, uncertainty, retained incumbent, reserve deficit and next authorized job in the handoff. Update lessons only with observed results.
5. **At release** follow [publishing guardrails](publishing-guardrails.md) for each asset. Preserve dev audience by default, owner approval, pinned weights, accurate model cards and fresh 30–60 second evidence. Use the existing [Studio handoff](video-handoff/README.md) for clean footage, events and reproducibility instructions. Keep demo counts separate from test scores. Studio owns editing and publication. A Lab win alone authorizes no upload.

At 100, audit the full ledger and publish an internal comparison of recipes on matched held-out games. Report where transfer helped, where scratch won and which results remain uncertain. Keep the incumbent wherever the evidence does not justify a change.

## Lab-1 benchmark (2026-12-21)

`devtools/intelligence_lab/benchmark.py` re-measured all 21 published models with their **published weights** on the
same fresh recordings used for their cards (never trained on). Single-picture CPU latency with 1 torch thread, 100 runs.
Private full results: `.dev-data/lab/benchmark-2026-12-21.json`. All 21 reproduce their card scores.

| Model | Fresh macro-F1 | Guessing | Margin | p50 ms | p95 ms |
|---|---|---|---|---|---|
| autoteach-widelands-world | 0.484 | 0.173 | +0.311 | 5.56 | 6.75 |
| autoteach-supertux-world | 0.558 | 0.203 | +0.355 | 3.78 | 4.25 |
| autoteach-supertuxkart-karts | 0.716 | 0.345 | +0.371 | 5.33 | 5.7 |
| autoteach-luanti-look | 0.453 | 0.058 | +0.396 | 4.82 | 5.15 |
| autoteach-armagetron-phase | 0.695 | 0.235 | +0.459 | 4.8 | 5.09 |
| autoteach-metadrive-traffic | 0.915 | 0.401 | +0.514 | 5.79 | 6.19 |
| autoteach-openarena-arena | 0.657 | 0.072 | +0.585 | 3.45 | 3.71 |
| autoteach-openttd-climate | 0.687 | 0.100 | +0.587 | 8.09 | 8.43 |
| autoteach-mujoco-pose | 0.884 | 0.274 | +0.610 | 6.12 | 7.89 |
| autoteach-kaz-danger | 0.992 | 0.381 | +0.610 | 5.87 | 6.45 |
| autoteach-gfootball-ball | 0.859 | 0.192 | +0.667 | 4.12 | 4.91 |
| autoteach-nethack-neighbours | 0.939 | 0.238 | +0.701 | 7.03 | 8.09 |
| autoteach-flightgear-bank | 0.899 | 0.198 | +0.701 | 8.12 | 8.81 |
| autoteach-carracing-road | 0.969 | 0.243 | +0.726 | 3.49 | 5.96 |
| autoteach-lunar-pad | 0.999 | 0.215 | +0.784 | 3.83 | 4.33 |
| autoteach-vizdoom-monster | 0.960 | 0.162 | +0.798 | 3.77 | 4.5 |
| autoteach-endless-sky-screens | 0.953 | 0.154 | +0.800 | 4.91 | 9.38 |
| autoteach-miniworld-box | 0.998 | 0.183 | +0.815 | 4.01 | 4.83 |
| autoteach-crafter-facing | 0.996 | 0.149 | +0.848 | 4.69 | 4.98 |
| autoteach-highway-lanes | 1.000 | 0.131 | +0.869 | 4.03 | 4.51 |
| autoteach-flare-screens | 1.000 | 0.048 | +0.952 | 3.42 | 3.7 |

**Read-out:** every model runs in under 10 ms per picture (p95) on one CPU thread, so real-time use is not the
bottleneck. The smallest margins over guessing (Luanti, Widelands, SuperTux, OpenTTD) are the first Lab targets:
better data (dedup/idle sampling, more varied worlds) before bigger models. Champions stay as published; any
challenger must beat these numbers on the same recordings.

## Lab-2: near-duplicate filter on Widelands (2026-12-21)

**Question:** does dropping near-duplicate training pictures help a low-margin champion? Flag `--dedup T` in
`devtools/sim_games/train_from_sim.py` (off by default; a frame is dropped when its 32x18 grey thumbnail differs from
the last kept frame of the same episode by less than T on 0-255). With T = 4 it drops 82 of 444 Widelands training
pictures (18%). Paired runs: identical data (`wl-train`), training seeds 1-3 (`--seed`), isolated roots
`.dev-data/lab/lab2-wl/`, scored on the same fresh recording `wl-test` (364 pictures). Published champion: fresh 0.484.

| Recipe | Seed 1 | Seed 2 | Seed 3 | Passed gate | Mean fresh macro-F1 (passed runs) |
|---|---|---|---|---|---|
| Current (no filter) | 0.484 | rejected (held-out 0.21) | 0.440 | 2 / 3 | 0.462 |
| Near-duplicate filter T=4 | rejected (held-out 0.13) | 0.502 | 0.486 | 2 / 3 | 0.494 |

**Verdict: no win.** The filter's mean is +0.03, but that is smaller than the spread between seeds, and both recipes
fail the gate on one seed in three. The champion stays as published; the flag stays off by default.
**Main finding:** Widelands training is unstable across seeds (held-out macro-F1 0.21 to 0.62 for the same data).
That instability, from a small and uneven dataset, matters more than duplicates. Next Lab step for low-margin games:
more and more varied recordings (new maps) before any sampling trick, and report seed spread for every challenger.
