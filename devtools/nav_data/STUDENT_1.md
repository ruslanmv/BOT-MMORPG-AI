# Student 1: one small fast network, taught by walking in Luanti

**Rule written on 2026-12-28, 23:40 UTC, before any training. Only the walking counts of the first 35 worlds were seen, no picture and no result.**

**Question.** The way eyes that passed in Luanti are two networks that look twice each (four looks for one answer). Can ONE network with ONE look do the same, if it gets more lessons? Then it is about four times faster.

- Network, labels and training: `outdoor_obstacles/way_eyes.py` as it is (MobileNetV3-Small, 256 wide, 14 rounds, seed 0). Nothing is tuned on the test.
- Lessons: every world is new, recorded by `luanti_walk.py` (real keys, the walk itself gives the label).

| Worlds | Seeds |
|---|---|
| Training | 66001-66110 |
| Choosing the round and the limit | 66111-66120 |
| **Test, once** | **67001-67024** |

**Pass, on the test worlds, all four:**
1. at least 70 % of the ways that were not open are recognised,
2. at most 10 % of the open ways are called not open,
3. more right answers than always saying "open",
4. one look takes at most 10 ms here with one thread (middle of 200 looks; the picture is already loaded).

At least 150 "not open" pictures in the test, or it does not count. If it fails, that is written here and there is no second test with this network.

**What it cannot say:** Luanti is not Genshin. Eyes from other games did not carry over twice. This shows only whether the student METHOD works (many lessons, then small and fast). It steers nothing.

## The students on the owner's PC (the PC session, 2026-12-28, its own recordings, private)
| Student | Learned | Result on runs it never saw |
|---|---|---|
| Walking | the teacher's camera turns, 12,049 pictures | **Failed:** error 0.081, never turning 0.073. The teacher turns because of its map, the picture does not show why |
| Wall eyes | "stuck within 2.5 s" from one picture | 70 % of the stuck moments found, 93 % of the free ones right. On the owner's marked pictures: closed 34 of 49, open 56 of 62. **Weaker than today's eyes** (44 of 50 and 49 of 50) |

Lesson: a student can only copy what it is shown. For turning it needs the small map and the memory as well, not only the camera picture.

**Chosen before the test was opened (2026-12-29, 01:55 UTC).** Trained in 11 minutes on 8,185 pictures of 110 worlds. Best of 14 rounds: the fifth. On the ten choosing worlds (745 pictures) it finds 78 % of the ways that are not open at 7 % false alarms, with one look. File sha256 `a6fd46b04ee30f67cde4190f43874257755dc5e93a01719be8da0cf35cc727f1`. The test is `student_test.py`: one look, not the two of `way_eyes.py test`.
