# Xonotic team fighter: hit enemies, never allies (plan and rule, written before any recording, 2026-12-26)

**Asked by the owner (2026-12-26):** a top free shooter, a model that knows how to fight and tells enemies from allies.

**Game:** [Xonotic](https://xonotic.org/) 0.8.6, GPL-3.0, free, 🟢 eligible. Our own offline matches against the game's own
bots, on the Windows PC. No public server.

**Why Xonotic:** the best-looking of the free shooters we looked at; team matches with bots; its game code is open, so it can
label every picture for us (who is where, enemy or ally, really visible or behind a wall). Also looked at: Red Eclipse 2
(free, good second choice), Unvanquished (base building makes a first fighting lesson harder), OpenArena (older look).
Our earlier Xonotic bot changed the game's own bot from inside and gained too little (`docs/xonotic-task.md`). This is a
different thing: a player that sees the picture and uses keys and mouse.

## The player (hybrid, said so everywhere)
- **Learned eyes:** for every part of the picture: enemy, ally or nothing, and how far. Labels come from the game's own
  code in training matches only; it is never read while the AI plays.
- **Short fixed rule:** no enemy → walk on and look around; enemy → turn to it; enemy in the crosshair and **no ally in the
  line of fire** → shoot; hurt → step aside.
- Built from `docs/first-person-ai-kit.md`. Later, a learned student with a memory can replace the fixed rule.

## Lessons, in order
1. **See:** enemy or ally, on maps it never saw. 2. **Aim:** standing still, turn and shoot at bots. 3. **Fight:** a whole
team match with walking.

## Maps (never mixed)
| Use | Maps |
|---|---|
| Training | stormkeep, solarium, afterslime; from 2026-12-26 16:58 also atelier, boil, bromine, darkzone, erbium, finalrage, fuse, opium, runningmanctf, trident, warfare, xoylent |
| Practice (tuning allowed) | catharsis, glowplant |
| **Final (once)** | dance, implosion, silentsiege, vorix |

## Pass rule for lesson 3
20 matches of 3 minutes (5 on each final map), 3 against 3, our player plus 2 bots against 3 bots, bot skill 4, teams
swapped every match, allies can be hurt (friendly fire on). The same seat is also played by two simple players: **spin**
(turn and shoot) and **walker** (walk, turn when blocked, always shoot). Run once with the frozen player. PASS if all hold:
1. it kills more enemies than the better simple player in **at least 14 of 20** matches, **and**
2. it kills **at least twice as many** in total, **and**
3. **at most 10%** of the damage it does hits allies.

Also reported: deaths, the same seat played by the game's own bot, and all three lessons' checks. A fail is written down here.

## Progress log
- [Experimental temporal detector and controller](xonotic-temporal.md) with offline tests and a synthetic CPU
  benchmark. The current match runner still uses the original fighter. Training and match evaluation are pending.
- 2026-12-26: plan written. Next: start the game on the PC, one picture, one key, one mouse turn, one label.

## Log

- 2026-12-26: first trials. Joining: one command at a time (the game drops quick second commands). Exploring: walk straight, look around now
  and then; an enemy was in 71 of 400 pictures. Pictures taken while turning are left out: their boxes stood beside the fighter. Aim: turning only
  towards the last place stayed 4-5 degrees behind a running enemy; now it moves along with it (below 2.5 degrees in a simulation, not yet tried in the game).
- 2026-12-26, before the first training of the eyes: focal loss, half of the shown pictures with a fighter, zoom and shift, red and blue swapped (then it is
  the other team's match), averaged weights, and the whole picture as context (our own team's colour). Judged on the practice arenas
  catharsis and glowplant only; the final arenas stay unseen. The pass rule is unchanged.
- 2026-12-26 12:18, the score labels work: 3 kills in the labels and the same 3 in the game's own log (before the fix everything after the eighth value was 0).
- 2026-12-26 12:18, **the first eyes (player A) are too weak**: trained on 5000 pictures of the training arenas, checked on 800 pictures of catharsis and glowplant.
  Enemies found 102 of 149, allies 15 of 169, side mixed up 58 times, 367 of 571 answers where nobody stands. On the training arenas: 934 of 1015 enemies, 274 of 350
  allies, 1930 of 3248 answers with nobody there. Few allies were in the recordings. The new clips have more matches, both sides and unbroken time; A is checked again on them.
- 2026-12-26 13:17, **found: the boxes were beside the fighters**. The window was filmed at the 10 pictures a second that we play with, and each step on the way held one
  picture back, so a picture was about 0.24 s old when it arrived (measured in all 8 clips by where the team colour is). Labels, and the aim, belonged to a later moment.
  This also spoiled the training of the first eyes (player A), so their weak result says little about that network. Now: filmed at 60 a second, only the newest picture is
  used (about 0.05 s old, one clip), and `learn.py` measures the age of each clip and gives every picture the boxes of its own moment. Checked by eye on 12 pictures.
- 2026-12-26 14:47, the first training of B (CNN) and C (CNN with memory) is **not a result**: only 3 enemies and 43 allies were left to count on the practice arenas. Pictures taken
  while turning were left out, and the player turned whenever it saw somebody (95 of 100 fighters lost). It also **swung to and fro**: it turned 5 times faster than asked.
  Reason: the new safety timer lets go of the keys after 0.4 s, also in the middle of measuring the turning speed at the start. All 20 clips since the timer are affected; not used.
- 2026-12-26 15:28, fixed: the order is repeated while measuring, and the turning is checked afterwards (the match does not start if it is wrong). One new clip: turning changes
  direction in 0 of 64 steps (before: 90%), the boxes are right in fast turns too (12 pictures by eye; 85% by team colour), 2 kills in a minute. 16 new clips go to `clips2`.
- 2026-12-26 16:50, **B (CNN) trained on the 12 new clips of three arenas**, checked on catharsis and glowplant: enemies found 47.5% of 265 (56% of its answers right), allies 30.8% of 91
  (24% right), the side mixed up once, screen 99.7% and own team 100% right. On a training clip it finds 99 to 100% of all sizes, on glowplant about half, also big and clearly
  visible fighters: it knows the look of three arenas, not fighters in general.
- 2026-12-26 16:58, **change, written before anything of it is recorded:** twelve more arenas for training (all other team deathmatch arenas of the game), 2 clips of 800 pictures each,
  red and blue. Practice and final arenas stay as they are, and nothing of them goes into the training. Then B and C are trained again on everything and checked on the same practice clips
  plus six more (catharsis had almost no fighters). The rule for the final does not change.
- 2026-12-26 19:10, **fifteen arenas did not help**: on the ten practice clips (816 enemies, 323 allies) B finds 38.2% of the enemies (three arenas: 37.6%), C with memory 36.4%, about
  25% of the allies. A (first eyes, new data) finds 76.5%, but only 1 of 10 of its answers is right and it mixes the sides 97 times. So "it memorised three arenas" was at most a
  part of the reason. A first trial of two short matches: B 0 kills, the turning player 1.
- 2026-12-26 19:15, looked at the misses (`diagnose/misses_sheet.py`): the boxes are on the fighters and their time is right (moving them 0.1 s either way finds fewer), but big, bright,
  fully visible fighters are missed. The small network, trained from nothing, does not learn what a fighter looks like in general.
- 2026-12-26 19:20, **next try, written before it runs:** player D = the same outputs on top of a network that already knows everyday pictures (EfficientNet-B0, ImageNet weights), without
  and with stronger variation (zoom, contrast, colour strength). Same training clips, same practice clips. It goes on to practice matches only if it finds **at least 60% of the
  enemies with at least 55% of its enemy answers right**. The final arenas and the final's rule stay untouched.
- 2026-12-26 20:25, **player D did not pass its rule (60% of the enemies), but it is much better**: same ten practice clips, D plain finds 50.5% of the enemies (80.0% of its enemy answers
  right), D strong finds 57.7% (86.7% right). Allies found: 40.9% and 43.3%. Sides mixed up 6 and 8 times. An ally in the middle of the picture is still missed 6 of 19 times.
  No practice matches with it yet.
- 2026-12-26 20:50, **seen, but not sure enough** (`diagnose/found_by_sureness.py`, D strong, practice clips): enemies found / enemy answers right at sureness 0.3: 70.1% / 59.7%, 0.4: 65.1% / 75.8%,
  0.5: 57.7% / 86.7%, 0.65: 31.9% / 92.2%, 0.8: 4.0% / 94.3%. The player (`temporal/motor.py`) aims from 0.65 and shoots only from 0.80, so with these eyes it would hardly ever shoot. Those
  marks were chosen before any eyes existed. The miss at 0.5 stays a miss: the rule is not read again with a lower mark. What is still missed on glowplant: small, dark, half hidden fighters,
  some behind our own weapon or an explosion, and a few clear ones.
- 2026-12-26 20:50, **next try, written before it runs:** D big = D strong, but it looks at the picture at twice the size and trains 20 rounds instead of 12. Same clips, same rule at 0.5:
  at least 60% of the enemies, at least 55% of the enemy answers right. If it passes, the player's marks are set again on practice arenas only, with allies always counted from a lower
  sureness than enemies, and the picture must still be judged in time (measured in `play.py`).
- 2026-12-26 21:20, **D big stopped after 2 of 20 rounds**: the PC restarted by itself at 21:09 while it was training. The last saved round (2) is whole, so the same command goes on from
  there. No result yet. Nothing heavy runs again on that PC until its owner says so.
- 2026-12-26 22:35, **how the player's marks will be chosen, written before any match, and only if D big passes its rule:** `play.py practice` on catharsis and glowplant with three settings
  (aim / shoot): 0.65 / 0.80 as now, 0.50 / 0.60, 0.40 / 0.50; four matches of 1.5 minutes per arena and setting, the same for every setting. The one with the most kills among those with at
  most 10% of their damage on allies is taken; with a tie the higher marks. A person who may be an ally blocks the shot from 0.30 on in every setting. These are few matches: they choose a
  setting, they prove nothing. The proof is only the final, with everything frozen.
- 2026-12-27 01:35, **D big passed its rule**: on the same ten practice clips it finds 67.6% of the enemies (needed 60%), 86.0% of its enemy answers are right (needed 55%). Allies found
  57.9% (77.0% right), sides mixed up 4 times, screen 99.4% and own team 100% right. Weak spot: an ally in the middle of the picture is still missed 6 of 19 times at 0.5 (5 at 0.3).
  At 0.4: 73.4% / 78.8%, at 0.65: 54.7% / 92.3%, at 0.8: 27.5% / 97.0%. The practice clips have now been used to choose between several eyes, so these numbers are a little friendly;
  only the final counts. The practice matches with the three settings above come next.
- 2026-12-27 02:52, **practice matches with D big: it sees, but it does not win fights yet.** Eight matches of 1.5 minutes per setting (aim / shoot): 0.65 / 0.80: 0 kills, damage 80 on enemies;
  0.50 / 0.60: 1 kill, 124; 0.40 / 0.50: 0 kills, 110. No damage on allies in all 24. An enemy was seen in 4 to 7% of the pictures. Same matches: turning player 0 kills, 8 on enemies, 4 on
  allies; walking player 0 kills, 134 on enemies, 41 on allies. By the written rule 0.50 / 0.60 is taken, but one kill proves nothing about the setting. Answers take 31 to 36 ms
  (19 of 20 within 54 ms), so speed is not the problem. No final with this player: first find out what happens between seeing an enemy and hitting him.
- 2026-12-27 03:26, **the aiming rule was the weak part, not the eyes** (`diagnose/from_seeing_to_hitting.py`, four practice matches of 1.5 minutes each, same arenas and seeds). With the
  game's labels as perfect eyes: the first rule has its crosshair on a visible enemy in 11% of the pictures (damage 323, 1 kill), the new rule `fighter.Sharp` in 42% (753, 6 kills). With
  the learned eyes: 14% (122, 1 kill) and 19% (345, 0 kills). No damage on allies. `Sharp` knows its own turning since the picture was taken, counts how its own side steps move the enemy
  across the view, goes on turning for 0.45 s when he is missed (never shooting then) and levels the view afterwards. It was tuned in `diagnose/aim_simulation.py`, not in the final arenas.
  Few matches and very different meetings (0 to 136 pictures with an enemy): only big differences mean something. Next: the trigger (it waited for the crosshair twice in a row) and 15
  instead of 10 answers a second.
- 2026-12-27 03:52, **first real kills, and 15 answers a second** (six practice matches of 1.5 minutes each, learned eyes, marks 0.50 / 0.60, trigger: two looks in a row at the same enemy):
  10 a second: 3 kills, damage 307, on allies 0; 15 a second: 5 kills, damage 633, on allies 5 (0.8%). More damage at 15 comes mostly from more time with an enemy in view, per picture
  with an enemy it is the same (92 and 91), so the difference may be luck; 15 is taken because the small world agrees. Our turning works about 0.055 s after a picture arrives, not 0.035 s
  (5400 steps): corrected to 0.05. New: an enemy lost from view is followed for 2.5 s to where he was. Next: eight practice matches against both simple players.
- 2026-12-27 04:39, **rehearsal on the practice arenas: much more damage, still hardly any kills.** Eight matches of 1.5 minutes each: ours damage 664 on enemies, 0 on allies, 1 kill, 9 deaths;
  turning player 70 / 16 / 0 kills; walking player 76 / 0 / 0 kills. The final counts kills, so this player is not ready for it. (The twelve matches before had 8 kills, 4 of them in one match: kills
  come in lumps, eight short matches say little about them.) An enemy was seen in 5% of the pictures only. Next: how often are enemies near but outside the view, and a look all around
  while walking on in the same direction (`Sharp.look_around`), with and without in the same matches.
- 2026-12-27 05:04, **looking all around did not help** (six practice matches of 1.5 minutes each): an enemy in view in 14.1% of the pictures with it, 15.5% without; 3 and 5 kills, damage 1059 and 935;
  on allies 8 and 0. Switched off. In 16% of the pictures an enemy could be seen from where we stand but was outside the view. New trigger: it asks where the crosshair will be when the shot
  leaves (picture 0.05 s old, answer works 0.05 s later), about 10% more hits in the small world; whoever may be an ally blocks the shot anywhere on the way of the crosshair.
- 2026-12-27 05:12, **when this player goes to the final, written before the matches:** 16 practice matches of 3 minutes (catharsis, glowplant). The simple players had no kill in 32 practice matches,
  so being ahead means at least one kill. Ready if it has a kill in at least 13 of the 16 and at most 5% of its damage is on allies. If not, it is improved further and the final stays untouched.
- 2026-12-27 06:00, **not ready for the final, by the rule above**: 16 practice matches of 3 minutes, a kill in 7 of them (needed 13), 12 kills in all (glowplant 11, catharsis 1), 34 deaths, damage
  3051 on enemies and 221 on allies, 6.8% (at most 5% allowed), 174 of it in one match. The final stays untouched. Next: the same rule with the labels as perfect eyes, to know how much is
  left in the eyes and how much in moving and shooting, and traces with the allies in them, to see how they were hit.
- 2026-12-27 06:41, **what holds it back: the eyes and meeting enemies** (practice matches of 3 minutes, the same rule for both). Labels as perfect eyes, 8 matches: 18 kills, a kill in 6 of 8, damage 3158,
  crosshair on a visible enemy in 53% of the pictures. Our eyes, 4 matches on glowplant: 1 kill, damage 515, 17%; no target in 36% of the pictures with an enemy. In two of the 8 matches with
  perfect eyes hardly any enemy was met (1.6% of the pictures) and there was no kill, so better eyes alone would only just reach 14 of 20. Allies: with perfect eyes 97 damage (3%),
  almost always at allies outside the picture close to a fight. The hits of our eyes on allies in `ready1` (221) could not be explained: none happened in these four matches.
- 2026-12-27 08:55, **quicker answers, the rule written before any match with them** (`diagnose/answer_time.py`). The network's 19 ms are mostly the processor handing over its steps one by
  one. Recorded once and started with one call it takes 12 ms with the same answers to the last digit; half precision and merged layers did not help. Second change: answer to the next picture
  that arrives, not to one that already waited up to 16 ms. Both are an option and off. They are taken only if all of this holds, else the player stays as it was:
  (1) the same answers on the practice pictures; (2) in the game half of the answers come at least 8 ms sooner, the slowest 5% not later, and the keys are not let go more often;
  (3) in 8 practice matches of 3 minutes each, before and after in turns on the same arenas and seeds: more damage on enemies, not fewer kills, the crosshair on a visible enemy in a larger share
  of the pictures, and at most 5% of the damage on allies. Eight matches cannot prove a small gain; they protect what works. The rule for going to the final does not change.
- 2026-12-27 09:50, **quicker answers taken: every part of the rule holds** (`diagnose/before_after.sh`, 8 matches of 3 minutes each, in turns on the same arenas and seeds). Before / after: half of the
  answers within 33.6 / 7.9 ms, 19 of 20 within 53.8 / 17.9 ms, keys let go 0 / 0; damage on enemies 963 / 1859, kills 4 / 7, crosshair on a visible enemy in 16% / 21% of the pictures with one,
  damage on allies 24 (2.4%) / 32 (1.7%). An enemy was in view about equally often (1701 and 1689 pictures), so the gain comes from the fights and not from more meetings. Eight matches: the size of the gain
  is uncertain. A kill in 3 of 8 matches in both, none on catharsis: in two of its four matches nobody was met. So this player would still not pass the readiness rule, and the final stays untouched.
  `play.py --first-answers` is the player from before. Next: meet more enemies.
- 2026-12-27 09:50, **the PC**: a small script that only reads JSON crashed (access violation) in 4 of 170 runs with the same input. All four were on processors 4 to 7 or left to Windows, none of 108
  on the others (`devtools/windows_pc/same_answer.py`); the six corrected errors that Windows logged were on the same two cores. 48 later runs on 4 to 7 were clean, so it is rare and not proven.
  The matches and trainings run on processors 16 and up. BIOS from 2024-04.
- 2026-12-27 13:20, **walking after a far ally, the rule written before any match with it.** In two of four catharsis matches nobody was met, and with perfect eyes an enemy was in view in 1.6% of
  the pictures of the worst matches. Allies (bots) go where the fights are. New switch `Sharp.FOLLOW`: when nobody is to be fought or hunted and an ally is seen far away (smaller than 0.3 of the
  picture), it walks towards the farthest one; walls, hunting and fights go first, and shooting rules do not change. Off by default. It is taken only if all of this holds, else it stays off:
  in 8 practice matches of 3 minutes each, with and without in turns on the same arenas and seeds (seeds 40 to 47, quick answers in both): (1) an enemy in view in more pictures; (2) not fewer kills;
  (3) at most 5% of the damage on allies; (4) keys let go not more often. Eight matches protect what works, they cannot prove a small gain. The rule for going to the final does not change.
- 2026-12-27 13:55, **walking after a far ally: rejected, it stays off** (`diagnose/before_after.sh ... XON_FOLLOW`, 8 matches of 3 minutes each, in turns, seeds 40 to 47). Without / with: an enemy in view
  in 2021 / 1320 pictures, kills 5 / 3, damage on enemies 1742 / 1230, on allies 32 (1.8%) / 33 (2.6%), keys let go 1890 / 2932. Parts (1), (2) and (4) of the rule fail. With it, two catharsis matches had
  0 and 1 pictures with an enemy. Likely: an ally ahead finds the enemy first and fights him, we arrive late behind him, and his body is in the way. Next idea to measure before building: where the enemies come
  from (doors, item spots) on the practice arenas, from the game's labels.
