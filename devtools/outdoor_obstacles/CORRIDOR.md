# Find a possible way around a wall in a recording

[PR #463](https://github.com/ruslanmv/BOT-MMORPG-AI/pull/463) reports 21 climbs
with the old advice and 6 without it in one counted pair. The comparison
stopped early. Keep the live option off. This prototype runs offline and
sends no input.

[Advice](advice.py) already scores three rays, 45 degrees left, straight and
45 degrees right. The explorer rounds rejected rays to eight compass directions
and reduces their scores. [Scan](corridor.py) instead asks which opening has
evidence on **both sides**. It can reuse a camera sweep already in a replay.
It needs no new model, demonstrations or cloud service for its synthetic check.

## Run now

From the repository root with the usual test environment run

```bash
python -m pytest -q tests/test_outdoor_corridor.py
```

With a simulated rock ahead, equal openings on either side and the goal
alternating between 359 and 1 degrees, six independent choices switched sides
five times. Reusing the scan switched sides zero times. A new veto still forced
a change. These are designed test cases. They cannot establish fewer climbs.

See the [large map and minimap comparison](../outdoor_map/checks/DUAL_MAP.md) for a
second offline check that compares this bearing with candidate routes.

## Use on private development footage

Feed only aligned frames from the same map and layer. Supply a corrected camera
bearing in degrees clockwise from north, a reliable minimap position and the
original capture time in seconds. Use a fresh scan after a teleport, loss of
tracking or a map change. Skip held-out footage.

```python
# With devtools/outdoor_obstacles on sys.path and an existing Advice instance
from corridor import Scan

scan = Scan()
for frame in replay:
    proposed = scan.suggest(
        frame.t, frame.at, frame.camera, eyes.advice(frame.bgr), frame.goal,
        excluded=frame.unsafe_headings,
    )
    if frame.confirmed_failed_way is not None:
        scan.reject(frame.at, frame.confirmed_failed_way)
```

The example shows the interface for a local replay adapter. A steps log alone
lacks the three visual scores. Never invent them or count a duplicated frame as
another observation. Record a failure only where the actual attempted direction
failed. Pass excluded compass headings for water, ledges and other hazards,
or an empty list if independently checked and clear. Pass `None` if unavailable.

For a simple sweep use two different frames each at −15, +15 and 0 degrees
relative to a fixed heading. Each proposed bearing and both 15-degree flanks
need at least two low scores within three seconds at nearly the same position.
An unknown or unsupported gap gives no proposal. A confirmed failed heading
is avoided within 12 minimap pixels for 45 seconds. These design values need
calibration. Angular support cannot measure wall distance, physical clearance,
slope or a safe return. A single fixed view is insufficient.

Before considering any control change, compare replay coverage, abstentions,
missed hazards and switches at the same forks. Untried directions have no
observed outcome. Test actual traversal in matched simulated rock fields
including narrow gaps, dead ends, cliffs, camera error and a clear-field
control. Predeclare the climb, coverage and safety rules before running.
