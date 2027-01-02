# Reproduce Test 01 from A to B

Start at the repository root in the Windows worktree that holds the private
inputs. Use Python with NumPy and OpenCV including SIFT. Use the existing
game environment for live input. The public checkout contains code, tests
and a numeric trace. All player files stay on the PC.

## Check the code offline

```powershell
python -B -m pytest -o addopts= -q tests/test_trail_navigator.py tests/test_road_trial.py tests/test_route_walk.py tests/test_bigmap.py tests/test_travel_camera.py tests/test_temple_route.py tests/test_combat_focus.py tests/test_red_arrows.py tests/test_survival_engine.py tests/test_survival_recovery.py
python -B devtools/survival/check_560.py
python -B devtools/survival/check_target.py .
```

Expect no test failures, 560 cases with zero safety failures and at most
136 handoffs. The 60 additional simulated encounters must all clear with
walking afterward and no losses or false wins.

## Check this PC's inputs

Keep these under the ignored `.dev-data` folder. Keep the unmodified
[52-point trace](routes/mondstadt_thousand_winds.json) in the repository.

| Relative to .dev-data | Input |
|---|---|
| trail-navigator/temple-map.png | Clean north-up world map showing the corridor. The owner's capture is 1920 pixels wide with the UID strip excluded. |
| trail-navigator/temple-drawing.png | Original 881 by 491 red route drawing. |
| trail-navigator/temple-mini.png | Original north-up minimap at the known landmark near the bridge, radius 100 source pixels. |
| game_sessions/memory/main-area1.npz | Saved walking landmarks for the reference minimap. |
| game_sessions/calibration.json | Confirmed live HUD and fixed north-up minimap crop. |
| trail-navigator/guidance.json | Saved Route A from [the navigator](NAVIGATOR.md), used only for the approach from that trail. |

```powershell
python -B devtools/outdoor_map/temple_session.py preview
```

This checks all three registrations and validates the terrain to B.
On the original files, expect 100 interpolated points, stops 0 and 99,
1,372 / 86 / 56 inliers, and less than one pixel of disagreement.
A missing map, changed drawing, weak position or blocked line stops the run.
Do not reuse the calibration after a map zoom or rotation change.

## Replay a local trial

```powershell
$trial = Get-ChildItem .dev-data/trail-navigator -Directory -Filter 'trial-*' |
    Sort-Object Name -Descending | Select-Object -First 1
python -B devtools/outdoor_map/temple_session.py replay --trial $trial.FullName
```

Select the appropriate Test 01 folder if a newer experiment exists.
The replay uses `walk.jsonl` and `result.json`. It rechecks position,
camera angles and arrival against the original trace. It cannot
reconstruct missing frames. Add `--meetings PATH` for aggregate bar and
arrow counts on the owner's existing private encounter pictures.
To compare the old Route A patrol at three simulated mouse gains, run
`python -B devtools/outdoor_map/check_camera.py PATH_TO_OLD_WALK_JSONL --replay .dev-data/trail-navigator/guidance.json`.

## Attended solo test

Use only the owner's enabled Genshin helper on this PC. Check game
readiness, no other driver, four party readings at least 98%, a clear
walking HUD, no enemies at launch and a safe road ahead. Close the world
map manually before launching. The controller does not change zoom or
pitch. The helper must already be running. Never start a second driver
to recover the first.

```powershell
python -B devtools/outdoor_map/temple_session.py stage --live
```

Skip staging if already within four minimap pixels of A on the clear side
of the road. Staging can return along the first leg from B, or follow
the saved approach trail to A. Check for a safe finish and the word
`staged`. Verify that the lamp and fence are clear of the character.
The approach is separate and never counts as a successful test.

```powershell
python -B devtools/outdoor_map/temple_session.py walk --live
```

The survival controller checks enemy bars and red arrows every fresh
observation. It takes control during combat. After safety returns,
two agreeing observations are required to resume the same leg.
The test stops at B, on loss of control or terrain clearance, or at
300 seconds. A fight can require extra time to finish safely. If the
guard requests a handoff, inspect the screen before taking any action.
The script does not record a video, spend resources in menus or publish
anything. Leave the game in a safe paused state when finished.

Read the printed result. A normal process exit only means the runner
finished. Require `passed=true`, `finish=safe`, both checkpoints, and a
successful numeric replay. See [the criteria and failures](CAMERA_FOLLOW.md).
A quiet run does not demonstrate combat. Do not extrapolate this first
leg to the full temple route.
