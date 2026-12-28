# An hour with enemies that follow her

Asked for by BOT after the night of 2026-12-28: a teleport landed in Stormterror's Lair and three of four characters fell. `chase.py` plays pretend hours: the land of
`outdoor_map/pretend.py`, the explorer's own `survival/leave.py`, and invented enemies: slow and near, as fast as her, shooting from afar, two at once; hits cost 5 to 15 %.

**Normal**: 150 camps; today's rules find 16 new squares a minute (live: 15 to 18). **Harsh**: 400 camps, noticed from farther away, bars seen only just before that, hits 1.4 times as hard,
the map opens slowly. There today's rules lose 1.8 to 2.9 characters an hour, about what the Lair did.

## The rules that are compared
| | Today | New |
|---|---|---|
| Still being hit while running | teleport after 12 s | **after 6 s** |
| Health low while running | go on | **below 50 %: teleport at once** |
| After getting away | explore on | **below 70 %: statue first** |
| An enemy's bar in sight, nobody has noticed her yet | walk on | **one look: another way, and stay 16 pixels away from there for a minute** |

Practice, worlds 1-30: each rule alone helps, room for enemies helps most, all four together lost the fewest. With a bad bar finder (1 look in 20 shows a bar that is not there, 2 of 3 real ones
missed) leaving room costs 20 % of the squares; the other three rules still help.

## Rule for the test (written 2026-12-28, before worlds 501-540 were played)
"All four" against today, 40 pretend hours each, normal and harsh, once (`chase.py test 501 541 ...`). Pass:
1. harsh: at most **half** as many characters fall, and today's rules lose at least 1 an hour (else it says nothing),
2. normal: not more fall than today,
3. at least **90 %** of today's new squares, normal and harsh.

It says which rules are better, not how many really fall. Nothing here is measured in Genshin except the running speed, the minimap scale and the squares a minute.

## Result: all three points hold (2026-12-28, once, 40 hours each)
| An hour | Normal: today | **all four** | Harsh: today | **all four** | room only | without room |
|---|---|---|---|---|---|---|
| Characters fallen | 0.1 | **0.0** | 2.3 | **0.1** | 0.8 | 0.8 |
| New squares | 932 | **1006** | 860 | **936** | 943 | 813 |
| Enemies that noticed her | 12.1 | **0.1** | 34.7 | **17.8** | 17.7 | 32.7 |
| Hits | 14.8 | **0.0** | 53.4 | **17.4** | 19.6 | 44.2 |
| Teleports | 4.6 | **0.0** | 19.9 | **12.1** | 7.6 | 28.9 |
| Visits to the statue | 0.4 | **0.0** | 5.3 | **4.2** | 2.0 | 9.9 |

The normal land is too kind: there every bar is seen long before anybody notices her. How early Genshin shows a bar, and how often the finder sees one that is not there, only the PC can measure;
with more than about 1 look in 50 it should take two looks (`Berth(looks=2)`). `berth.py` is the ready piece for the explorer.

## Fleeing, and up a rock: let go more often, or teleport at once? Practice only, nothing changes (2026-12-28)
Asked by BOT after a live run. `stones.py`: 80 harsh pretend hours (1-80) with stones she only feels while she flees; a let-go brings her down in 4 of 10 tries (made up).

| An hour | Fallen | Hits | New squares | Teleports |
|---|---|---|---|---|
| **today: one let-go, then teleport** | 0.3 | **17.1** | 943 | 11.5 |
| three let-gos | 0.3 | 18.4 | 944 | 11.9 |
| three, each time a step back unless an enemy is there | 0.4 | 18.8 | 940 | 12.2 |
| one, and a step back | 0.3 | 18.2 | 940 | 12.4 |

Nothing is better than today, so there was nothing to test. Why: every let-go costs a second on the rock in which she is hit, and a teleport ends the danger for sure.
With a low chance to come down this was to be expected; if the PC sees that one let-go nearly always works, the question hardly comes up. `leave.py` stays as it is.
