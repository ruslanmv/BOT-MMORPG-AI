# Survival mode: when to fight, when to walk away

The owner asked for it on 2026-12-27: the explorer should fight on its way, but only when that is safe.
**State: built into the walking explorer (`devtools/survival/live.py`), tested only with made-up pictures. By default it only watches
and writes `survival.jsonl`: what it would have done.** Code: `devtools/survival/` (`survival.py` decides, `arena.py` is the made-up walk).

**From the PC session (real game, 2026-12-27):** one real health bar measured, and healing with the team's healer: 34% to 75%, one time.
Its first `fight()` attacked at any health and any number of enemies. Survival mode now decides.
`--fight` needs both the enemy-bar check and the meeting reviews below. The separate `--healer 1-4` option is for healing in peace.

**What the picture gives today, and what is still a guess:** a bar up to 60 of 1280 pixels wide counts as "small" (seen: one, 50 wide);
every bar counts as 10 m away; the picture shows 80 degrees. An enemy behind the camera is not seen; then being hit means: get away.

## Six states

| State | What the AI does | When |
|---|---|---|
| explore | walks as before | nothing near |
| look | stands still and looks again (3 s at most) | an enemy, and no reason against a fight so far |
| avoid | walks around | one check says no |
| fight | faces the nearest enemy, closes in, hits, steps aside after a hit, uses the skill when ready | every check says yes on 3 looks |
| escape | takes the free way with the most room | one alarm |
| stop | lets go of everything; a person looks | health cannot be read, very low, a loading screen, cannot get away |

**Starting a fight on the PC** requires the owner's switch, both checks above, at least 80% health and one clearly small enemy.
The original arena allows up to two enemies. The explorer must know its position, have two ways out, be clear of water and have
finished resting. Its worst expected loss must leave at least 55% health.

**Escape** starts if health drops below 55%, the player loses 20% in three seconds, another enemy exceeds the limit, a strong
enemy appears, the fight exceeds 25 seconds, water is close or the player takes a hit from an unseen enemy. After escaping,
wait 60 seconds before another fight.

**It learns the price.** After each fight it writes down the health lost per enemy, and plans with the worst of the last ten.

## The rule for the arena, written before its test (walks 9301-9400, once)
1. Fainted in at most 2 of 100 walks.
2. At least 100 fights, 80% of them won.
3. At most 5% of the fights were against a strong enemy or more than two.

## Result

One run, 2026-12-27, 100 made-up walks: **passed** (rule 1 yes, rule 2 yes, rule 3 yes).

| Player | Arrived | Stopped | Fainted | Fights | Won | Wrong fights |
|---|---|---|---|---|---|---|
| **Survival mode** | 100 | 0 | 0 | 385 | 349 | 8 |
| Always fight | 82 | 0 | 18 | 861 | 844 | 205 |
| Never fight | 100 | 0 | 0 | 0 | 0 | 0 |

- **Never fighting is as safe in this arena.** Fighting makes sense only when the fight itself is wanted (loot, a quest, a blocked way).
- Practice with eyes that call *every* strong enemy small (walks 1-60): 0 fainted, but 46 of 205 fights were wrong ones. Escaping saves
  it here, yet good eyes stay the first condition.
- We made the arena up ourselves: how hard enemies hit, how fast they run, how often the eyes are wrong. **It shows that the rules work together,
  and nothing about the real game.**
- What practice found: a health reading that is 1% off looked like a hit (it fled from nothing), and it turned away before it had looked often enough.

## Before it may fight in the game, in this order
1. The health-bar finder passes its check on 50 real pictures with a bar and 50 without (`healthbar.py check`). The network can replace
   it later, after its own check.
2. **Watching only:** the PC runs the decisions during a normal exploration and writes down what it would have done. No fight key.
   The owner or the PC session judges at least 50 meetings. Not one "fight" against a strong enemy or a group.
3. The helper has one new step for the attack (a left click), only for the game the owner named and only while it is in front. The
   owner approves the helper when it starts, because it runs as administrator. Never a click while the walking screen is not seen.
4. First fights next to a teleport point, one small enemy, the owner watching, hand near F12.
5. Not solved yet: which character is out, who has fainted, food for healing, cliffs, enemies that shoot from far away.

Single player only, only on the owner's PC. The game's rules forbid bots, so the account can be banned; that stays the owner's decision.

### Hit while fighting is off: walk away first

Built 2026-12-27 because the owner asked for it (`devtools/survival/leave.py`, always on, in the walking and the older step explorer). Before, the run
stopped and the character stood beside the enemy. Now, after a loss of more than 5% seen on two looks:

