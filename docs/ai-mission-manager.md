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

RESULTS_PLACEHOLDER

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
