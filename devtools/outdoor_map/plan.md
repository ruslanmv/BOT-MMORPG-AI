# Keep the route through a long fight

**Engineering plan for BOT-MMORPG-AI · Genshin Impact · one local player**

The first milestone is simple to recognize. A player heads toward a fork, fights for two minutes, moves to the other side of a hill and finishes facing backwards. The app should show where the player ended up, remember the intended destination and identify the correct next branch. If it cannot tell which path the player is on, it should say so and keep the last verified map intact.

Build a **local replay tool** for one outdoor area, one HUD layout and one team. Then add a passive live view. A useful map should work while the player handles combat. Test autonomous decisions separately in an offline environment where control is permitted.

Start with the [Claude Code assignment and checklist](README.md).

## Evidence behind the plan

Reviewed [ultimate at cfe151d](https://github.com/ruslanmv/BOT-MMORPG-AI/tree/cfe151d577715b946a97b5470efca9c0db347182). [PR 373](https://github.com/ruslanmv/BOT-MMORPG-AI/pull/373) is merged.

| Finding | Design consequence |
|---|---|
| In [real Luanti mazes](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/cfe151d577715b946a97b5470efca9c0db347182/docs/explore-engine.md#L288-L305), the explorer reached 19/20 destinations versus 6/20 without memory. It completed 10/10 blocked-route tasks. The text reports nine encounters. The [raw logs](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/cfe151d577715b946a97b5470efca9c0db347182/docs/explore-results/final-blocked-map.jsonl) show a positive wall counter in eight runs. Both counters are zero on 37105 and 37109. | Count task completion and actual recovery separately. For Genshin, record whether a fight occurred, whether it displaced the player and whether the app found the route again. |
| [Outdoor checks](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/cfe151d577715b946a97b5470efca9c0db347182/docs/explore-engine.md#L391-L412) confused nearby places 2.25% of the time against a 1% ceiling. The model called 49% of blocked directions open. | A single visual match is too weak to join routes. Require separate evidence of location and traversability. There is no Genshin score here. |
| The [Genshin profile](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/cfe151d577715b946a97b5470efca9c0db347182/game_profiles/genshin_impact/profile.yaml#L9-L18) puts the minimap at normalized x = 0.84, on the right. The requested HUD has it at top left. The HP region also needs verification. | Show the actual detected crops over one frame and save a per-layout calibration. Verify the active capture path uses it. Editing YAML alone is insufficient. |
| [GameEyes](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/cfe151d577715b946a97b5470efca9c0db347182/src/bot_mmorpg/plugins/gameplay/game_window.py#L308-L320) keeps a full-size frame. [Teach Me](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/cfe151d577715b946a97b5470efca9c0db347182/src/bot_mmorpg/plugins/gameplay/teach_me.py#L45-L51) uses 160×90 at 10 Hz in 50-frame blocks. | A two-minute fight spans about 24 blocks. Crop the HUD before shrinking. Carry state across consecutive blocks in one segment and break continuity at real gaps. |
| The [packaged explorer](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/cfe151d577715b946a97b5470efca9c0db347182/devtools/explore/to_app.py#L1-L31) is generated from a pinned maze version. | Leave the generated modules alone. Build a separate outdoor adapter with variable distances, directed paths and uncertainty. |

## One agent with two kinds of memory

Keep one stream of observations and one decision maker. The mapper keeps working during combat. Only the decision maker changes focus.

| Confirmed route map | Temporary encounter track |
|---|---|
| Stable terrain patches, landmark views, direction, level, verified junctions and paths, visited areas, intended target | Recent minimap alignments, uncertain positions, enemy sightings, camera turns, effects, damage and pickup events |
| Persist across fights and sessions under the same map version | Keep a bounded buffer. Preserve reliable observations and discard unsupported links after the fight |
| Admit a directed edge after observed traversal | Circling a monster does not create a road. A sighting is a time-stamped observation, never a permanent obstacle |

**What the player sees.** Use solid lines for verified paths and a dashed trail for tentative movement. Mark the last confirmed position, estimated location with uncertainty, planned destination and current mode. Show a short reason when guidance is paused. Never draw a straight connection across missing footage.

### Position tracking

1. **Calibrate from a fresh frame.** Find the minimap circle in the upper left and confirm it with the player. Calibrate HP, stamina, active character, skills and burst indicators separately. Store resolution, aspect ratio, UI scale, map orientation mode and layout version. Invalidate calibration if they change. When capture fails, discard cached full frames.
2. **Register the terrain.** Mask the circular border, player marker, compass, quest icons, moving markers and text. Start with OpenCV feature matching and a robust similarity transform on static terrain. Use translation only for a fixed north-up map at constant scale. In rotating mode estimate rotation separately. Use the player arrow for heading only after calibration. A stationary camera spin should move the map position by approximately zero.
3. **Keep the coordinate system honest.** Start with a local mosaic in minimap pixels. Estimate scale from overlapping patches and track confidence. Treat caves, cliffs, bridges and lower paths as distinct layers when evidence supports it. Keep ambiguous layers separate. Do not claim game-world metres or full-world coordinates without calibration.
4. **Build the graph.** Add a keyframe on confirmed progress, at a junction or at a distinctive landmark. Match candidates against the mosaic and a short sequence of scene views. Reject inconsistent motion and look-alike terrain. Only store traversed directions. A drop may work one way. Plan over confirmed edges using travel time, uncertainty and recent failures. Recommend an unvisited exit only when the agent knows where the junction is.
5. **Keep uncertainty visible.** Test registration quality using inlier count, spatial spread, residual error and the margin over the next-best match. Calibrate thresholds on development clips. If confidence drops, keep a separate local patch or mark position unknown. Never infer displacement from a held key alone.

### When enemies appear

| Moment | Decision | Map behavior |
|---|---|---|
| Exploring | Follow the chosen branch or recommend an unexplored exit. | Update verified terrain and routes. |
| First credible threat | Save the current junction, heading, route direction, next target, active level and recent landmark views. Keep this checkpoint through successive waves. | Start an encounter track. Suspend new permanent path links. |
| Fighting | Fuse tracked enemy boxes, enemy HP bars, incoming damage and visible combat cues. A nearby neutral creature alone should not trigger combat. | Continue minimap tracking when reliable. Treat target lock, camera shake, dodging and repeated circling as combat motion. Disable the walking stuck detector. |
| Burst or hidden HUD | Keep the encounter active through occlusion. An invisible enemy is not evidence of victory. | Increase uncertainty. Stop integrating motion when the terrain is unreadable. |
| Low HP or defeat | Prioritize a warning or retreat recommendation over attacking. Unknown HP stays unknown. Detect defeat, loading and the player's confirmed respawn. | A respawn at a Statue of the Seven or a teleport starts a new segment. Preserve the goal, never connect the two positions by a walking edge. |
| Fight appears over | Initially require two seconds of clear gameplay with no active threat cues. Reset that timer if another wave appears. | Find the current place again using several aligned minimap frames and independent landmark or sequence evidence. |
| Position verified | Replan **from the current position** to the remaining target. Skip a waypoint already passed if supported by the graph. | Keep well-supported map patches. Add no permanent shortcut through an uncertain fight. |
| Ambiguous location | Withhold guidance, show the top alternatives and ask for a landmark view. Stay paused if still uncertain. | Preserve the last confirmed graph. Never silently snap back to the pre-fight checkpoint. |

**Interrupt priority.** Stop, explicit takeover, focus loss, stale capture, menus, dialogue, shops, chat and co-op suspend guidance and map writes until explicit resume and fresh verification. In passive mode, ordinary player movement is an observation. A temporary effect hiding the HUD during valid gameplay can clear automatically once the HUD returns and the location is verified. Defeat and health risks outrank combat. Combat outranks routine exploration.

## Work in this order

| Milestone | Build and test | Exit condition |
|---|---|---|
| 1. Capture and calibrate | Replay a minute of walking, standing still, turning and opening a menu. Read synchronized minimap and HUD crops, timestamps, capture validity, session, segment and any available input labels. | Crops verified at supported UI scales, no stale frame reuse, no copied private UI during excluded intervals. |
| 2. Map one loop | Use the eight walks to build the minimap mosaic and directed route graph. Include both directions, a fork, a return and one misleading look-alike. | The same junction is recognized from both approaches, with no fabricated reverse path or movement from a camera spin. |
| 3. Preserve a route through combat | Manually mark combat start and end on recorded walks first. Compare freezing position, continuously writing all movement and the proposed temporary track. | The proposed method finds the right exit after real displacement and refuses an ambiguous match. This isolates mapping before training a detector. |
| 4. Detect enemies and protect the player | Add reviewed enemy boxes and encounter states. Track enemy identity across occlusions. Read HP, stamina, ready skills and burst status. | Test untouched sessions, including neutral NPCs, false alarms, low HP, multiple waves and defeat. |
| 5. Integrate the app | Add a local map view with confidence, event timeline, branch recommendation, explicit Stop and resume, and a private report. Run in no-input mode. | Complete a 30-minute passive replay within the latency and memory budgets. Validate all interruptions. |
| 6. Verify action decisions | In an authorized offline fixture, exercise movement, attack, skill, burst, dodge, team switch, healing, retreat, death and return. Recheck readiness after each interrupted action. | Demonstrate a full closed loop and compared baselines. Label the game and environment for every result. |
| 7. Expand | Add a neighboring area, then vertical paths, stamina-limited traversal, gliding, swimming and known teleports individually. | Each new capability passes a separate held-out test before expanding again. |

### Recording and model plan

- **Eight walks are a starting set.** Record the same fork outbound and inbound, a loop, deliberate wrong turns and recoveries, camera spins and repeated landmarks. Keep a few separate exploration sessions with unfamiliar branches. Retain the original recording before any trimming.
- **Five combat sessions** should use a consistent team at first. Include long multi-wave fights, knockback, camera rotation, bursts, enemies leaving view, low HP and the return to walking. Capture the route before and after each encounter. Count independent encounters and rare actions. The [generic own-play check](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/cfe151d577715b946a97b5470efca9c0db347182/devtools/own_play/own_play.py#L158-L170) expects at least three usable recordings and 25 useful minutes per lesson. Eight short walks alone may fall short.
- **Label efficiently.** Propose boxes locally, propagate tracks and have a person correct low-confidence examples. Label threat onset, still fighting, hidden HUD, clear, defeated, loading, first trustworthy location, correct branch and unknown. Include hard negatives such as friendly characters, red scenery and a quiet interval between waves. Keep raw recordings and sensitive identifiers private.
- **Compare simple methods first.** Begin with minimap registration, graph search and explicit rules. Use the existing [multi-action trainer](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/cfe151d577715b946a97b5470efca9c0db347182/src/bot_mmorpg/plugins/ai_training/mmorpg_trainer.py) for held keys versus taps and camera actions. Compare a compact detector plus a causal temporal model against instantaneous threat detection. Add a learned place descriptor only if landmark matching fails on the development set. Separate a proposed command, an observed player action and its visible outcome.
- **Hold out complete sessions and locations.** No neighboring clips from one fight in different splits. Keep training, calibration and evaluation areas separate. Freeze the configuration, model hashes and test list before scoring. The proposed evaluation requires additional independent encounters if the initial recordings cannot supply them.

### First capture schedule

Use the first pilot to check data quality before collecting hours of footage. Treat all examples below as development material. Reserve the scored encounters separately.

| Recordings | What to include | What the clips reveal |
|---|---|---|
| Walks 1–2 | Walk A to B, then B to A along the same road. | Landmark recognition from both directions. |
| Walks 3–4 | Approach one fork twice, choosing a different exit each time. | Whether the goal changes the next branch. |
| Walks 5–6 | Complete a loop and a wrong turn with a deliberate return. | Repeated places and graph repair. |
| Walks 7–8 | Stop, rotate in place, then pass similar landmarks with different backgrounds. | Camera motion mistaken for travel or a false place match. |
| Fights 1–2 | One short interruption and one sustained fight that ends off the original road. | Whether preserving the old position is sufficient. |
| Fights 3–4 | Two waves with a quiet interval, then a fight with HUD obstruction and a change of heading. | False victory detection and recovery after missing observations. |
| Fight 5 | Low HP, retreat and re-entry. Use an existing defeat clip or an offline fixture for the respawn case. | Health-state priority and map discontinuity. |
| Exploration sessions | Take new branches, return to a known area, then revisit it in another session. | Whether the local map survives a restart and recognizes new terrain. |

**Smallest useful annotation.** For each interruption record the session ID, fight start, clear time, first readable HUD time, last verified landmark before combat, independently verified location and level after combat, intended goal, acceptable next exits, and any gap or loading event. Give the mapper the selected goal and only the two encounter boundaries from the annotations. Keep all answer labels in the scorer. A second reviewer should resolve disputed landmarks before scoring. Include no-go cases where there is not enough visual evidence to resume.

### Implementation and performance

| Area | Proposed change |
|---|---|
| Recorder | Define an opt-in, versioned sidecar for saved frames first. Later integrate it with `plugins/gameplay/game_window.py` and `teach_me.py`. Respect focus, typing, privacy and deletion rules for all crops. Preserve old dataset compatibility. |
| Prototype | Create `devtools/outdoor_map/` with calibration, registration, graph, encounter tracker, replay and scoring modules. Keep private datasets outside Git. Move validated components to a separate app plugin. |
| Runtime | One capture source. Start with 10 Hz for visible threats and health, 5 Hz for minimap registration and 1 Hz plus events for route planning. Keep a latest-frame queue for inference, a bounded history for recovery and a separate lightweight event log. Reuse image features. Drop stale results by frame ID. |
| App safeguards | Reuse [practice mode and the Stop key](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/cfe151d577715b946a97b5470efca9c0db347182/src/bot_mmorpg/plugins/gameplay/run_mine.py#L599-L675), [health calibration](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/cfe151d577715b946a97b5470efca9c0db347182/src/bot_mmorpg/plugins/gameplay/health_bar.py) and the existing input cleanup. Add an independent watchdog and a final focus, freshness and deadline check. Measure input release separately from window shutdown. |
| Developer evidence | Export a local JSONL trace, confirmed graph, temporary tracks, versioned calibration, hardware profile and scorecard. Store no chat, account IDs or raw game images in the public PR. |

### Optimize the work per frame

Use one timestamped capture for every component. A 1920×1080 RGB frame is about 6.2 MB. Keeping two minutes of raw full frames at 10 Hz would take about 7.5 GB. Keep the full image only long enough to make each crop. For example, a 30-second buffer with 160×90 RGB at 10 Hz and a 256×256 grayscale minimap at 5 Hz holds approximately 23 MB of raw pixels before overhead. Send older evidence to a bounded, privacy-filtered local log. Retain sparse verified landmarks for longer fights. Cap tile count, evict inactive tiles to disk and save the graph atomically.

Prioritize capture health and the Stop path. If time runs short, postpone background graph optimization and landmark archiving before reducing hazard monitoring. Profile capture, cropping, inference, alignment, graph updates and UI rendering separately. Compare the same recording with the mapper off, tracking only, and the complete pipeline. Measure both gameplay frame rate and mapper latency on the intended PC.

## Comparing the three strategies

Give each approach the same goal, frame timestamps, HUD crops and starting graph.
Keep the registration algorithm, post-fight verification rules and scoring code
fixed. Change only how combat movement affects position and the persistent map.

| Strategy | During combat | After combat |
|---|---|---|
| Freeze | Keep the last verified pose and ignore new motion. | Start matching from the saved pose. |
| Write continuously | Apply each accepted local motion estimate to the working map and graph. | Match from the updated pose and count every unsupported link already written. |
| Temporary track | Update a temporary pose and its uncertainty. Keep the confirmed graph intact. | Verify the new location and replan. Discard unverified links. |

1. Freeze the configuration before scoring. For each held-out area, construct
   its starting graph from separate survey walks without tuning on them. Restore
   the same snapshot before each trial. Keep unsurveyed exploration as a
   separate test.
2. First isolate mapping. Deliver human-marked combat start and end events to
   all approaches only when replay reaches those timestamps. These events
   are supplied inputs for this comparison. Later repeat with predicted events
   and report end-to-end performance separately.
3. Keep the reference landmark, level, valid exits, displacement class and
   HUD readability times in the scorer only. Never read a future frame or
   carry discoveries across scored trials.
4. Start the recovery timer at the later of the annotated final wave ending
   and the first readable post-fight HUD. Score the first confident guidance.
   A wrong first exit stays a miss. Count no decision within five seconds as
   a miss on a resolvable trial. Score ambiguous trials separately and require
   zero confident branch suggestions while ambiguity remains.

## Proposed acceptance tests

These are engineering targets to agree before implementation. They are not measured Genshin results.

| Test | Proposed gate |
|---|---|
| Post-combat position and branch | On 20 unseen, independently annotated encounters, at least 16 correct location, level and next-branch decisions within the five-second recovery window defined above. Include at least ten fights lasting 90 seconds or more. Report the long-fight subset separately. Missing decisions count as misses. Preselect ten cases where the player ends on a different path. Report the displacement subset separately. |
| False connections | Zero incorrect permanent links in the 20 replay trials and zero walking links across ten separate death, teleport or loading cases. Also test confusing nearby landmarks. Report counts and uncertainty. |
| Value of the extra tracking | On the same recordings compare correct decisions, time to recover and false joins against both simple baselines. Require at least four more correct decisions than the stronger baseline with no increase in false joins before claiming an improvement. |
| Enemy recognition | Encounter-level precision and recall at least 90% on a separate set with 30 or more encounters. Count a detection once per fight. Report spurious alerts per hour of peaceful play and false clears during active waves. |
| Protection | Zero false declarations of death from a hidden HP bar. Zero action recommendations during blocked UI, focus loss or stale frames. No automatic resume after a manual stop. |
| Runtime | On declared hardware, p95 capture-to-threat decision at most 100 ms at 10 Hz. Measure dropped frames, queue depth, peak memory and growth over 30 minutes. In the offline action harness, target p95 Stop-to-neutral below 100 ms and record worst case. |

Use **replay** to score recognizers, map consistency and the next branch that should be suggested. Use **closed-loop trials** to score whether a character actually took the branch and reached its destination. No recorded video can prove that a new sequence of controls works.

### Example scorecard entry

An illustrative record might say that a fight starts at 00:08 at the fork, the HUD disappears at 02:06, and the map becomes readable at 02:10. The player is now at the lower bridge. If the final wave ends by 02:10 and the correct next branch is displayed at 02:12, recovery took two seconds. If the app drew an unsupported connection from the fork to the bridge, the map integrity test still fails. When the evidence does not distinguish the two levels, staying paused is the expected behavior on a separately labeled ambiguity trial.

## Permissions and privacy

The [repository profile](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/cfe151d577715b946a97b5470efca9c0db347182/game_profiles/permissions.json#L117-L127) inherits local recording, training and inference, marks simulation and publishing off, and marks execution owner-only. [The PC guide](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/cfe151d577715b946a97b5470efca9c0db347182/docs/pc-control.md#L39-L51) warns that automated play can put an account at risk. Owner settings are local app controls and do not grant publisher authorization. This plan needs neither elevated privileges nor PC input switches to process saved recordings. Keep Genshin testing local and observational. Use a permitted offline environment for autonomous control. Stop on blocked input or capture. Do not bypass protections.
