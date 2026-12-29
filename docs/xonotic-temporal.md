# A vision and control engine for Xonotic Team Deathmatch

**Design and research prototype for [BOT-MMORPG-AI, ultimate at 573a153](https://github.com/ruslanmv/BOT-MMORPG-AI/tree/573a153126bd86008934ad85687f8430e8654cff/devtools/xonotic_fighter)**

The first objective is to beat the stronger of two simple players in offline 3v3 matches while keeping damage to allies below the project's limit. Start with a player that can answer three questions on each frame. Is this a playable view? Where are the players, and which side are they on? Is the current evidence strong enough to fire?

**Recommendation.** Keep a fine spatial detector for the current image. Add a smaller recurrent network that remembers movement, then require fresh visual confirmation for every firing decision. Retain the existing movement policy for the first comparison so changes in results can be attributed to vision and aiming. Test a learned movement policy later.

The included Python files implement the network, a controller that returns the repository's `fighter.Act`, tests and a synthetic timing script. The weights start random. Recording, training, calibration and live Xonotic evaluation remain engineering work. The prototype does not open a game window.

## A failure the example exposes

The diagnostic contact sheet can include a scoreboard, red tint or a fallen avatar alongside a live first-person view. A projected player box in such a frame can be geometrically correct yet useless to a controller. The box colors alone cannot establish that the trained network confused teams.

Three paths handle these frames differently in the inspected revision.

| Path | Current behavior | First change |
|---|---|---|
| [check.py, lines 45–62](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/573a153/devtools/xonotic_fighter/check.py#L45-L62) | The diagnostic draws projected game labels when it finds visible living players. It can select frames where the local player is dead. | Export a live-view sheet and a separate sheet of blocked frames. Label each as ground truth or prediction and show time alignment. |
| [record.py, lines 39–58](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/573a153/devtools/xonotic_fighter/record.py#L39-L58) | It skips dead and inactive frames, records a subset of other frames and stores relative team boxes. | Preserve contiguous clips including deaths, overlays and respawns. Mask invalid detection losses and keep the screen classification loss. |
| [play.py, lines 29–48](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/573a153/devtools/xonotic_fighter/play.py#L29-L48) | The visual controller acts every frame. Game labels supply scores and timing. | Infer screen state from pixels, return neutral controls for blocked views, clear memory, then require new evidence. |

A fourth issue concerns color. Red can mean friend or opponent. A detector can learn an accidental shortcut if all recordings come from one team. Capture both sides equally. Evaluate the same scene with the team assignment reversed whenever the game supports that comparison.

## Architecture

```mermaid
flowchart TD
    RGB["Timestamped RGB • 320 × 180"] --> Encoder["Shared three-scale CNN"]
    Encoder --> Screen["Screen state and own team"]
    Encoder --> Detail["Current-frame centers, sides and boxes"]
    Encoder --> Memory["Spatial ConvGRU • 20 × 12"]
    History["Elapsed time and previous turn command"] --> Memory
    Memory --> Fused["Temporal correction to spatial detections"]
    Detail --> Fused
    Fused --> Motor["Target selection, steering and movement"]
    Screen --> Guard["Final action checks"]
    Detail --> Guard
    Motor --> Guard
    Guard --> Output["fighter.Act"]
    Output --> Local["Local Xonotic Match"]
    Local --> RGB
    Local -.-> Judge["Training labels and independent scoring"]
```

The actor receives RGB, capture timing and its own previous commands. Keep engine labels, opponent coordinates, map identifiers, score and player IDs out of its inference API. A separate process or interface can use labels during data collection and scoring. Retain the existing setup calibration outside the actor.

### Perception at two time scales

| Component | Prototype | Design reason |
|---|---|---|
| Input | Float32 RGB, shape 1 × 3 × 180 × 320, scaled to [−1, 1] | Matches the current capture dimensions. |
| Shared features | 32 × 45 × 80, 48 × 23 × 40, 80 × 12 × 20 in channels × height × width | Fine edges help place the aim point. Coarse features describe context. |
| Immediate outputs | Four screen logits and three own-team logits | Decide from the current image so a remembered live state cannot hide a scoreboard. |
| Spatial detector | 80 × 45 grid with seven channels per cell | A center heatmap, red/blue logits, two within-cell offsets and normalized width and height. The current detector uses 40 × 23 and predicts height only. |
| Short memory | 32 × 12 × 20 ConvGRU state, 30 KiB in FP32 per player | Remembers recent visual motion at low spatial cost. The previous turn and elapsed time help distinguish camera motion from opponent motion. |
| Fusion | Add a learned residual to current detector logits | Preserve an independent current-image estimate for confirmation. Disable recurrence for the matched spatial ablation. |
| Output | Six existing button flags and signed yaw/pitch rates | Connect to the existing match adapter without changing its action schema. |

The network has 260,365 parameters. The small parameter count leaves room for testing faster capture or a more detailed center crop. The old detector's 3% height cutoff corresponds to only 5.4 pixels at 180p. An 80 × 45 grid improves localization granularity but cannot recover detail lost during capture. If distant targets remain a major failure source, test a synchronized crop from the original render before resizing. Upsampling the reduced image adds no detail.

### Decision policy

1. **Check the frame.** Reject duplicates, old images, long gaps, invalid numbers and excessive detection peaks. Clear memory on a changed team, new match, pause, respawn or map transition. Call `Motor.reset()` at explicit session boundaries. Inferred blocked views reset it automatically.
2. **Read the scene.** The current-frame heads must support a live view and a known team. Treat a scoreboard as an overlay even when a player is alive. If the HUD cannot reliably identify the team, abstain and measure the coverage loss.
3. **Choose a target.** Score confident opponents by proximity to the crosshair, size and continuity. The prototype uses overlapping boxes for continuity. Two players crossing can fool that rule. A later tracker can associate boxes via predicted displacement and appearance, with a short expiry.
4. **Turn.** Convert normalized offsets to angles using the same perspective as `fight_env.project`. The prototype bounds turn rates at the current 220°/s and reuses `Fighter` for movement. Check convergence at close range and after direction reversals. Recalibrate if the field of view changes.
5. **Authorize fire.** Require two consecutive clear frames with matching targets, current and fused confidence, a box covering the crosshair, and no plausible ally or uncertain player in the central corridor. A predicted target can guide turning during a missed detection. It cannot authorize fire alone. A merged detection or a missed ally can still defeat the check.
6. **Release on failure.** Return a neutral action on an invalid observation. The harness must actually send that action. Add an independent expiry timer in the dispatcher for capture stalls, inference errors and blocked score queries. When the actor stops producing results, a check inside the actor cannot release a held command.

Find local maxima separately for likely opponents and possible allies. Otherwise a strong enemy peak can hide an adjacent teammate and defeat the firing veto.

The 120 ms age cap, 250 ms gap reset, 0.90 screen/team thresholds and 0.95 opponent confidence are initial practice settings. Measure false releases, missed engagements and ally damage before freezing them. The current box test approximates direct fire. Before enabling splash weapons, estimate weapon type, impact area, nearby allies and self-damage risk. Treat unknown weapon behavior conservatively.

## Training plan

### 1. Fix time alignment and collect both team colors

Start on **stormkeep, solarium and afterslime**. Record red and blue games, using multiple independent matches for each combination. Log capture sequence, monotonic timestamp, game time, playback speed, current screen class, own team, visible boxes, prior command, life ID and a validity mask. Use numeric arrays and JSON with `allow_pickle=False`. Preserve the source server's player ID for training-time association only.

[The capture wrapper](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/573a153/devtools/xonotic_fighter/fight_env.py#L185-L242) defaults to 10 fps. Timestamp each decoded frame in the reader, package pixels and sequence together, and measure upstream capture lag. A timestamp assigned after inference conceals delay. The recorder uses 0.4× game speed. At 10 images per wall second that is about 40 ms of simulated time between consecutive images, compared with 100 ms at real speed. Account for dropped images and save the actual game-time interval. Gather full-speed sequences before evaluating memory.

Match labels to the nearest verified rendered frame. Inspect alignment on fast camera turns. Reject ambiguous pairs when the projection moves substantially between label samples. The engine's visibility trace can disagree with the rendered pixels during partial occlusion or overlays. Audit a stratified sample by hand. Keep dead and obscured views as screen examples. Avoid drawing colored labels into model inputs. Use direct observations of the scoreboard or manual labels because the server's death bit alone cannot describe every overlay.

### 2. Establish the spatial baseline

Train the current-image head first. Assign centers to cells, supervise subcell offsets and box sizes at occupied cells, and ignore unresolved collisions. Use a focal loss for sparse centers, cross-entropy for side and screen classes, and smooth L1 plus generalized IoU for boxes. Mask side and box losses when identity or geometry is uncertain. Start with equal group weights and inspect each loss and gradient scale. Train the own-team head using HUD evidence. Try paired color transformations only if player colors, HUD colors and team labels all change consistently.

Keep full matches together. Tune thresholds only on **catharsis and glowplant**. Report precision and recall for each side, crosshair ally misses, wrong-side rate, center error in pixels, and recall by target height. Add hard examples from teammate crossings, partial cover, red damage flashes, low health, bright effects, empty corridors and scoreboard transitions.

### 3. Add short memory and compare fairly

Initialize the shared layers from the spatial baseline. Train on contiguous 16-frame sequences with the first four frames for state warm-up. Never cross a life boundary. Start with AdamW, learning rate 0.0003, gradient norm cap 1 and three training seeds. Treat these as trial settings. Supervise both local and fused predictions. Preserve the independent current-image head. Compare the spatial and temporal variants on identical clips and at identical decision rates.

First use corrected camera control with the original detector, then swap the detector, then add memory. Run this sequence on practice maps. The temporal model earns its place only if it improves play at the measured latency and retains team discrimination. If the spatial version performs better, keep it.

### 4. Learn movement from the player's mistakes

Keep the initial rule policy as a reproducible opponent and movement baseline. On training maps, collect situations where the student loses sight, oscillates, gets stuck or shoots late. In the local simulator ask the teacher to label those states, then mix corrections with original demonstrations. This is dataset aggregation (DAgger). Only imitate decisions where the teacher has reliable evidence. A teacher that sees hidden opponents can produce actions the student cannot infer.

For a second generation, use a small recurrent movement policy at approximately 5 Hz. Feed the player tracks, recent movement, image motion, and visually estimated health, ammo and weapon. Predict forward/back/idle, lateral direction, jump and short tactical intent. Keep the faster visual aiming loop independent. Add self-play or PPO only after verifying that synchronized episodes, reset handling, scoring and movement baselines work. Compare against frozen opponents and penalize ally damage and deaths. Use measured match outcomes to select models. Avoid rewards for merely turning, firing or camping.

## Integration and evaluation

**First engineering change.** In [the match runner](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/573a153/devtools/xonotic_fighter/play.py#L29-L48), add a practice-only policy alongside the existing AI. Keep one `Motor` and one `ArenaVision` per actor. Load a matching, trained state dictionary with `weights_only=True`, set evaluation mode, and pass normalized images to `Motor.step(model, frame, capture_timestamp, change)`. Forward the returned `Act` through the same `Match.act` path. Keep the score reader separate and use a single owner of the console connection to avoid races. Release held actions when the actor misses a deadline. Record capture-to-command p50 and p95 on the Windows PC, including image conversion and decoding.

**Scheduling.** The existing loop alternates by game index across all four maps. With five games per map this yields 12 red and 8 blue seats per player. Before freezing a new evaluation, alternate by the overall trial number in a round-robin map schedule that also varies side within each map. For example, for trial index `i = 0..19`, use `round, position = divmod(i, 4)`, map index `(position + round) % 4`, and red for even `i`. Each map gets five games and a 3/2 or 2/3 side split, with 10 seats per color overall. Match the baseline seat and side for every trial. This schedule is proposed for a new run. Preserve any prior frozen test.

**Practice diagnostics.** First compare identical players against each other to estimate side and spawn bias. Check failed captures and stale-frame rates, deaths, target reacquisition time, time spent stuck, team kills, damage and enemy kills per minute. Include a stationary aiming test before moving 3v3. The 10 fps default leaves 100 ms between frames. Compare 10, 20 and 30 fps on the intended PC with the game running. Judge the full pipeline by action age, frame drops and outcome.

**Final protocol.** Keep the [predeclared rules](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/573a153/docs/xonotic-team-fighter-task.md#L25-L40). Freeze weights, source, thresholds, map schedule and capture settings first. Reserve **dance, implosion, silentsiege and vorix** for the one-time evaluation. Run 20 three-minute trials per player, 3v3, bot skill 4, friendly fire on. AI, spin and walker require 60 matches. The game's own bot is an additional reference. Record missing or crashed trials explicitly. Never silently reroll a poor outcome.

All three requirements apply against the stronger simple player by total enemy kills.

- More enemy kills in at least 14 of 20 corresponding matches.
- At least twice the baseline's total enemy kills.
- No more than 10% of damage inflicted on players goes to allies.

Report the absolute counts and per-map results. Match count is small. A pass establishes the project's comparison with its two simple baselines. It leaves comparisons with strong stock bots, human players and other games open.

## Reproduce the prototype checks

From the repository root, use the test environment with CPU PyTorch, NumPy and pytest. The prototype lives under `devtools/xonotic_fighter/temporal/` to keep the current match runner's frozen file set intact. A future benchmark for this player must include these modules in its freeze manifest.

```sh
python -m pytest -q tests/test_xonotic_fighter.py tests/test_xonotic_temporal.py
python -m devtools.xonotic_fighter.temporal.bench
```

The two recorded timing runs (`repo-archive/docs/xonotic-results/temporal-forward-cpu.jsonl` on Hugging Face) used Python 3.12, PyTorch 2.8.0+cpu, two threads, batch one and random FP32 frames. In each run, each variant received 20 warm-up and 100 timed forwards with execution order rotated. The synthetic timing run excludes monitoring, capture, decoding and control. Timings depend on CPU load. The full candidate stays loaded for the spatial ablation.

| Variant | Loaded parameters | Median, runs 1 / 2 | p95, runs 1 / 2 |
|---|---:|---:|---:|
| Original Eyes | 1,306,276 | 29.531 / 32.390 ms | 67.845 / 68.431 ms |
| Candidate, recurrence disabled | 260,365 | 15.352 / 16.979 ms | 34.844 / 37.786 ms |
| Candidate, recurrence enabled | 260,365 | 18.523 / 21.166 ms | 30.069 / 40.695 ms |

The 26 passing fighter tests comprise 8 original checks and 18 new checks. They cover tensor shapes, finite gradients, memory reset, both team colors, ally vetoes, latency expiry and release through a mocked game console. All timing inputs and weights were synthetic. Gameplay accuracy, ally damage and real match performance remain unmeasured.

### Source files

- [Current Xonotic detector](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/573a153/devtools/xonotic_fighter/eyes.py) and [control rule](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/573a153/devtools/xonotic_fighter/fighter.py)
- [Training labels and scoring](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/573a153/devtools/xonotic_fighter/build_labels.py) and [team-fighter test plan](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/573a153/docs/xonotic-team-fighter-task.md)
- [Earlier arena recognition](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/573a153/docs/xonotic-task.md#L70-L85) and [ViZDoom match results](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/573a153/docs/vizdoom-play.md#L19-L33)