1. It runs away from every enemy bar in sight. With none in sight it goes back along its own trail. Never into water or a known wall.
2. It keeps one way as long as that way is good, because every turn lets the enemy catch up.
3. After about 20 minimap pixels (10 seconds) it stands and watches for 4 seconds. Hit or followed again, it goes on, 40 seconds at most.
   Health below 30% after a hit: the same, it walks away and never heals or fights. Low without a hit: it only stops.
4. **The run always ends afterwards**, and a person looks. It never attacks, heals or opens anything.

It ends at once when the health cannot be read, another character came in, or the walking screen does not come back.

**Made-up chases** (one enemy, 60% or 90% as fast as the player, gives up after a while): 20 of 20 on new worlds got away with 80-90%
health. Standing still, all 10 of 10 lost everything within 15 seconds. **Not tried in Genshin.** Harder chases
(`devtools/survival/chases.py`, 6 new worlds each): one enemy as fast as the player 6 of 6 (80-90% health left), two enemies from both
sides 6 of 6 (60-70%), an archer that stands still 6 of 6 (80%). These enemies give up after a while, as most do near their camp. Not
covered: enemies that never give up, bigger groups.

More than 2 fights it wanted with **nobody there** keep fighting off too (set 2026-12-27, before any real meeting was judged).

### First live try (2026-12-27) and what changed

Run 1 on the PC: 2.2 minutes, 29 new squares (13.2 a minute), 2 rock escapes. Then a level-10 enemy with fire hit it, and **walking away failed**: the
health bar became unreadable, the code let go of the keys after three such looks, and the enemy went on hitting (74% -> 21% -> 8%). The PC
session saved the character by hand with another one: shield, 8 hits, enemy gone. Changed:

- An unreadable health bar while the character can walk means **keep running**. Only a missing walking screen stops it.
- It sprints in bursts of 3 seconds.

### Fight or run (`strategy.py`, only with `--defend SLOT --level N`)

The owner's rule: *with a chance to survive we fight, otherwise escape.* It answers an attack and never starts a fight; starting fights stays behind the
50 judged meetings.

1. **Look:** hit, it turns until the enemy is in sight and reads the level over its bar (`levels.py`, RapidOCR in its own environment). Two equal
   readings are needed; it waits 3.5 seconds at most.
2. **Decide:** fight when the level is known, not more than 8 above the fighter's, at most two enemies, and 40% health would be left by the careful
   guess. Everything else, also anything unknown: run.
3. **Fight:** the fighter comes in, skill once, then hits; it leaves when three more of the hardest hits so far would not fit in, or below 35%.
4. **Running failed for 12 seconds:** fight back anyway, as the last resort.
5. **Learn:** every fight writes level difference, health lost and won or not to `.dev-data/enemy_eyes/fights.jsonl`. The next guess is the worst of the
   similar fights; a costly or lost one makes it run next time.

**Made-up fights** (an enemy faster than the player, red bar unreadable): weak enemy 9 of 9 won with 85% left; level unknown: it runs first, then 5 of 6 won
as the last resort and 1 got away; hard hitter: 4 of 4 left with 60%. A far stronger **and** faster one still wins. **Nothing of this was tried in Genshin**,
the level reader has not read one real level yet, and the numbers (sprint, hit rhythm, distances) are guesses until measured.

### The owner switched fighting on before the checks (2026-12-28, about 11:28 UTC)
Said to the PC session: "Please unblock blocked by its checks automatic explorer fighting, accept what we have and test on real what we got".
State then: bar check 19 of 50 pictures, 0 of 50 meetings judged, 22 enemy levels read right. **The checks did not pass and were not changed.**
A file on that PC, `.dev-data/enemy_eyes/owner_fight_ok.json` (by, words, date), lets `--fight` work; every run says `owner_decided`. Without
the file, on every other computer, the checks decide as before. Delete it to go back. Still true: one small enemy at most, never when health
is unreadable. First four runs: no enemy bar in 103 looks, so nothing is shown about fighting yet.

### First real try (owner, 2026-12-28: "try to fight"); written before it
1. **Before it, no playing:** 20 enemy levels from saved videos, read by `levels.py` and by a person. None may be read too low (too low makes a
   strong enemy look weak); "not read" is fine, then it runs. One too low: no try, repair first.
2. **The try:** `game_explore` with `defend_slot`, `fighter_level`, `healer_slot`, `meetings: true`; at most two runs of 5 minutes, from a statue,
   health 90 % or more, the owner at the PC. No items, no `--focus`, no `--fight`: starting fights stays locked until the 50 meetings are judged.
