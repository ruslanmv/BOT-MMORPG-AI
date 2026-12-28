# Seeing a chest, and following the game's pointer to one

The owner, 2026-12-27: use a chest that is close while exploring, and use the arrow or other help the game shows. Pressing F stays with the explorer and its own check
(`outdoor_map/prompts.py`, `AUTOLOOT.md`). This folder only answers: **in which direction is a chest?**

| Part | State |
|---|---|
| `looks.py`: when the explorer stands at a chest, its earlier pictures get labels for free (where in the picture it was) | built, tested without a game |
| A small network: picture in, "a chest is there" for 16 columns out | next, tried in Luanti first |
| The game's pointer (arrow, chest icon): where it is on the screen -> compass way (`way_of`) | the sum is built and tested; **finding** the pointer needs real examples from the PC, nobody has saved one yet |
| Going there: a target for the explorer that wins over exploring, with its three endings | designed in `AUTOLOOT.md`, "Chest pointer"; the explorer is the BOT session's |

Decided before any network was finished (2026-12-27): the six choosing worlds gave only 79 pictures with a chest and 240 without, so twelve more are recorded, 63101-63112. The limit comes from all 18.

**Before the test, still closed (2026-12-27):** two networks from the 30 training worlds, averaged, find 77 % of the chests in view within 30 metres on the 18 choosing worlds, at 3 %
false alarms. But from world to world it goes from 30 % to 100 %, and with a limit set on nine worlds and tried on the others both rules held in only 60 to 70 % of the draws. So the
test stays closed, and 36 more training worlds are recorded: 63201-63236. The same network and the same rules; the limit is then chosen again on the same 18 worlds.

**After training on all 66 worlds (n3, n4), test still closed:** no better than the first pair (75 to 79 % found on the choosing worlds), and the same worlds are bad for every
network. Looking at the misses showed why the measure itself was wrong: the label knows where one chest stands, and I only asked the game whether *some* chest was in view. In
forests that was often another one. So twelve **practice-test worlds, 63301-63312**, are recorded exactly like the test, with the game's answer for each chest. They choose between
the pairs (n1 + n2, n3 + n4, all four) and set the limit. The game's answers are used for choosing here, still never for training. Then the test, once.

**The practice test (12 worlds, 503 chests in view, 728 pictures without; test still closed):** all four networks together find 77 % at 3 % false alarms, but set on six worlds and
tried on the others both rules held in only half of the draws. Far chests are the weak part: 85 % found at 6 to 12 metres, 66 % at 20 to 30, where a chest is about 10 pixels
wide. **Next, decided before it is tried:** n3 and n4 go on learning with the picture enlarged 1.5 and 2 times (n5, n6), and also from the 18 earlier choosing worlds, since the
practice-test worlds now do the choosing. The test is opened when both rules hold in at least 80 % of the draws; otherwise this trial is reported as not good enough.

**Chosen, before the test was opened (2026-12-27).** Practice test, limit aimed at 2 % false alarms:

| Networks | Found | 20 to 30 m | Both rules hold in |
|---|---|---|---|
| n1 to n4 together, picture as it is | 72 % | 57 % | 50 % of the draws |
| n5, enlarged 1.5 times | 76 % | 69 % | 68 % |
| **n6, enlarged 2 times** | **83 %** | **91 %** | **91 %** |
| n5 + n6 | 83 % | 83 % | 75 % |

The test is for **n6**, limit 0.744, file sha256 `9db0828e0e9bf5f45e1f265f3e71d485687975a6e76bfcb9c5b17ce18c325a3d`. Several choices were compared on the same 12 worlds, so these numbers are a little too kind.

**The test: FAILED by one chest (2026-12-27, once, worlds 64001-64010).** Pointed at 281 of 402 chests in view, 69.9 %, where 70 % was needed. False alarms 2.5 % of 560
pictures, 5 % allowed. No rounding: it is a fail. Numbers per world: `docs/chest-eyes-results/test-1.json`.

