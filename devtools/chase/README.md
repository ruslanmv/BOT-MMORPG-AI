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
