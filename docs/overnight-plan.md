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
- [ ] A2. (B0 showed no transfer → try the universal base once, then record) If B0 shows transfer: `base_factory.py build racing` (all 4 games) → v1;
      `smartbase_admin.py publish` (private) → `approve`. If not: try 10 base epochs
      or the universal family once, then record the result either way.
- [ ] A3. B0 for open world: base from crafter + miniworld, target luanti
      (`--target luanti --target-train mt-train,mt-train2 --target-test mt-test`).
- [ ] A4. B4 (UI, off by default): in the AutoTeach Setup step an "Use existing AI
      knowledge" switch, hidden unless a verified base is installed; resolver
      suggestion text; existing UI/button tests must still pass.

### B. Ten more good-looking free games (one model each)
Label truth must come from the game or from what we control (e.g. which screen we
opened). Per game: setup case in `setup.sh`, recorder `<game>_run.py`, catalog entry,
label test, train with factory, fresh test on new seeds, publish dev if it passes,
card + Game Library card ("Coming soon" until published).

- [x] B1. **Luanti published (dev)**: `autoteach-luanti-look` v1, 376/713 in 3 new worlds; two retrains on 17 worlds (balanced 0.473, advanced 0.549) did not beat v1 (0.554) at the gate, so v1 stays.
- [x] B2. **SuperTux published (dev)**: `autoteach-supertux-world`, 142/231 on 13 unseen levels (ice 92/92, forest 38/38, night 12/101: only 3 night levels to learn from); Game Library card + which-model row.
- [x] B3. Battle for Wesnoth: **not feasible as planned** — faction model failed the gate (0.06 vs 0.13): units are a few pixels at 1024x768 and zooming barely helped, so it learned maps. Recorder `wesnoth_run.py` kept for a later idea (e.g. time of day).
- [x] B4. **OpenTTD published (dev)**: `autoteach-openttd-climate`, 164/240 (68%) on 12 new maps, macro-F1 0.69 vs 0.10; arctic weakest (0.51). In factory for later `optimize`.
- [ ] B5. Hedgewars (apt `hedgewars`): scene model (aiming / flying / menu / map overview).
- [ ] B6. Endless Sky: runs (Xvfb 1600x900, `-c <dir>/` must exist); keyboard hotkeys work but mouse clicks do not, so the new-pilot flow stops at the shipyard. Next: write a plain-text save with a ship already bought (landed on several planets), then a screen model (landed / flying / map / info).
- [ ] B7. Freeciv (apt `freeciv-client-gtk3`): screen model (map / city / tech / diplomacy).
- [ ] B8. Widelands (apt `widelands`): screen model.
- [ ] B9. Red Eclipse or Xonotic (apt; heavier): first-person scene model, if it runs on CPU.
- [ ] B10. 0 A.D. (apt `0ad`, large): RL interface probe; scene model if feasible.

If a game won't run here, write why in this file and move to the next.

### C. Funnel (after each published model)
- [ ] C1. Game Library card moved to "Ready now" with a real screenshot (and a GIF when cheap).
- [ ] C2. `docs/which-model.md` row; `docs/claude-session-handoff.md` model table.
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
