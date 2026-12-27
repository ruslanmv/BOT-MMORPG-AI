# "Is this way open?" learned from walking: the rule

**Written on 2026-12-27, before any picture was recorded.** A trial in Luanti's free land. It says whether the *method* works. It says nothing about Genshin:
that needs its own pictures, its own rule and its own test on the owner's PC.

**Question.** Can a small network learn from nothing but the explorer's own walks (picture, key held, what came of it) which way is open?

- **Labels:** only from `tries.py`, from real keys and the walked position. The game's height map is never used for a label.
- **Input:** one picture (first person, 17 degrees down). **Output:** for left ahead, ahead and right ahead (45 degrees each): open, or not open.
  "Not open" is `blocked` and `climb` together; `climb` here means swimming, because the game climbs one block by itself.
- **Unit:** 1 map pixel = 2 metres, so that walking is 2 pixels a second as in the explorer. "Open" is about 7 metres.

| Worlds | Seeds |
|---|---|
| Training | 61001-61040 |
| Choosing the network, the settings and the limit | 61041-61050 |
| **Test, once** | **62001-62012** |

**Pass, on the test worlds, all three:**
1. at least **70 %** of the ways that were not open are recognised,
2. at most **10 %** of the open ways are called not open,
3. more answers right than the lazy answer "always open".

Also told: the numbers for each world and each direction, and how it does against a second simple answer: the same network that never sees the picture, only the direction.
At least 150 "not open" pictures in the test, or the test does not count. If it fails, that is written here.

**Before the recording, on ten trial worlds outside the sets (609xx):** `tries.py` gave no "blocked" at all in Luanti. The explorer says "stuck" while the look-back window still
holds some walking, so its "wall" is never true at that moment. Now the recorder checks itself that the last looks stand still. The pictures were looked at: fallen logs,
trunks, leaves. The rule above did not change.

**Before the test, 2026-12-27.** Trained on the 40 worlds (2,958 pictures), measured on the ten choosing worlds only (723 pictures, 179 not open), one network finds 69 % of the
ways that are not open at 7 % false alarms; two networks averaged, each also looking at the mirrored picture, 73 %. That is too near the limit to use up the only test. Decided
now, with the test pictures unopened: **forty more training worlds, 61101-61140**, recorded the same way. Choosing worlds, test worlds and the three limits stay as they are.

Looked at on the choosing worlds: obstacles more than 2 seconds away are missed most (43 % found, nearer ones 80 %). The "open" pictures the network is surest are closed were
walked at full speed, past the edge of a trunk or a wall: hard cases, not wrong labels.

**Chosen, before the test was opened (2026-12-27).** Trained on all 80 worlds (5,932 pictures). On the ten choosing worlds, at 8 % false alarms:

| Networks | Not open, found | AUC |
|---|---|---|
| c (256 pixels wide) | 74 % | 0.937 |
| d (320 pixels wide) | 77 % | 0.933 |
| **c + d, averaged** | **78 %** | **0.942** |
| the two from 40 worlds, c and d | 75 % | 0.937 |

The test is for **c + d**, limit 0.464, file sha256 `b63f46294857eb4632f69c51fbddd49b41591ecf6c918c66270a2c3c0f63b750`.

## The test: FAILED, one of three limits missed (2026-12-27, once, worlds 62001-62012)
| | Needed | Result (914 pictures, 233 not open) |
|---|---|---|
| Not open ways recognised | at least 70 % | **82 %** |
| Open ways called not open | at most 10 % | **11.5 %** ❌ |
| Right answers, against always "open" (74.5 %) | more | **86.9 %** |

Blocked 80 %, water 92 %. AUC 0.933; without the picture 0.517. All numbers, world by world: `docs/outdoor-obstacles-results/test-1.json`.

**Why:** the limit came from ten worlds only and doesn't carry over well: open ways called closed go from 0 % in one world to 27 % in another. In hindsight, a limit from all 22
worlds would give about 74 % and 7 %. Hindsight is no result.

## Second test, written before its worlds are recorded (2026-12-27)
The same two networks, nothing trained again. The limit now comes from the ten choosing worlds and the twelve used test worlds together, aimed at 7 % (0.570, file sha256
`825d3af2a0d4d3f37f6fb1f7657ed8fd88920c2227155ff76f3ce43b80ff279a`). **New worlds 65001-65024**, twice as many so that chance weighs less, once, with the same three limits. If it fails,
these networks get no third test. If it passes, the first failure is told with it.

### Result of the second test: PASSED (2026-12-27, worlds 65001-65024)
| | Needed | First test (failed) | **Second test** (1,843 pictures, 478 not open) |
|---|---|---|---|
| Not open ways recognised | at least 70 % | 82 % | **75.7 %** |
| Open ways called not open | at most 10 % | 11.5 % | **7.5 %** |
| Right answers, against always "open" | more | 86.9 % against 74.5 % | **88.2 % against 74.1 %** |

Blocked 73 %, water 87 %. AUC 0.940; without the picture 0.519. Per world: `docs/outdoor-obstacles-results/test-2.json`. The first start of this test ran into a time
limit of the shell before it wrote or showed anything; the same command was started again.

**What it does not say:** this is Luanti, not Genshin. One of four closed ways is missed. Worlds differ a lot: in 65013 (dense hills) 39 % of the open ways were called closed.
So it may advise the explorer (prefer another way), never replace its "stuck", water and wall checks. For Genshin it must learn from the PC's own `tries.py` pictures, with a new
rule and test. Wherever the pass is told, the first failure is told too.

**Letting it influence the explorer in Genshin:** the BOT session's explorer listens only when `.dev-data/outdoor_obstacles/passed.json` says `{"pass": true, "sha256": <weights>}`.
Only a test on the PC's own Genshin pictures may write that file. The Luanti tests above don't write it, on purpose.
