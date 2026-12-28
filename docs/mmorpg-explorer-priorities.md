# What the explorer should learn next

Start with a trip people can check. Leave a known landmark, reach an unseen
junction, handle an interruption and return to the landmark. A walk that
ends in a dead end, repeats old ground or needs help must count in the score.

## What the repository shows

At `286b497`, [the overnight report](../devtools/outdoor_map/LIVE.md#the-first-night-alone-2026-12-2728-owner-asleep-exploring-only-no-fighting)
records six Springvale runs with one new square between them and 35 failed
teleport attempts out of 41. Several fixes landed during that night. Replay
those failures against the current code before treating the old rate as
current. The same report records injuries between runs. Reaching safety
and recognizing exhausted areas are prerequisites for longer trips.

The [local planner](../devtools/outdoor_map/explore_live.py) already rewards
road-colored directions and road endpoints. After a minute without progress
the driver also follows connected road pixels. The [practice trial](../devtools/outdoor_map/checks/ROAD_TRIAL.md)
separates camera alignment from a stronger preference for roads at departure.
The early preference reached 76 cells against 77 with corrected steering
alone. Keep it in practice and prioritize return routes and area selection.

## Follow-up to #454 · what Claude Code should prepare now

**Start with item panels.** The [four checks and exact commands](../devtools/meeting_review/QUICK_START.md)
use the existing PC sessions. Continue with the encounter reviewer while inventorying
full frames. Both use local pages. Keep the overnight recordings private and intact, with new recording
paused. Report totals and free space before proposing any archive or cleanup.

The [night log](../devtools/outdoor_map/LIVE.md) shows 75 and 77 new squares in
five minutes each, a best of 89, and sideways readings of 6–12% from 06:12
to 06:29 UTC. The PC reports 72% earlier. Camera readings and the #454 count of
non-W commands are different measures. Keep zero-yield starts in the denominator.
Summing all 91 logged starts gives 2,770 new squares and 19 zero-yield starts.
The [night script notes](../devtools/outdoor_map/night/README.md) report 2,658.
Reconcile run IDs and reporting windows before comparing rates across versions.

- **No new destination.** Separate a rejected panel, no quiet pin in view, a locked
  destination and a failed arrival. Keep the quiet list after three characters
  went down following the dangerous arrival. A quiet name still needs a fresh
  arrival check. A region name alone is insufficient. Stop with a reason when
  safe routes run out. List missing waypoints by potential new reachable areas
  for the owner to consider. Map panning is already optional and requires
  a separate local approval of helper v5. This review grants no approval.
- **Rocks and ledges.** A successful recovery can hide repeated climbs. Count
  climbs per minute, time lost and damage around each detach. The first
  [cliff evaluation](../devtools/edge_eyes/README.md) failed at 10.1% false
  alarms against 10%. Preserve the result and used worlds. The
  [offline gap proposal](../devtools/outdoor_obstacles/CORRIDOR.md) looks for
  evidence on both flanks of a possible exit. Compare alternative paths in the
  [two-map experiment](../devtools/outdoor_map/checks/DUAL_MAP.md) after confirming
  scale and position. None of these checks can certify height or depth.
- **Keep prior failures visible.** Faster rock recovery, the replacement bar
  reader, wider rock memory and earlier area exits lack evidence for enabling
  them. Keep the Treasure Compass, combat, pickups and chest actions off during
  this review. Prepare the existing demo recorder only if suitable aligned
  footage is missing and storage has been resolved. No depth download or cloud
  processing is needed for this work.

## Recommended order

| Priority | Work | Evidence to collect before expansion |
|---|---|---|
| 0 | Preserve stop, focus and takeover. Give only one controller authority to move. Freeze route learning if the HUD or position is uncertain. Distinguish a planned timeout from the owner's Stop. | Simulate focus loss during a turn, an unreadable bar during retreat, defeat and a menu during pickup. Stop must release keys immediately. No unapproved interactions. |
| 1 | Fix stale movement after turns. Then choose a reachable new junction and remember the way back. Mark failed links, try an alternate branch, and stop with a reason when every reachable branch is exhausted. | On matched seeds report return success, new cells per scheduled minute, wrong links, stalls, water time and interventions. Include repeated visits to depleted maps. |
| 2 | Finish item recognition in observation mode. Keep chests separate because they can trigger encounters. Verify that inventory changed before crediting a pickup. | Resolve the disagreement between [the guide](../devtools/outdoor_map/AUTOLOOT.md) and [the checker](../devtools/outdoor_map/prompts.py). The guide asks for 100 item examples. The checker accepts 20. Use at least 95 correct out of 100 held-out items and zero false presses on at least 30 non-items, including dialogue, shop and waypoint prompts. Test chests separately. |
| 3 | Review defensive reactions separately from starting a fight. Resume the interrupted goal only after matching the last reliable junction. | Check 20 real enemy level readings privately. For initiating combat retain the [bar and encounter checks](genshin-survival-mode.md), including 50 distinct encounters and 10 proposed fights. Reject any proposal against a strong enemy or group. Track damage, failed retreats and successful route resumption. |
| 4 | Try a short detour for a visible drop after a win, then plants. Save the original goal, cancel on danger, avoid an uncertain interaction and return to the route. | Compare verified items per minute and successful returns against collecting only items already in reach. Include wrong icons and unreachable drops. |
| 5 | Run the same landmark task on a private Veloren server where automation is permitted. | Use the same planner, stop rules and metrics. Report the second game's results separately, including failures with unfamiliar terrain. |

## One agent with a replaceable game interface

- **Per game**, describe the minimap orientation and scale, camera response,
  health and stamina indicators, interaction icons, key bindings and permitted
  actions. Missing signals stay unknown. Keep recordings and weights local.
- **Shared navigation** keeps a graph of recognizable places and directed
  transitions. Store visual landmarks, elapsed time, last confirmed traversal,
  failures and risk. A descent does not prove a return path. Recheck a known
  edge when an obstacle or threat appears. Do not bridge a teleport or a
  period of lost tracking with an invented walking edge.
- **Choose a route** by rejecting unsafe choices first. Use shortest travel
  time plus measured recovery cost over proven links. At the edge of the map,
  prefer reachable new terrain with a return option. Road color breaks ties.
  At a dead end backtrack to the last branch with an untried exit.
- **Keep decisions cheap.** Run safety checks on every fresh observation,
  update steering after a turn, and replan only at a junction, a new hazard
  or a lack of progress. Save sparse keyframes. Label a failed move as a wall
  only with reliable position and no turn, fight or menu in the interval.

## Next practice test for Claude Code

Add a fork with a tempting dead end, a one-way drop, and a return path that
becomes blocked after a simulated encounter. Replay a second visit from the
same saved map. Compare the current explorer to the graph planner on identical
seeds and budgets. Record the route and reason for each failure. Require
better return success with no false links or additional unsafe moves before
expanding. Keep real-game actions off during evaluation.

## Research leads

[Wild Visual Navigation](https://arxiv.org/abs/2404.07110) motivates learning
traversability from observed motion. The [screen-only navigation pilot](https://arxiv.org/abs/2602.18981)
provides a simple visual baseline. [Lumine](https://arxiv.org/abs/2511.08892)
separates fast control from less frequent reasoning. Each has a different
evaluation setting. Their results do not establish this explorer's accuracy.
