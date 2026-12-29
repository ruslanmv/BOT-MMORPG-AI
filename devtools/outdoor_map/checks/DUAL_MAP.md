# One route, three views

**Use each view for the question it can answer.** This is an offline experiment with hand-annotated masks and candidate routes. It cannot infer cliff height, walkability or a safe descent from a dark line. No game controls or screenshots are included.

| View | What it contributes | When to abstain |
|---|---|---|
| Zoomed map | Compare routes around a lake or a possible terrain break. Mark roads as a weak preference. | Labels, pins, UI panels or an unknown floor obscure the route. |
| Minimap | Check current position and whether observed movement follows the route. | Lost tracking, inconsistent zoom or rotation, a teleport or a different layer. |
| Forward picture | Test the next opening with the [multi-view gap check](../../outdoor_obstacles/CORRIDOR.md). | The opening is narrow, unseen or disagrees with the first route segment. |

## Example for the Springvale view

Compare the bend on the lake's western side with a direct route through the blue area. Exclude water unless a crossing has been independently verified. Do not decide the player's footing from the arrow drawn over the lake. Mask the arrow, text, markers, notification banners and account details. If the origin is uncertain, first establish it in another view. Green shading or a curved dark outline could indicate a ridge, an ordinary slope or map decoration. Keep it as a cost until confirmed. The screenshot alone cannot establish that the same line survives at minimap scale.

## Test without a game

```bash
python -m pytest -q tests/test_dual_map.py tests/test_outdoor_corridor.py
```

[dual_map.py](dual_map.py) uses screen pixels with x right and y down. Supply a north-up minimap and large map for the same place and floor. Identify at least four distinct static matches such as shore bends and road forks. Fit a shared scale and translation on the first matches. Reserve the last for verification. The minimap origin is the player at (0, 0). The fitted anchors must surround that origin and be spread in both axes. Discard ambiguous landmark matches before fitting. Reject inconsistent bearings, missing anchors and errors over the chosen tolerance. Clear the fit whenever the map moves. The existing [pin tracker](../teleport.py) aligns large-map views, and [registration](../register.py) matches minimap views. Neither alone matches the two scales.

```python
# With devtools/outdoor_map/checks on sys.path and aligned development data
from dual_map import locate, choose
player = locate(mini_landmarks, large_landmarks)
choice = choose(player, routes, road=roads, possible_drop=contours,
                forbidden=water | known_cliffs | unknown, gap=scan_bearing,
                radius=body_and_alignment_margin_px)
```

Each candidate is a directed polyline with a unique name and an independently verified return option. All three masks are boolean arrays on the large map. The gap is a current world bearing in degrees clockwise from north. No proposal means no route recommendation. A route name is advisory and never a movement command. Recheck each new segment. For a corridor with position uncertainty, count the fraction of route pixels **near** a contour, so a one-pixel warning survives a wide safety margin. Even a single forbidden pixel within the margin rejects the route.

The 2 px fit tolerance, 15° heading agreement, 75% maximum contour cost and 10% maximum road discount are design values. Validate them on development data. Before extending the design compare identical starts with minimap only, both maps, then both plus the forward check. Measure false matches, repeated approaches, climbs per minute, new cells per scheduled minute, wrong returns and abstentions. Retain all failures. Require no additional unsafe approaches, lower climb rate and at least 90% of baseline coverage on unseen practice areas. A system that refuses every route fails.
