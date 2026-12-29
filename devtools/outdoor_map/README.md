# Claude Code handoff — finding the route after combat

The replay tools are implemented. The [first synthetic results](../../docs/outdoor-map-results/README.md)
and [evaluation rules](protocol.md) are separate from the [PC observations](LIVE.md).
The [engineering plan](plan.md) records the original design.

## Start here

See [MMORPG explorer priorities](../../docs/mmorpg-explorer-priorities.md)
and the [camera and road comparison](checks/ROAD_TRIAL.md) for the next navigation review.

For the PC report about white digits cutting the health bar, start with the
[offline health review](HEALTH_REVIEW.md). It works on saved pictures with
no game running. RapidOCR is optional.

Paste this into Claude Code in a checkout of this PR.

> Review the diff against the latest `origin/ultimate`. Read `AGENTS.md`, `CLAUDE.md`
> and `devtools/outdoor_map/protocol.md`. Reproduce the safety failures on the
> base with synthetic fixtures, then check the fixes on this branch. Test a
> hidden health bar during a rock escape, a stray pixel beside a low red bar,
> and 49 versus 50 distinct reviewed encounters. Check that the long-fight
> scorer distinguishes a missing route from a deliberate refusal to guess.
> Report findings by severity with file, line, reproduction and smallest fix.
> Keep changes on a separate branch. No live input, private media, calibration
> confirmation, new final run or merge as part of this review.

```bash
python -m pytest -q tests/test_outdoor_drive.py tests/test_outdoor_explore.py tests/test_outdoor_pretend.py tests/test_outdoor_map.py tests/test_survival.py tests/test_game_session_tools.py
```

### What to check next

1. **Explorer session.** Use the [first long-fight results](../../docs/outdoor-map-results/README.md)
   as the baseline. Of 40 synthetic trials, 32 recovered in round 1 and 37 in round 2
   (other areas; gate 5 passed, 0 of 40 without a walked way; three stayed silent
   after 8 minutes in mist). To score such output again,
   use `python devtools/outdoor_map/score.py <existing-sweep-folder> --sweep`
   on the existing output. Keep the table by duration, wrong advice, false links
   and recovery times. Gate 5 checks only the last decision for a missing walked
   route. Passing it alone cannot establish successful recovery. Check
   `results.json` for `gate_5.passed`. A null value means no verdict.
2. **PC session only.** Check the overlay at the current resolution and input mode.
   The circle should follow the minimap rim and the box should span the health bar
   from empty to full. Only the owner confirms the overlay in [the PC guide](LIVE.md).
   Compare the new reader with visible health numbers on normal, low, flashing and
   hidden bars. The red cutoff of one third is provisional. For rocks, record the
   stop reason, last reliable position, attempted exit and whether the bar vanished.
   Reproduce the failure on a made-up map before changing how escape works.
3. **Video session.** Check [PR #433](https://github.com/ruslanmv/BOT-MMORPG-AI/pull/433)
   before relying on connector capture. Use the [obstacle checker](../outdoor_obstacles/check.py)
   locally. Aim for 1,000 pictures across five places, including 200 non-open cases.
   Check mislabeled menus and water. Keep entire areas apart for training and testing.
   Report separate Luanti and PC results. Share counts only. Keep the screenshots,
   trained weights and reviews on the PC.
4. **Before enabling more actions.** Follow the [50-encounter review](../../docs/genshin-survival-mode.md#how-the-pc-session-records-meeting-reviews).
   Check [chests and items](AUTOLOOT.md) separately, with one change per review.
   An account can be banned for automation. Use private recordings for validation.
5. **All sessions.** Use a separate branch per session. Fetch `ultimate` before
   review, reconcile changes and rerun affected tests. Send PRs to `ultimate`.
   Leave merging to the designated maintainer. Consider requiring PRs and CI in
   the GitHub branch rules.

## What the first implementation should demonstrate

A player leaves a fork intending to take the ridge. A two-minute fight takes
them downhill, briefly hides the minimap and ends near a bridge. The goal
has stayed the same. Which exit should the map suggest now?

```mermaid
flowchart TD
    A[Save fork and goal] --> B[Track movement separately during combat]
    B --> C{Terrain readable?}
    C -->|No| D[Mark a gap and increase uncertainty]
    C -->|Yes| E[Align stable terrain across frames]
    D --> F[Verify location once combat clears]
    E --> F
    F --> G{Bridge and terrain level confirmed?}
    G -->|Yes| H[Replan from the bridge to the saved goal]
    G -->|No| I[Keep the last verified map and pause guidance]
```

The two clips should share the same approach and fight. In one ending the
terrain and landmarks identify the lower trail. In the other, both levels
still look plausible. Neither ending justifies a new walking edge across the
hill.

## Delivery checklist for the first implementation PR

- [ ] **Calibrate.** Show the minimap and status crops from a saved full-size
      frame. If only a 160×90 recording exists and the HUD is unreadable,
      report insufficient detail. Keep the original file unchanged.
- [ ] **Map.** Build a local mosaic and a directed route graph from independent
      survey walks. Save and reload a snapshot. Carry state across consecutive
      five-second blocks, with explicit breaks at real capture gaps.
- [ ] **Replay.** Compare a frozen position, continuous map writes and temporary
      encounter tracking. Apply the same branch scoring and time budget to all
      three. Keep their results separate.
- [ ] **Test.** Cover stationary rotation, repeated landmarks, one-way drops,
      multiple waves, HUD occlusion, displacement, ambiguous levels, focus
      loss, defeat and teleportation. Verify that changing hidden answer labels
      cannot change the mapper's decisions.
- [ ] **Report.** Provide a runnable command and privacy-safe test fixtures.
      For each case log the configuration hash, approach, outcome, recovery
      time, wrong links and reason for withholding guidance. Show the first
      incorrect decision even if the mapper later corrects it.

Keep fixture results separate from held-out gameplay. If recordings are
unavailable, finish the synthetic tests and identify the remaining real-data
checks. A successful replay measures the suggested exit. A separate permitted
closed-loop trial must establish that an agent can take it.

## Code to inspect first

| Area | Starting point |
|---|---|
| Capture and recording | [GameEyes](../../src/bot_mmorpg/plugins/gameplay/game_window.py), [Teach Me](../../src/bot_mmorpg/plugins/gameplay/teach_me.py), [recording checks](../own_play/own_play.py) |
| Route memory | [Maze memory](../explore/maze_memory.py) and [packaging boundary](../explore/to_app.py) |
| App integration later | [Health bar](../../src/bot_mmorpg/plugins/gameplay/health_bar.py) and [no-input practice](../../src/bot_mmorpg/plugins/gameplay/run_mine.py) |
| Existing evidence and constraints | [Luanti results](../../docs/explore-engine.md), [own-play lessons](../../docs/own-play-lessons.md), [game permissions](../../game_profiles/permissions.json) |
