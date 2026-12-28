# Rocks the small map does not show

Asked for by BOT, 2026-12-28: in the night runs she climbed small rocks 11 to 17 times in 5 minutes. `bench.py` puts patches of 3 to 10 stones and ledges into the land of
`outdoor_map/pretend.py`; running against one she climbs, slowly, until "x" lets go. The real walking explorer plays 3 pretend minutes in each; only its memory of rocks (`detect.Blocked`)
is exchanged (`patches.py`). Today's memory climbs 2.9 times a minute there; live it was 1.4 to 6.5.

## Practice, worlds 11-26
| Memory | New squares a world | Climbs a minute |
|---|---|---|
| today: a wall counts within 10 pixels | 38.9 | 2.92 |
| **20 pixels** | **41.7** | 2.78 |
| patch closed for 3 minutes after two climbs within 15 pixels | 40.2 | 2.55 |
| after a climb 10 pixels back along her trail | 39.1 | 2.54 |
| both of these | 38.4 | 2.75 |

Three more forms on the first 11 of these worlds (today 37.7, 20 pixels 41.3): 30 pixels 40.4, every single stone closed 38.4, 20 pixels and every stone closed 40.8. Eight forms on the same
worlds: the winner's practice numbers are too kind.

## Rule for the test (written 2026-12-28, before worlds 101-140 were played)
20 pixels against today, 40 new worlds, once (`bench.py today,far 101 141 ...`). Pass, all of:
1. at least **3 %** more new squares, and the lower end of the 90 % range over the worlds (10,000 draws) is above zero,
2. not more climbs a minute,
3. not more runs that end in the rocks or lost.

## Result: FAILED, keep today's memory (2026-12-28, once, worlds 101-140)
20 pixels: 41.0 new squares a world, today: 41.1 (difference -0.2, 90 % range -1.7 to +1.4; better in 12 worlds, the same in 8, worse in 20). Climbs 2.99 a minute against 2.67. Points 1 and 2 do
not hold. The 7 % of the practice was luck: eight forms on 16 worlds, and the best one looked good.

What is worth more than another memory: the time each climb costs. Over these runs one climb more goes with 1.0 new squares fewer, about 3 seconds of walking; on the rock itself she spends only
0.4 s. The rest is letting go (1 s), walking away from it (1.2 s), finding the place again, and choosing. Before that is shortened, the PC has to measure how long she really
falls after "x". Numbers: `docs/rocky-results/test-1.jsonl`.
