# Minimap navigator

For the owner's marked road from the Mondstadt bridge, use
[Test 01 from A to B](TEST01.md). It has a separate calibrated map,
one-way checkpoints and a reproducible offline replay.

Give the adviser one north-up world map centered near the player, one
minimap crop or gameplay frame, and the matching saved area. Run from
the project root with the project's Python environment.

```powershell
python devtools/outdoor_map/trail_navigator.py --world world.png --mini minimap.png --area .dev-data/game_sessions/memory/main-area1 --out .dev-data/trail-navigator
```

Open `navigator.html` in the output directory. Select a route, press
**Preview route** or move the slider. The inset shows the starting view.
The map animation interpolates over the path. It does not read the game
or predict time. The page embeds private map data. Keep it local.

- Use the memory stem for the area being tested. Both the JSON history
  and NPZ landmarks must be present. The default minimap radius is 100
  source pixels. Use `--radius` for another capture scale.
- Add `--to X Y` to choose a destination in the original world screenshot.
  The tool can snap to a nearby trail within four minimap pixels. It
  checks the approach for water or unknown terrain. Without a goal it
  offers up to three distinct destinations on the reachable network.
- Add one or more `--observe frame.png` arguments for later views in order.
  Inspect `observations` in `guidance.json` for directions on the first
  route. A failed plan returns a nonzero exit code. Discard old previews
  after a failure. Never use a saved preview as a current position fix.

### Using the adviser from the AI

```python
nav = Navigator(world_bgr, minimap_bgr, memory_stem)
destination = nav.plans()[0][-1]
# Each fresh walking frame, using the existing safety and obstacle checks
cue = nav.update(frame_bgr, destination, blocked=closed_cells, safe=can_walk)
```

The bearing is clockwise from north. A follow cue gives the next target
in saved minimap coordinates. A hold or arrival gives no bearing. Closed
cells are integer (x, y) tuples in the same area. Rebuild after a teleport,
a map rotation, zoom change or large position jump. The adviser does not
send input. The existing free explorer does not use it automatically.

### Attended line mode

`road_trial.py` connects the adviser to the bot's minimap, heading,
keyboard and survival controllers. It uses Route A from the private
preview and the matching main-area1 memory. It checks every segment
against the recorded graph. The selected line stays fixed while walking.
Run the check without input from the project root.

```powershell
python devtools/outdoor_map/road_trial.py --world world.png --mini minimap.png
```

In the authorized single-player helper session, `--live` starts the
300-second test from either endpoint. The forward camera is on by default.
Use `--fixed-camera` for the older keyboard-only Route A mode. The
separate `--camera-check` starts a 45-second partial check near the
line and requires a danger marker. Supply `--avoid-contact X Y` in
saved area coordinates for a previously observed danger. Turnarounds
for danger are always partial. `--stage --live` instead approaches the
nearest reachable endpoint on known trails and stops there. Each mode
checks the four party members at 98% or above before walking. Keep
the helper attended. Pause releases input. The output is local numerical
telemetry. See [Route A field results](ROUTE_A_LIVE.md).

The matcher uses SIFT, a RANSAC similarity fit and a check against the
world marker. Two distinct saved views must agree on the location.
The route graph uses consecutive samples up to four pixels apart,
cut at the start of each walk. A road edge costs its length and a
non-road edge costs 2.5 times its length. Dijkstra finds a connected
path. The follower holds the chosen branch between observations,
looks up to seven pixels ahead, and replans when obstructed or off
the line. A reverse trail can still lead to a ledge. Check the actual
view, combat, health and water before any future live movement.

## Design and test rules before implementation

This is an offline adviser for a fixed north-up map. Use the owner's
paired world map and minimap as development examples. Require agreement
between terrain landmarks on both maps and a saved local area. A colored
arrow or the beige road mask alone cannot establish location. Prefer roads
but allow a previously walked approach. Block water, unknown space and
recorded obstacles. Do not join walking sessions across a gap.

Require at least two distinct reachable destinations on the development
example and agreement within two minimap pixels between its small crop
and HUD. Check that the advice follows the line, updates after movement,
and stops for a missing fix, an unsupported destination, a broken trail,
a blocked route and arrival. Test these separately with synthetic graphs.
Use the full-resolution screenshots at the start and after the end of
the last trial as held-out checks of position only. The small corner
images saved during walking show controls and contain no minimap.
Freeze the code before those checks. Require an independent position
within five minimap pixels of the first and last walking steps respectively.
Never use simulated motion as evidence of live movement.

The design draws on [MapTrace](https://research.google/blog/teaching-ai-to-read-a-map/)
for connected paths and [Google Maps navigation](https://blog.google/products-and-platforms/products/maps/ask-maps-immersive-navigation/)
for turn previews and route tradeoffs. All matching and graph search run
locally. No external API or trained routing model is used.

## Frozen check

SHA-256 `67ef3a5e2f6134659a887121e8dafb2edf7e553a234441165618d53f993305c5`
over the concatenated raw files trail_navigator.py, trail_navigator.html,
bigmap.py, register.py and memory.py, in order. The held-out check uses
the default radius and the same minimap detector as the preview. It
tests recognition against the existing memory, which includes this walk.
It does not measure generalization to unknown locations.

## Results on 2026-12-31

The development crop matched 94 world landmarks and 91 features in
one saved view. The independent HUD matched 83 world landmarks.
The same-position assumption **failed**. The two saved coordinates
were 3.96 pixels apart, exceeding the two-pixel rule. Terrain shifted
relative to the character between the two screenshots. The movement
estimated independently through the world map differed from the
saved-area displacement by 0.052 pixels. This additional diagnostic
does not replace the original check.

| Route | Length including approach (minimap px) | Road share on trail | Simulated moves to arrival |
|---|---:|---:|---:|
| A | 105 | 91% | 81 |
| B | 48 | 79% | 38 |
| C | 68 | 59% | 55 |

During development, recomputing from the nearest point at every step
oscillated between two parallel tracks on two routes. Keeping the
selected branch fixed this in the simulation. One-pixel steps guided
by the follower reached all three destinations within two pixels.
An off-network destination was refused. All 21 navigation, route
and big-map tests passed. The three preview controls were exercised
with a local script and the page was rendered in a headless browser.

| Separate gameplay frame | Saved walking sample | Position error (minimap px) | Within 5 px |
|---|---:|---:|---|
| Before the trial | 1.6 s | 1.60 | Yes |
| After the trial | 299.2 s | 4.71 | Yes |

These are adjacent frames, so the error includes any movement before
or after the recorded step. This sample is small and the second error
is close to the limit. No live navigation result is claimed.