3. **It went well** when it answered at least one attack by its plan and the character was never below 25 % health. Not attacked = nothing shown.

### Judging pages on the PC (the owner liked them): start again any time
`python devtools/meeting_review/review.py --port 8765` (meetings with enemies), `quick_review.py panels` and `quick_review.py bars`
([how](../devtools/meeting_review/QUICK_START.md)). The address changes with every start, an old one stops working. The answers must lie in the
`.dev-data/enemy_eyes` of the checkout that plays: both files, `meeting_reviews.jsonl` and `meeting_reviews_other.jsonl`.

### How the PC session records meeting reviews

Only the owner or PC session can judge the private evidence. On that PC, compare the local recording with
`survival.jsonl`. Record **one line per distinct encounter** in `.dev-data/enemy_eyes/meeting_reviews.jsonl`.
Several frames, repeated looks or another wave in the same encounter count once. Include mistakes.
The `meetings` counter alone can include a stop with no enemy.

| Field | What the reviewer records |
|---|---|
| `meeting` | Unique string using the session folder and the first timestamp of the encounter |
| `only_watching` | JSON boolean. Must be true for the whole encounter |
| `enemy` | `single_small` or `strong_or_group`, judged from the recording. Keep unclear cases unresolved |
| `would_fight` | JSON boolean. True if the log proposed fighting at any point in that encounter |

Use UTF-8 and one JSON object per line. A missing file, fewer than 50 distinct reviews, fewer than 10 of them with a proposed fight, a duplicate ID,
an unresolved or malformed entry, or a proposed attack against a strong enemy or group keeps fighting off.
These are human judgments. The file check cannot authenticate a recording or detect reused footage with different IDs.
Keep reviews with the version assessed. After a detector or policy change, archive the previous reviews locally
and review the new version before considering it. A pass never switches on fighting by itself.

## Changes after the test (2026-12-27, from real fights on the owner's PC)
- **Turn and step closer.** Hitting from afar never beat a slime behind a rock (7 tries of 8 s). Now it turns towards the bar and steps closer
  before each hit, unless water or a known wall is there. The PC session won 6 of 6 fights this way with its own older code.
- **Out of reach and harmless.** After 10 s without losing anything and without an end, the enemy is left alone for 45 s. Such a fight
  teaches nothing about costs; before, it counted as an expensive loss and could have stopped all later fights.
- Checked again on 100 new made-up walks (9401-9500): 0 fainted, 99 arrived, 1 stopped to heal or ask, 400 fights, 359 won, 10 wrong ones.
  "Always fight" on the same walks: 15 fainted. Enemies out of reach do not exist in that arena, so it shows only that nothing got worse.

## Stand and fight (the owner's rule, 2026-12-29)
"I approve fight is important. The health below 10 ok fleet meanwhile fight." `drive_explore.py --stand --focus --defend SLOT --level N --healer SLOT`
(connector: `stand_slot`, `fighter_level`, `healer_slot`). Off by default; the careful rule stays as it was.

- Hit: she turns to the enemy (health bar, else the nearest red arrow, `red_arrows.py`) and fights, also when the level is unknown or there are many.
  Only an enemy known to be more than 8 levels above is run from first.
- 40 %: the healer comes in during the fight, heals and goes back out, at most every 15 s. A healer below 25 % goes out at once; a fallen one gets no key.
- Below 10 %: she gets away (teleport when it is on). Won: she explores on in the same run. In peace she still heals at 70 %.
- In the dark a dimmer bar is believed only while an arrow or a fresh loss says somebody is there. **Not measured on evening pictures yet.**

**A mistake found on the way:** the opening skill left the enemy a bar too short to be believed, and before the first click a hit did not count as
"somebody is here". She turned round and round beside it, for up to two minutes. One small enemy: won 27 % before the fix, 100 % after.

`combat/stand_test.py`, 30 made-up fights each, the real fight code (won / somebody fell):

| Hard world | Careful (35 %) | **Owner's (10 %, heal 40 %)** | Owner's, no healer | Away below 20 % |
|---|---|---|---|---|
| 1 small | 100 / 0 | **100 / 0** | 100 / 0 | 100 / 0 |
| 4 small | 47 / 0 | **100 / 0** | 93 / 4 | 100 / 0 |
| 1 strong | 0 / 0 | **70 / 4** | 14 / 0 | 57 / 0 |
| 1 strong, 2 small | 0 / 0 | **67 / 17** | 7 / 37 | 50 / 7 |

Made-up enemies: it says which rule is better, not how often somebody falls in Genshin. The price of 10 % shows only against a strong enemy with helpers;
without a healer the rule should not be used there.
