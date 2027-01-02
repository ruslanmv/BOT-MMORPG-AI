# 🎯 AI Mission Manager

**Give the AI a mission. It tries, gets unstuck, remembers how far it got, and checks its loot.**

```mermaid
flowchart LR
    A["🎯 Mission<br/>gather 8 herbs"] --> B["🧠 Mission Manager"]
    B --> C["👀 The AI looks<br/>at the picture"]
    C --> D["🎮 It presses a key"]
    D --> E["🌍 The game"]
    E --> F{"✅ Done?"}
    F -->|no| B
    F -->|yes| G["🏆 Mission complete"]
```

## What it can do

| | What | How |
|---|---|---|
| 🌿 | **Farm** | Gather a number of herbs. Herbs grow back somewhere else, so it keeps going until it has enough. |
| ⚔️ | **Fight** | Beat a number of monsters. Monsters turn **orange** just before they hit: the AI **dodges**, uses its **skill** when it is ready, attacks otherwise. |
| 🚩 | **Travel** | Walk to flags in order, around walls and monsters. |
| 💾 | **Remembers** | Progress is saved after every gain. If the PC crashes, the mission carries on where it stopped. |
| 🔁 | **Tries again** | If the hero falls or runs out of steps, a new try starts. Herbs already in the bag stay in the bag. |
| 🧗 | **Gets unstuck** | If nothing happens for a while, it steps back and goes around (this counts as "help needed"). |
| 🧮 | **Checks loot** | After every try, what the AI *thinks* it got is compared with what the game *really* counted. |
| ⏱️ | **Keeps to limits** | Tries, steps, seconds and actions are checked **before** every key press, so a limit is never broken. |

It runs in **our own little MMORPG test world** first (`mission_sim`), where we can test thousands of missions safely.
Real games come next, one at a time, with the same manager.

## How good is it? (the rule, written before the results)

All players get **exactly the same 180 missions** (60 farm, 60 fight, 60 travel, test worlds 900-959, never used for
training), the same limits (2 tries, 150 steps per try, 400 actions) and the same targets (8 herbs, 10 monsters,
3 flags).

A trained AI **works** on a kind of mission if it completes **at least 60 %** of those missions **and at least 30 points
more than the random player**. Event recognition (spotting "about to hit", "hit taken", "monster down", "herb taken",
"flag reached" from pictures alone) is **useful** if its average F1 is **at least 0.70**.

Players:

| Player | Sees | Note |
|---|---|---|
| 🧑‍🏫 Teacher | the game's truth (positions) | the upper line: what is possible |
| 🎲 Random | nothing | the lower line |
| 📱 MobileNetV3 | one picture at a time | small and fast, the app's default |
| 🎞️ MobileNetV3 + TCN | the last 15 pictures | sees movement: who is coming, what just happened |
| 🎬 EfficientNet + LSTM | all pictures so far | bigger, remembers longer |

The three AIs learn from the same teacher recordings (180 training worlds), then one round of lessons from their own
mistakes (the AI plays, the teacher says what it should have pressed: 90 more worlds).

Honesty note (2026-12-26, before the full test ran): to see whether training worked at all, MobileNetV3 and
MobileNetV3 + TCN were tried on 5 of the test worlds (950-954): 0 of 15 and 3 of 15 missions done. Nothing was changed
because of that look. Any improved version is tested on **new worlds 1900-1959** instead, so that look cannot help it.

## Results, version 1 (2026-12-26): no AI passes yet

Missions completed on the 180 test missions (60 of each kind):

| Player | 🌿 Farm | ⚔️ Fight | 🚩 Travel | Help needed per mission | Limits broken | Loot checks right | Time to decide |
|---|---|---|---|---|---|---|---|
| 🧑‍🏫 Teacher | 100% | 100% | 100% | 0.01 | 0 | 100% | 0.01 ms |
| 🎲 Random | 0% | 0% | 2% | 4.16 | 0 | 100% | 0.0 ms |
| 📱 MobileNetV3 | 0% | 12% | 12% | 13.74 | 0 | 100% | 3.68 ms |
| 🎞️ MobileNetV3 + TCN | 8% | 12% | 3% | 16.82 | 0 | 100% | 4.15 ms |
| 🎬 EfficientNet + LSTM | 0% | 0% | 0% | 27.14 | 0 | 100% | 8.25 ms |

**Verdict: FAIL for all three AIs** (the bar was 60 % per kind). The manager itself works: no limit was ever broken and
every loot check matched the game's own count. But the AIs walk into walls and get stuck (14 to 27 times per mission).
Event recognition: average F1 **0.113** (bar 0.70): **FAIL, and a bug of ours**: during training the event
recognizer was asked about the picture *before* the event, but tested on the picture *after* it. Fixed; it is trained
again in version 2.

What we think went wrong, and version 2:
1. The networks average the whole picture into one list of numbers, so they lose *where* things are, which a walker
   needs most. Version 2 keeps a 3 x 3 map of the picture (`grid=3`).
2. The map squares are only 8 pixels; version 2 shows the picture bigger (144 x 160).
3. One round of lessons from its own mistakes is not enough; version 2 has two.
Version 2 is tested on **new worlds 1900-1959** with the same rule.

### Event recognition, fixed (2026-12-26): **PASS**

