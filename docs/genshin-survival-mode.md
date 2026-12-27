# Survival mode: when to fight, when to walk away

The owner asked for it on 2026-12-27: the explorer should fight on its way, but only when that is safe.
**State: the decisions are built and tested in a made-up arena. Nothing presses a fight key in the game yet.**
Code: `devtools/survival/` (`survival.py` decides, `arena.py` is the made-up walk).

## Six states

| State | What the AI does | When |
|---|---|---|
| explore | walks as before | nothing near |
| look | stands still and looks again (3 s at most) | an enemy, and no reason against a fight so far |
| avoid | walks around | one check says no |
| fight | faces the nearest enemy, closes in, hits, steps aside after a hit, uses the skill when ready | every check says yes on 3 looks |
| escape | takes the free way with the most room | one alarm |
| stop | lets go of everything; a person looks | health cannot be read, very low, a loading screen, cannot get away |

**A fight needs every check to say yes:** fighting is switched on for this run by the owner; the enemy detector passed its check;
health 80% or more; at most 2 enemies; all of them small and surely so; no water close by; the place is known; two free ways out; not
resting after a lost fight; and the health it would cost, at worst, still leaves more than 55%.

**An escape needs one alarm:** health below 55%; 20% lost within 3 s; a third or a strong enemy comes; 25 s of fighting; water close by;
hit without seeing by whom. After that: no new fight for 60 s.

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
1. The enemy detector passes its check on new places, with real pictures (`devtools/enemy_eyes/`).
2. **Watching only:** the PC runs the decisions during a normal exploration and writes down what it would have done. No fight key.
   The owner or the PC session judges at least 50 meetings. Not one "fight" against a strong enemy or a group.
3. The helper needs one new step for the attack (a left click), only for the game the owner named and only while it is in front. The
   owner approves it once, because that program runs as administrator.
4. First fights next to a teleport point, one small enemy, the owner watching, hand near F12.
5. Not solved yet: which character is out, who has fainted, food for healing, cliffs, enemies that shoot from far away.

Single player only, only on the owner's PC. The game's rules forbid bots, so the account can be banned; that stays the owner's decision.
