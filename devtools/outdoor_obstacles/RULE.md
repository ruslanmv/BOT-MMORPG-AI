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