MobileNetV3 + causal TCN, the same training recordings, the label bug fixed (the event of a step is read from the picture
*after* that step). Tested on new worlds 1900-1959 it had never seen, and nobody had looked at them before:

| Event | 🟠 About to hit | 💥 Hit taken | 🛡️ Dodged | 💀 Monster down | 🌿 Herb taken | 🚩 Flag reached | **Average** |
|---|---|---|---|---|---|---|---|
| F1 | 0.91 | 0.66 | 0.99 | 0.88 | 0.64 | 0.61 | **0.78** |

Above the 0.70 bar, so the event recognizer counts as **useful**. (On the old test worlds 900-959, where the buggy
version had been scored, it got 0.78 too.) Files: `docs/mission-results/events-fixed-v2worlds.json`,
`events-fixed.json`, weights `events-fixed.pt` (Hugging Face, see `docs/archive.md`).

### Version 2 (2026-12-26): MobileNetV3 + TCN passes farming

New test worlds 1900-1959 (never looked at before), same missions, limits and rule. ✅ = passes (at least 60 % and at
least 30 points above random).

| Player | 🌿 Farm | ⚔️ Fight | 🚩 Travel | All | Help needed per mission | Limits broken | Time to decide |
|---|---|---|---|---|---|---|---|
| 🧑‍🏫 Teacher | 100% | 100% | 100% | 100% | 0.01 | 0 | 0.01 ms |
| 🎲 Random | 0% | 0% | 0% | 0% | 4.12 | 0 | 0.0 ms |
| 📱 MobileNetV3 v2 | 0% | 53% | 55% | 36% | 7.19 | 0 | 5.59 ms |
| 🎞️ MobileNetV3 + TCN v2 | 63% ✅ | 37% | 58% | 53% | 5.91 | 0 | 6.14 ms |
| 🎬 EfficientNet + LSTM v2 | 0% | 23% | 33% | 19% | 16.89 | 0 | 16.24 ms |

- **MobileNetV3 + TCN passes farming** (63 %). Fight 37 % and travel 58 % (just short) still fail.
- Version 1 to version 2: 8 % to 53 % of all missions for MobileNetV3 + TCN. Keeping a 3 x 3 map of the picture was the
  big change; remembering the last 15 pictures (TCN) helps most where things move around (herbs growing back, monsters).
- Still 0 limits broken and every loot check right.
- **EfficientNet + LSTM v2 does worse** (19 % of all missions, farming 0 %) although it is about 3 times bigger and
  2.6 times slower to decide (16 ms). Same lessons, same 3 x 3 map: on 4 CPU cores and ~360 teacher and correction
  games, the small MobileNetV3 + TCN learns more from the same data. Bigger is not better here.
  Results: `docs/mission-results/bench-v2-effnet.json`.
- Next ideas, tested on new worlds again: more lessons from mistakes for fighting, and a bigger map grid for travel.

RESULTS_V2


## 🗣️ Missions in plain words

Type what you want: **"collect 10 herbs in 5 minutes"**, **"beat three monsters, 2 tries"**, **"walk to the flag"**.
The AI reads it, shows it back ("Collect 10 herbs. At most 3 tries and 5 minutes.") and only then starts. Words can only
pick a mission the game supports and fill in its numbers: buying, trading, chatting or other players are refused, and a
mission bigger than the limits is refused too. An OllaBridge language model can help read harder sentences; its answer
is checked exactly the same way. Try it: `bot-ai mission "collect 10 herbs" --run`.

## For developers

- Code: `src/bot_mmorpg/plugins/mission/`: `world.py` (the test world), `spec.py` (mission + limits), `memory.py`
  (saved progress), `skills.py` (cooldowns, dodge), `navigation.py` (paths, waypoints, stuck), `policies.py` (teacher,
  random, trained model), `manager.py` (tries, recovery, checks), `report.py` (numbers), `temporal.py` (the networks
  and the event recognizer).
- Benchmark: `devtools/mission_bench.py record | train | dagger | eval | events` (commands in its header). Results:
  `docs/mission-results/bench.json`, `docs/mission-results/events.json`.
- Use it from code:
  ```python
  from bot_mmorpg.plugins.mission import manager, policies, spec
  report = manager.MissionManager(memory_path="mission.json").run(spec.MissionSpec("farm", 8), policies.Teacher())
  print(report.to_dict()["completed"])
  ```
- Any world works if it has `reset(seed)`, `step(action)`, `render()` and `state()` (the truth is only for the teacher
  and the referee). The Luanti practice world (`devtools/open_world/`) is the next one to plug in.
- What may the AI do in which game: one file, `game_profiles/permissions.json` (see [pc-control.md](pc-control.md)).

See [visual control](visual-control.md) for the pixel planner, aligned DAgger
recordings, EventNet checkpoint replay and an experiment on hidden herbs.

## Mission-specific action heads

[The joint training experiment](mission-experts.md) kept the v2 reference
player. Three small heads saved time when all three answers were needed,
but each trained player completed fewer missions than archived v2 on fresh
worlds. The [follow-up](mission-active-results.md) kept 20,572 active
decisions. All three corrected players beat v2 overall but missed the
farming requirement. Keep MissionWorld as an internal benchmark.
