# Overnight work queue (Claude Code, every 30 minutes)

Each check-in: read this file, finish or advance the **first unchecked item**,
commit and push to `ultimate` (via `claude/brave-tesla-anes7c`), tick the box with
a one-line result, and stop. Never start a second heavy job while one runs (check
`pgrep -f "base_benchmark|factory.py|_run.py frames|train_from_sim"`).

## Rules (never break)

- Free, open-source games only, offline, under Xvfb. Never commercial games,
  online play, game memory or input to anything but our own test copy.
- Additive only: don't change existing behaviour, models, plans or tests' meaning.
  Keep `master` untouched. Lint with ruff 0.15; add a test with every code change.
- Publish a model only if it passes the gate AND a fresh recording with a new seed
  clearly beats guessing (+0.10 macro-F1). New models: **audience dev**. Public only
  on the owner's word (list candidates in the morning report).
- Smart Bases: private only; never public without the owner.
- $0 spend: free OllaBridge routes only, no paid APIs.
- Be honest: write real numbers, including failures.

## Queue

### A. Smart Base (in order)
- [x] A1. **Done:** Racing base hurt STK (-0.044 full data, -0.072 quarter, 0/6 seeds); written to genre-base-models.md. Read B0 result (`.dev-data/sims/smartbase/b0-racing/results.json`). Write the
      verdict (gain per fraction, seeds won) into `docs/genre-base-models.md` "B0 results".
- [x] A2. **Done, no transfer:** universal base (14 games) also lost to "from zero" on STK in 6/6 runs (-0.017 full data, -0.083 quarter). Nothing built or published.
- [x] A3. **Deferred:** the same method failed twice; a Luanti run would test the method again, not a new idea. Needs a method change first (see genre-base-models.md).
- [x] A4. **Deferred on purpose:** no base helps yet, so no app switch (clients first: never offer an option that makes their AI worse). Code (B1-B3) stays in place, off by default.

### B. Ten more good-looking free games (one model each)
Label truth must come from the game or from what we control (e.g. which screen we
opened). Per game: setup case in `setup.sh`, recorder `<game>_run.py`, catalog entry,
label test, train with factory, fresh test on new seeds, publish dev if it passes,
card + Game Library card ("Coming soon" until published).

