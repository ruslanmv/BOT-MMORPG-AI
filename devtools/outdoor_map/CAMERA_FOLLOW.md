# Forward view on Route A

## Pass rules set before testing

Keep the existing route and safety limits. Test camera heading against
the direction the character actually travels over the following 1.5 s
(minimum displacement 2 minimap pixels, same leg, uninterrupted walking,
gap between samples at most 1 s). Use the camera reading before each
command. Report the proportion within 30 degrees, median error, backward
commands and standing turns. A smooth view also needs visual review.
The compass alone cannot tell if a tree blocks the shot.

* Replay the last 300 s patrol with the original positions, a simulated
  camera starting at the first observed heading and turns at 85%, 100%
  and 115% of requested yaw. Round to three degrees and add alternating
  three-degree errors. Require at least 80% within 30 degrees and median
  error at most 15 degrees for each gain. Count all eligible samples,
  including the old reversal times. This checks camera logic only.
* Test bends, compass wrap, jitter, reversals, unconfirmed mouse input,
  dry headings during turns, stale frames and starting away from the
  line. No walking correction over 15 degrees, no pitch or zoom commands.
  Repeat the 560 survival cases with no safety failures and at most
  136 handoffs.
* If the game and party are ready, do a separate 45 s camera check
  along the same trail toward its north end, starting within four pixels
  of the line, all four party readings at least 98%. Keep the recorded
  danger buffer. No video. Require a north turnaround and walking back,
  at least 30 eligible measurements, the same heading thresholds, no
  backward commands, at least 90% of fixes within five pixels, safe
  finish and no stalls, climbs, losses or handoffs. This is separate
  from the five-minute endpoint trial. A partial crossing never counts.

Frozen camera replay SHA-256
`6ae932132194f355b8699fb93ee4ad47064f56e3f1def1512b1d8682ca714b6e`.
Same order as [the previous patrol](ROUTE_A_LIVE.md), prefixed by
travel_camera.py, camera.py and check_camera.py under outdoor_map.

## Additional Test 01 requested during development

The owner supplied the original red line to Thousand Winds Temple.
Check the 52 saved vertices against the drawing and measure the map
scale from the north-up minimap and clean game map. Require agreement
between three independent registrations to within two minimap pixels
at both ends. Test localization at the start using saved landmarks.
Test ordered A through H and a missed checkpoint before live use.

Do a separate one-way development attempt from A on the marked route
with the same camera and safety limits. Approach A first if needed.
Report the furthest consecutive checkpoint within 4 minimap pixels,
distance from the drawing and actual camera measurements. Require
all eight in order within 300 s, no help, no losses, no teleport, no
stalls, no climbs, safe finish and the camera and distance thresholds
above. Stop for combat displacement, missing location or a blocked way.
Keep the original multi-run release criteria separate.

## Camera results

The prior patrol had 265 of 881 eligible views within 30 degrees
(30.1%, median 91.9 degrees) and 377 backward commands out of 957.
The first simulation scored 92.4%, 95.5% and 94.4% respectively,
with medians of 9.9, 9.4 and 9.1 degrees. 38 navigation tests and
560 safety cases passed with 135 handoffs and no safety failures.

**First live check failed the camera criterion.** At 45.15 seconds,
67/88 samples (76.1%) were within 30 degrees. Median 9.4 degrees.
Two stationary pans, 99 walking commands, none backward. All 102 fixes
within 1.67 px. One unclear frame and no safety incident. The view
jumped between 12 and 75 degrees while steering near a short zigzag.

For the next development check, limit correction of the steering
estimate to three degrees per sample after applying acknowledged yaw.
Retain the original measured camera for scoring. Look through very
short zigzags only on a dry chord within two pixels of the trail.
Keep all criteria unchanged. Test compass wrap and jumps, zigzag
steering and rejection of shortcuts. Same hash order, SHA-256
`c76b9f7d8aef8f63aff31a9b4678bc2076b02d3b1f562ce9e1f0a3803b09db34`.

The revised replay gave 90.2%, 93.9% and 93.1% with medians of
10.4, 9.1 and 9.2 degrees. 40 tests passed and the 560 safety cases
had no failures. **Second camera check passed** at 45.26 seconds.
74 of 84 within 30 degrees (88.1%, median 8.6), 101 walks, none
backward, two standing turns, largest walking adjustment 10.78 degrees.
All 104 fixes within 2.41 px. One dry-heading wait, seven unclear
samples, no stalls or safety incidents. Both short checks remain
ineligible for the full five-minute crossing result.

