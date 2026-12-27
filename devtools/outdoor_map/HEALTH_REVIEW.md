# Check health before resuming the explorer

## Claude Code and the BOT command center

Review against the latest `origin/ultimate`. PR #435 fixed the first gap
under white digits. PR #436 brought in the PC walking screen and 90-second
teleport. The PC branch also tried two low readings in a row. Check this
implementation before bringing over any further PC changes.

1. Reproduce the old 33% reading on 70% and full bars. Check a 28.5% bar
   with one bright pixel four columns past the fill. It used to read 31%.
2. Check both startup paths. The map, skill icons and health must come from
   the same picture. An unreadable bar after retries, health below 30%, or
   a blank skill corner must prevent movement.
3. During walking, release keys at the first low or unreadable reading.
   Two consecutive lows stop the walk. Alternating low and missing readings
   must time out. Rock recovery still stops on the first unsafe reading.
4. Verify a fresh loss, menu, enemy or hidden bar cancels healing before the
   first character switch. Check the five-second wait after cancellation.
   A missing enemy or walking screen must break the count of clear sightings.

```bash
python -m pytest -q tests/test_outdoor_explore.py tests/test_outdoor_drive.py tests/test_survival.py tests/test_outdoor_health_audit.py tests/test_game_session_tools.py
```

Report the commit, failing case, file and line, and smallest fix. The BOT
command center owns merges. Keep live runs paused during review.

## PC session only, with the game closed

Use the existing saved full frames and an owner-confirmed calibration for
that exact resolution and layout. Keep everything under this checkout's
`.dev-data`. Make a JSON file using the exact filenames and the current and
maximum health you can read by eye. Omit unreadable frames or use `null`.

```json
{"00001.png": "12600/18000", "00002.png": null}
```

Replace the example run folder with the saved one.

```bash
python devtools/outdoor_map/health_audit.py --calibration .dev-data/game_sessions/calibration.json --pictures .dev-data/run/pictures --labels .dev-data/run/labels.json
```

The default needs no OCR package. Only after the owner approves a PC install,
try `rapidocr-onnxruntime==1.4.4` in a separate environment with the image
dependencies and repeat with `--ocr`. The comparison reads the middle of
the bar locally. It accepts a single valid fraction at confidence 0.90 or
higher. It never sends keys or changes the live reader.

## What to report

Send aggregate counts only. With the reported set, expect 92 pictures and
40 human labels. The other 52 cannot establish accuracy. For each reader,
report how many it read, how many it skipped and how many were within five
percentage points. Include `labeled_below_stop` so zero misses on zero low
examples cannot be mistaken for a pass.

| Counter | What crossed the threshold |
|---|---|
| `missed_stop` | Actual health below 30%, estimate at least 30% |
| `false_heal` | Actual health at least 50%, estimate below 50% |
| `missed_heal` | Actual health below 50%, estimate at least 50% |

These are reading errors. Several checks still stand between a reading and
an action. Investigate every missed stop, and check small bars separately.
A repeated error under the digits can fool two consecutive readings. Keep
the private frames, labels, calibration and model files on the PC. This
check alone never clears a live run or a change to combat permissions.
