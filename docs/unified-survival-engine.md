# One survival engine (owner's order, 2026-12-29)

**The rule:** fight above 40 % health → heal and shield from 40 % down to 10 % → get away only below 10 % → recover → go on with the mission.
Switched on with `drive_explore.py --stand` (connector: `game_explore` with `survival_engine: true`). Off by default. Tested without the game; **not tried live yet.**

## Why the old code could not follow this rule
Nine places decided about health, each with its own number:

| Where | What it did | Why it was in the way |
|---|---|---|
| `explore_live.HEALTH_FLOOR`, `recovery_stop` | ended the run at 30 %, or after losing 5 % on a rock | the mission ended while she was attacked |
| `survival.Limits` | fight only from 80 %, run at 55 %, stop at 30 %, run when hit | being hit meant running |
| `live.py` | heal below 70 %, only in peace; healing needs 50 reviewed meetings | no healing inside a fight |
| `strategy.py`, `leave.py` | run from strong or many; too weak at 35 % | never reached 10 % |
| `leave.STAND` (#512) | the new rule, but only after the explorer had given up; keys counted as success | more people fell than with the careful rule (91 against 98 of 100 worlds without a fall) |
| `night/hunt_levelup.py`, `levelup_loop.py` | their own 50, 60 and 85 % | see "Not done" |
| the PC's `guarded_run.py` | from outside: kills the explorer at 35 % and presses 3, E, 4, E, Q | two hands on one keyboard |

Also: six places turned the camera with 11.5, 13, 14.4 or 16 mouse counts for one degree. With 16 she turned past the enemy by more than a third.
With the right number an old fault came to light: the watching mode of `live.py` walked past an enemy it had hit, lost it from sight and wrote "won".
Now it stands while hits land, and a half full bar that is gone counts as `gone`, not as a victory.

Red arrows were not read by the watching code at all, and enemies in the right fifth of the picture were never seen.

## How it works now
```mermaid
flowchart LR
  P[one picture] --> E["Eyes (engine.py)<br/>health, team list, bars, red arrows,<br/>heading, place, free ways"]
  E --> S["Safety stops<br/>key refused, frozen picture,<br/>unknown screen"]
  S --> M["Supervisor (supervisor.py)<br/>one decision"]
  T["Team (team.py)<br/>who is up, what is ready,<br/>did it really work?"] <--> M
  M --> H["Hands (engine.py)<br/>one action, at most 1 second"]
  H --> P
  M -->|nothing near| X[the explorer walks on]
```
```mermaid
stateDiagram-v2
  EXPLORE --> DETECT_THREAT: hurt, arrow or close bar
  DETECT_THREAT --> FACE_ENEMY --> ENGAGE
  ENGAGE --> SHIELD: 40 % or less
  SHIELD --> HEAL --> ENGAGE
  ENGAGE --> RETREAT: below 10 %, seen twice
  RETREAT --> VERIFY_SAFE: nobody follows
  RETREAT --> ENGAGE: cannot get away, 10 % or more again
  ENGAGE --> VERIFY_SAFE: nobody in sight
  VERIFY_SAFE --> DETECT_THREAT: still there
  VERIFY_SAFE --> RECOVER --> RESUME --> EXPLORE
  RETREAT --> HUMAN_TAKEOVER: every way tried
  RECOVER --> HUMAN_TAKEOVER: nothing heals, or fallen
```
- **Nothing counts because a key was pressed.** A switch counts when the list shows it, a skill when its sign goes out, healing when health really rises.
  Two failures: another way for 8 seconds.
- **The team is read from the screen:** health of everybody, who is in front, who has fallen, ready skills and bursts. A healer that is fallen or
  below 25 % is never sent out. Nothing is confirmed or spent to revive somebody.
- **One hit too many:** who could fall from one more hit like the hardest so far goes to the back; a healthier one goes on fighting.
- **No way through:** after 8 hits that take nothing she goes round the enemy, then Noelle tries, then it is left alone if it does not hurt.
- **Won** only when the bar was seen running empty under her hits. A bar that is just gone is written down as "gone, not confirmed".
- **The end of a run waits.** Time up or any other reason: the engine goes on until she is safe, or says `needs_person` with the reason and beeps.
- **On a rock** she is never simply let go while enemies are there: step by step down.
- **The mission is kept:** target, route and map stay; ways that led nowhere are remembered. Health lost with nobody seen: perhaps a fall, that way is closed.

## Results (made-up fights, real decision code)
100 rough worlds, one to three things going wrong at once (keys that do nothing, frozen picture, no bars in the dark, rocks, a fallen helper ...).
Worlds 4001 to 4100 were used once, after all changes:

| | Nobody fell | All enemies beaten | Run ended next to an enemy |
|---|---|---|---|
| Careful rule (until 2026-12-28) | 98 | 19 | 8 |
| Stand rule (#512) | 91 | 52 | 4 |
| **This engine** | **99** | **99** | **0** |

200 more (5001 to 5200): nobody fell, no false victory, 4 times a person was called because no healer was left.
The 26 situations of the owner's list, 10 worlds each: nobody fell, nobody stood still for more than a second beside an enemy, except while the picture hung or an
unknown screen was open (there no key is pressed on purpose).

**Real pictures of the owner's runs** (they stay private):
- Team list: read in 809 of 809; health of somebody in the back read in 83 % (the pictures were half size).
- Enemy bars in the wider area: 5 new ones in 270 pictures, all 5 real.
- Red arrows: the old finder took sunset rocks, wood, fires and enemy bars for arrows. The new one: about 69 of 72 looked at by eye are real, on pictures not
  used for tuning. How many it misses is not measured.

## Not done, and what may go wrong
- Damage, healing and speed in the practice world are made up. It shows which rule is better, **not** how often somebody really falls.
- One person still fell in the last 100. Zero is the aim, not a promise.
- Not known: how the team list looks at other sizes than 16:9, with other characters, or during bursts. Then it fights on without healing knowledge or calls a person.
- `hunt_levelup.py`, `hunt_small.py`, `levelup_loop.py` have the right camera now but still their own health limits. Do not mix them with `--stand`.
- No cliff detector has passed its test. While running below 10 % only the small map tells where she must not go.
- "Degrees across the picture" (80) is a guess; the turner corrects itself from what it sees.

## For the worker on the PC
1. Take this branch, run the tests below. No live run before the owner has said yes and sits at the PC.
2. `game_explore` with `survival_engine: true` and `teleport: true`. Do **not** run `guarded_run.py` beside it with its own keys or its 35 % stop: only let it watch and write.
3. Before each run: `restore_team.py` (the statue; everybody healthy), as you already do. The engine needs a healthy Barbara or Jean to follow the rule.
4. First run 60 seconds near one small enemy. Read `summary.json` → `engine` (states, switches, healing) and `needs_person`. If that is set: stop, tell the owner, start nothing new.
5. Send numbers, not pictures: `switched`, `switch_failed`, `used`, `healed`, `lowest_health`, `counts_per_degree`, `won`, `gone_unconfirmed`.

## Test it again without the game
```
python -m pytest tests/test_survival_engine.py -q                 # about 2 minutes
python devtools/survival/practice.py scenes                       # every situation, 10 worlds each
python devtools/survival/practice.py rough 5001 5201              # prints only what went wrong
python devtools/survival/practice.py compare 4001 4101            # the table above
```

## Progress
- 2026-12-29: written, joined with the explorer, tested offline. Next: a first short live run with the owner, then the limits of the level-up loops.