- [x] B1. **Luanti published (dev)**: `autoteach-luanti-look` v1, 376/713 in 3 new worlds; two retrains on 17 worlds (balanced 0.473, advanced 0.549) did not beat v1 (0.554) at the gate, so v1 stays.
- [x] B2. **SuperTux published (dev)**: `autoteach-supertux-world`, 142/231 on 13 unseen levels (ice 92/92, forest 38/38, night 12/101: only 3 night levels to learn from); Game Library card + which-model row.
- [x] B3. Battle for Wesnoth: **not feasible as planned** — faction model failed the gate (0.06 vs 0.13): units are a few pixels at 1024x768 and zooming barely helped, so it learned maps. Recorder `wesnoth_run.py` kept for a later idea (e.g. time of day).
- [x] B4. **OpenTTD published (dev)**: `autoteach-openttd-climate`, 164/240 (68%) on 12 new maps, macro-F1 0.69 vs 0.10; arctic weakest (0.51). In factory for later `optimize`.
- [x] B5. Hedgewars: **not feasible for now** — games start only through the Qt frontend, which drives `hwengine` over a private IPC protocol; automating that is a project of its own. Skipped.
- [x] B6. **Endless Sky published (dev)**: `autoteach-endless-sky-screens`, 104/108 (96%) in 12 new star systems. Round-2 "landed" shots were mislabelled (still in flight) and were dropped; recorder now does one round per planet.
- [ ] B7. Freeciv: installed, but server and client refuse to run as root ("run me as a non-privileged account"); needs a separate local user first. Deferred.
- [ ] B8. Widelands: map-theme model (summer / winter / desert / wasteland from each map's `elemental` file), maps opened in the editor; split per theme so every theme is in both sets. Recorder `wl_run.py` done; recordings queued after Endless Sky.
- [ ] B9. Red Eclipse or Xonotic (apt; heavier): first-person scene model, if it runs on CPU.
- [ ] B10. 0 A.D. (apt `0ad`, large): RL interface probe; scene model if feasible.

If a game won't run here, write why in this file and move to the next.

### D. Evidence videos (owner request, 2026-12-13)
- [x] D1. **Done:** 12 new videos (36-50 s) from fresh recordings + 4 earlier clips = 16 videos. SuperTux re-made after a label-list bug hid its night levels (now honest 142/231).
- [x] D2. **Done:** all 16 on `ruslanmv/bot-mmorpg-ai-videos` (public dataset), linked from every model card and from the Game Library ("▶ Watch"); store still marks the models approved.
- [x] D3. **Prepared:** titles and descriptions in `docs/videos/youtube.md`; the owner uploads (needs their YouTube account).

### C. Funnel (after each published model)
- [x] C1. (done for each published model) Game Library card moved to "Ready now" with a real screenshot (and a GIF when cheap).
- [x] C2. (done for each published model) `docs/which-model.md` row; `docs/claude-session-handoff.md` model table.
- [ ] C3. Morning report: append a dated section at the end of this file.

## Log
- 2026-12-12 22:50 SuperTux recorder works (probe: 16 usable frames, 3 levels); full train recording started. B0 rerun with BN recalibration in progress.
- 2026-12-13 01:40 B0 verdict: no transfer (base worse in 6/6 runs). SuperTux recorded: 477 train / 231 test pictures (17 unseen levels).
- 2026-12-13 02:10 SuperTux published as test world; a 2-class retry was correctly rejected by the gate (v1 already 1.00 on ice/forest). Wesnoth recorder written (mirror matches, maps split train/test); recordings running.
- 2026-12-13 03:00 Wesnoth attempt 1 rejected by the gate (honest: learned maps, not factions). OpenTTD recorder works (waits for the map to draw; skips off-map views); recordings running.
- 2026-12-13 03:55 OpenTTD published as test world (68% on new maps); added to the factory.
- 2026-12-13 04:05 Wesnoth parked (see B3). Luanti extra worlds recording.
- 2026-12-13 04:40 Full test suite green: 776 passed, 4 skipped. Endless Sky probed (see B6). Luanti extra recording at 440+/2400.
- 2026-12-13 05:00 Luanti v2 (3,099 pictures, balanced) rejected by the gate: 0.473 vs current 0.554 (current also scored on some of its own training worlds). One bounded retry with advanced effort running.
- 2026-12-13 05:50 Luanti advanced retry rejected (0.549 vs 0.554); v1 published as test world with honest per-answer scores.
- 2026-12-13 07:00 Universal base: no transfer (0/6). A2 done, A3/A4 deferred with reasons.

## Morning report (2026-12-13)

**New models published (all as 🧪 test worlds, audience dev):**

| Model | What it tells | Fresh test (never-seen levels/maps/worlds) |
|---|---|---|
| `autoteach-supertux-world` | SuperTux world: ice / forest / night | 142/231; ice 92/92, forest 38/38, night 12/101 |
| `autoteach-openttd-climate` | OpenTTD climate: temperate / arctic / tropic / toyland | 164/240 (68%) |
| `autoteach-luanti-look` | Luanti: what's under the crosshair (7 answers) | 376/713 (53%); sky & water good, tree & sand weak |

All three have Game Library cards, which-model rows and honest cards. Candidates
for **public** (your call): none yet. They work, but each has a clear weak spot.

**Smart Base:** both experiments said no. A racing base and a universal base (14
games) each made SuperTuxKart worse than training from zero, in 12 of 12 runs.
Nothing was published and the app switch was deliberately not built. B1-B3 code
stays in place, off by default, so a better method can reuse it.

**Not feasible (written down):**
- Wesnoth: units too small to tell factions.
- Hedgewars: no way to start games without its Qt frontend.
- Endless Sky: mouse clicks don't work under Xvfb; a hand-made save may fix it.

**Health:** full test suite green (776 passed, 4 skipped); every change is additive;
`master` untouched; $0 spent.

**Next in the queue:** Freeciv, Widelands, Red Eclipse, 0 A.D. (B7-B10), then Endless Sky
via a save file.
- 2026-12-13 05:30 Endless Sky unblocked with a self-written save; recorder works (probe: all 4 screens right); recordings running.
- 2026-12-13 06:15 Widelands recorder works (editor view, theme from the map file); Freeciv installed.
- 2026-12-13 07:15 Endless Sky published (104/108). Widelands recording.
- 2026-12-13 07:45 Widelands recording started for real (a wait loop matched its own command line and waited forever; fixed by starting directly). Freeciv refuses root (deferred).
- 2026-12-13 08:45 Evidence videos done and uploaded (16), card + Game Library links, YouTube texts prepared.
- 2026-12-13 09:00 Evidence video is now part of the pipeline: factory makes it for every passing model; publish requires it.

## Next-generation priority overlay (2026-12-14)

Keep the historical queue and completed boxes above. For new work after the current authorized heavy job finishes, consult [next-generation-model-factory.md](next-generation-model-factory.md). Its G01–G12 queue gives flagship closed-loop controllers (STK, FlightGear) and the model-ready export priority over low-value new classifiers. Continue remaining B7–B10 feasibility work when it does not delay those milestones. Do not repeat failed Smart Base methodology. Record actual outcomes and blockers in the log; do not tick a box simply because a plan exists. Follow CLAUDE.md: branch from ultimate and open PRs into ultimate; no direct master changes, merging, deployment or spending without owner approval.