## Owner-selected shorter A to B trial

Before live Test 01, the owner requested a simpler first leg with
combat and enemy detection active. Use original checkpoint A at
(373, 251) and B at (463, 315). Require both in order, within four
pixels, and retain every other live criterion above. The separate
approach is excluded. No early turn around enemy sightings. Use the
existing survival engine at every observation. Check for red bars
and arrows on synthetic frames and the absence of both on an empty
scene. Require the navigation, combat and safety tests to pass. Report
live sightings and attacks separately. A quiet walk cannot show a kill.

The 52 reference vertices coincide with the red stroke. The registered
map, minimap and drawing agreed within 0.69 px. The full A to H route
failed the dry-terrain preflight near H. Do not treat A to B as an
end-to-end result. The first 100 interpolated positions cover A to B.
SHA-256 in the camera order, prefixed with outdoor_map/temple_route.py
and outdoor_map/routes/mondstadt_thousand_winds.json,
`30934724ade56cc9136cab71f657d1cd8ff7e462b067bf30f10127772d097682`.

173 checks passed, with 560 safe survival cases and 60/60 simulated
encounters cleared with walking afterward. The approach reached A
in 15.46 s. **First A to B attempt failed** after 4.05 s at A only,
without stalls, injury or threats. The raw heading moved from 99 to
90 degrees while forward motion bent southeast. The camera feedback
guard stopped the walk after repeated apparent misses.

For a new development attempt, subtract clean map brightness from
the corresponding rays in the minimap before measuring the 90-degree
view cone. Require synthetic checks against bright ground, compass
wrap and a missing cone. Re-stage from the same trail, score from A,
retain all thresholds and rerun the previous suites. SHA-256
`538f505b362380aa9cdb858ac998759136319793a58a4b13e479fcf9efb9beca`.

179 tests and the two simulation suites passed. **The second live
attempt failed** with a climb at 3.03 s and a handoff. The character
was on a low lamp by a fence, within the accepted start radius. The
session verified the scene, released the post and returned to the dirt
road before the next start. There was no death or threat.

New development attempt from the clear side of A. Use distance from
the edge of the road to pick a smoother steering line at most three
pixels from the original, checking terrain. All scoring remains on
the original drawing, including A and B. Use the same live thresholds.
Check clearance on the synthetic road and reject blocked alternatives.
The separate staging mode now targets the road interior within two
pixels and labels its destination A. Repeat navigation and safety
checks. Frozen SHA-256
`6cd9a7e84ec8c194fe6a9e001e279c5097882063bf31e7a41a03982dd0bab728`.

## A to B result on 2026-12-31

**Passed once on the third attempt.** Elapsed 36.84 seconds. Checkpoint
A was 2.19 px away at the first observation. B was 3.29 px away at
arrival, then 2.72 px after release on a separate fresh minimap fix.

| Measurement | Result |
|---|---:|
| Positions within five pixels of the drawing | 94/94 |
| Median and maximum distance | 2.04 and 4.23 px |
| Camera within 30 degrees of measured travel | 84/86 (97.7%) |
| Median camera error | 4.3 degrees |
| Largest yaw command while walking | 8.7 degrees |
| Walking commands / backward commands | 93 / 0 |
| Longest wait for two points of progress | 1.54 s |
| Unclear samples | 3 |
| Stalls, climbs, losses, handoffs, teleports | 0 each |
| Live enemy signals, strikes, confirmed wins | 0 each |

Combat and enemy detection were on. No enemy was seen during the
successful leg. The detector found a bar or arrow in 181 of 209
saved encounters. Of 835 pictures, 265 had a bar signal, 285 an
arrow signal and 95 both. These are counts of signals on selected
pictures, not labeled accuracy. All 60 simulated combat cases cleared
the encounter and resumed walking without a loss. A live fight on
this leg and the longer temple route remain unverified.

One local frame during the bend showed the road ahead. No video
was recorded. The test measures horizontal framing only. The game
keeps its existing camera height and zoom. This test cannot establish
the quality of an entire recording. See [the reproduction guide](TEST01.md).