### Second test: what was found, and the rule (written 2026-12-27, before the new worlds were recorded)
Looking at the misses of the first test showed two mistakes of ours, both about height:
1. the network never saw the top 64 rows of the picture ("only sky"): on a slope that is where the chests are,
2. a chest above the upper edge counted as "in view", because only left and right were checked.

The first test stays a fail. For the second one a chest counts only when its middle is in the picture (3 to 88 % from the top); one outside is neither a miss nor a picture without a chest.

| Worlds | Seeds |
|---|---|
| Practice, with the height known | 63401-63412 |
| **Second test, once** | **64101-64112** |

The rule is the same: at least 70 % pointed at, at most 5 % false, 100 of each. It is opened only when both hold in at least 80 % of the draws on the practice worlds.

**Chosen, before the second test was opened (2026-12-27).** The same network n6, not trained any further, now given the whole height. Limit 0.798: 2 % false alarms on the 34 opened worlds.
On the 12 new practice worlds 79 % of 448 found, both rules hold in 83 % of the draws; on all 34 worlds 79 % of 1353 and 97 % of the draws. Close ones (6 to 12 m) stay the weak spot: 64 %.
File `chest_final2.pt`, sha256 `382503aa2952559979d7defbd80feea53fb3fe017712cb281e74eb003f4fd76f`.

**The second test: PASSED (2026-12-28, once, worlds 64101-64112).** Pointed at 81.2 % of 451 chests in view, where 70 % was needed. False alarms 2.2 % of 760 pictures, 5 % allowed.
The new way of counting is not the reason: it left out 8 chests, and if all of them counted as missed it would still be 80 %.

What it is not: even. In 8 worlds it found 73 to 99 %; in 4 worlds only 38 to 50 % (64106, 64107, 64109, 64110; 58 chests together). Close chests are missed more often than those 12 to 30 m away.
And it is Luanti: Genshin's chests look different. There the network must learn from the PC's own pictures, with its own rule and test. `chest_advice.allowed()` stays False until then.
Numbers per world: `docs/chest-eyes-results/test-2.json`.

`fov` is the width of the game's view in degrees. For Genshin it must be measured once on the PC: turn the camera by a known angle and see how far a distant point moves.

## The rule for the Luanti trial (written 2026-12-27, before any picture)
Chests stand in free Luanti land. The explorer's walk makes the training labels, by `looks.py` alone. The game's own knowledge (is a chest in view, and where) is used for
scoring only, never for training.

| Worlds | Seeds |
|---|---|
| Training | 63001-63030 |
| Choosing | 63031-63036 |
| **Test, once** | **64001-64010** |

**Pass, on the test worlds, both:**
1. a chest really in view, 6 to 30 metres away: at least **70 %** are pointed at within one column (about 6 degrees),
2. pictures without a chest in view: at most **5 %** get one anyway.

At least 100 pictures of each kind, or the test doesn't count. A pass says that the method works. Genshin's chests look different: the network must learn them from the pictures
of the owner's PC, with its own rule and test there.

## The game's own helpers (looked up 2026-12-27, nothing seen on the PC yet)
**Best one: the Treasure Compass**, a normal gadget of the game (wiki "Treasure Compass", revision 2210325, CC BY-SA). Used once, light streams briefly towards the nearest
chest, Mora chest, time trial, Seelie or Monetoo, and that thing is **marked on the map** with a chest icon (or a flag for the others). One mark at a time. 30 seconds until the
next use when something was found, 5 when not; opening the marked chest resets it. Each region has its own compass; the one for Mondstadt needs reputation level 6 and doesn't
work in Dragonspine.

Why this comes before the arrow: a mark on the map says **where**, not only in which direction, and the explorer already reads the minimap. Order of work:
1. PC, owner: is a compass there and equipped? Does its mark also show on the **minimap**, at its edge when far away? A few pictures with and without the mark (they stay there).
2. Studio: find that icon on the minimap -> place on the explorer's map. The same kind of check as the prompts: at least 20 from different places, 30 others, none wrong.
3. BOT: pressing the gadget key is a new action of the explorer: only in explore mode, only when the owner has switched it on.

**An arrow at the edge of the screen towards a chest:** two web searches found no description of it. The owner has seen something like it, so one screenshot decides what it is.
