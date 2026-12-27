# Claude Code handoff — finding the route after combat

**Status** · Design only. Start with replay of saved observations from one area.
The [engineering plan](plan.md) covers the Genshin Impact use case, recording
schedule, comparison methods and proposed acceptance tests.

## Start here

Paste this assignment into Claude Code in a checkout containing this handoff.

> Read `AGENTS.md`, `CLAUDE.md` and `devtools/outdoor_map/plan.md`. Check the
> current branch against `origin/ultimate`. Preserve the working tree and use a
> separate feature branch for implementation. Implement milestones 1–3 as a
> local replay tool in `devtools/outdoor_map/`. Write the evaluation protocol
> and fixtures first. Compare all three strategies on identical observations.
> Include a successful route recovery and a case where refusing to guess is
> correct. Return the commands, changed files, test output, comparison table,
> failures and missing evidence. Keep real player data local. Do not send game
> input, change permissions, train a model or edit the frozen Luanti explorer.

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
