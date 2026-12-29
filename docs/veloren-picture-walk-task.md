# Veloren: walk a path from the picture alone (keys and mouse)

The first lesson an AI needs in any third-person open-world RPG: see the path, hold W, turn the camera with the mouse and
arrive. Players' recordings can teach it but cannot test it; here the AI really walks, in our own offline world, and is
measured. Our quest network gets the ground heights from the game, which other games do not give. This one gets
**only the picture**, 160 x 90, ten a second, the size and speed of the app's own recordings.

**Rule, written 2026-12-26 before any recording or training**
- **Controls:** W A S D, space and mouse turns through our own patched client (`devtools/veloren/pilot/`). The map,
  position and path finder are used only to record the teacher, to correct training runs and to score.
- **Route:** one fixed route of 30-120 s in practice world 1103 (changed from 1101 and 60 s before any
  training, see the log), from a town along a path. Chosen by the teacher being
  able to walk it, not by how well the AI does.
- **Training:** any number of runs on that route, including runs that start wrong or are pushed off the path.
- **Two simple players to beat:** hold W and never turn; and the best single fixed turn.
- **Final, once, network frozen by sha256:** 20 runs with start places up to 4 m aside and headings up to 40 degrees off,
  drawn from seed 9001 and never used in training. Arrived = within 6 m of the goal within twice the teacher's time.
- **PASS:** at least 12 of 20, and at least 6 more than the better simple player on the same 20 starts.
- **Told as well, not part of the pass:** the same network on a route it never saw. A pass says that it learned **this**
  route, not that it can walk anywhere.
- Crashes and missing runs count as not arrived.

## Log
- 2026-12-26 01:45: the patched client works on the first run: 10.1 pictures a second in a hidden window, W walked 16.9 m
  in 5 s, a mouse turn of 0.5 turned the camera by 0.5 both ways, no drift while standing, GPU 64 C, the PC's own mouse
  untouched. Building it needed the real window icon from the installed game (a light checkout holds placeholders).
- 2026-12-26 02:05, **world changed before any recording or training:** in world 1101 the teacher arrived in only 3 of 8
  directions (180 m) and most pictures were nearly black (dense jungle). A look at the other practice worlds: 1102 starts
  in an arena, 1104 in a fight, 1105 and 1106 in snow without a path; 1103 is bright, with a wide brown path. The
  teacher walks 180 m in about 25-35 s here, so a route of 60 s would be very long: the lower limit is now 30 s.
- 2026-12-26 02:16, **route chosen before any recording:** scouting in world 1103, eight directions of 200 m: the teacher
  arrived in 5, in 22-27 s. Chosen: south-east (brown ground ahead in 46% of the pictures out, 55% back), made 270 m long
  so that it takes 30 s or more. If the teacher cannot walk it three times out of three: south-west, then east, same
  length. Training: 10 teacher walks with pushes, then up to 5 rounds of train, 10 practice walks, 10 corrected walks;
  the network with the most practice arrivals is frozen.
- 2026-12-26 02:26, first try stopped before any recording: the teacher walked the 270 m route twice (40.9 s and 30.2 s)
  but got stuck on the way back. **Changed:** our own offline server now puts the character at the start (its "goto"
  command) before a walk, for the teacher, the network and the simple players alike. Nothing is moved during a walk.
- 2026-12-26 02:30, still before any recording: the placement works, but the game's path finder walked the route in 30.4 s
  and then stood still for over a minute on the very same route. **New teacher:** the path finder only finds one good
  walk; the teacher then follows that line (6 m ahead, jumps when blocked) and must arrive 3 times out of 3. Lesson for
  every game: check that the teacher does the task every time before recording it.
- 2026-12-26 02:33: the line teacher arrived each time in 23.5 and 25.6 s. That is below the 30 s this rule asks for, so
  the route was made longer (350 m, same start and direction) instead of changing the rule. Nothing from the shorter
  route is used.
- 2026-12-26 03:06, **practice:** route south-east, 350 m, teacher 32.3 s. After round 1 (10 teacher walks with
  pushes, 3388 pictures, under a minute of training) the network arrived in 10 of 10 practice walks, so no more rounds
  were needed. The best single fixed turn (+0.004) arrived in 0 of 3. **Frozen for the final:** round1.pt, sha256
  778e07d8cb2a9a79e6eaab71c0ffa72c3d35ef2447094562a613600a85595217.
- 2026-12-26 03:53, **FINAL, played once: PASS.** Network 20 of 20 (29.3-32.9 s, the teacher takes 32.3 s), hold W 0 of 20,
  fixed turn 0 of 20 (both ended 230-275 m from the goal). No crashes, no missing runs. It learned **this** route from ten
  teacher walks (about 6 minutes of play, 3388 pictures). What made the difference: a teacher that arrives every time, starts
  that are a little wrong, and pushes to the side that the teacher corrects. A player's recordings need the same.
- 2026-12-26 04:05, **what it uses (not part of the pass), 5 practice starts each:** whole picture black: 0 of 5; only the
  minimap covered: 4 of 5. So it walks by looking at the world. The route planned as "never seen" (south-west, 350 m)
  could not be walked by the path finder either (5 tries); the east route is tried instead.
- **Correction 2026-12-26 05:21:** the network of the final learned from **eight** of the ten teacher walks (2,700 pictures, about
  4.5 minutes); the other two were only used to watch the learning. The result itself is unchanged.

# Lesson 2: how many walks does a 3-minute way need?

A player will record a way of about 3 minutes only a few times. This measures what that can give, before asking anyone.

**Rule, written 2026-12-26 05:21 before any recording of this route**
- **Route:** one way of 120-300 s in world 1103 without crossings, through given points (found by the path finder, then walked by
  the line teacher 3 times out of 3).
- **Recording:** 8 teacher walks with a start that is a little wrong and a push only every 8-15 s, closer to a person than in
  lesson 1. No corrected walks of the network afterwards.
- **Practice:** the network learns from the first 2, 4 and all 8 walks and tries 6 practice starts each (arrive within twice
  the teacher's time; a practice walk ends early when it is 60 m off the way).
- **Final, once, network frozen:** only if one amount arrives in at least 5 of 6. 12 new starts, seed 9002; PASS = at least 8 of
  12 and at least 4 more than the better of hold-W and the best fixed turn.
- **Safe walking (added 2026-12-26 08:20, before any recording):** nothing can hurt the character (our own server's "buff"
  command before every walk), the same for the teacher, the network and the simple players. This lesson is about finding the
  way; in the search for the line a creature killed the teacher three times in a row.
- It is the teacher's steady walking, not a person's: a player will probably need more, not less.

**Result of lesson 2 (2026-12-26 09:06): not learned, no final.** The way takes the teacher 125-132 s. The network arrived
0 of 6 with 2 walks, 0 of 6 with 4 and 0 of 6 with 8; mostly lost after 15-40 s, once after 118 s. On pictures of the teacher's walks its
turns look very good (error 0.04 against 0.22 at the start): **a good number on recorded play says little about walking
alone**. (These runs learned from every walk, so that number is from walks it had seen.)

# Lesson 3: do small mistakes and corrections in the recording make the difference?

Lesson 1 passed with ten short walks and a push every 3-7 s; lesson 2 failed with a push only every 8-15 s. A player can
drift off the way and come back on purpose, so it is worth knowing before we ask for more walks.

**Rule, written 2026-12-26 09:10 before any recording for it:** the same way, 8 new teacher walks with a push every 3-7 s;
the network learns from 4 and from all 8, and tries the same 6 practice starts with the same limits. Nothing else changes. Final exactly as
in lesson 2 (at least 5 of 6 in practice first; seed 9002; at least 8 of 12, and at least 4 more than the simple players).

**Result of lesson 3 (2026-12-26 10:07): not learned, no final, but much closer.** 0 of 6 with 4 walks, 0 of 6 with 8. With 8
walks and a push every 3-7 s the network was **never lost**: all six walks stopped about half way, near the same spot, and
stayed there. In lesson 2 all eight-walk tries were lost. So small mistakes and corrections help to stay on the way, and one hard spot was left.

# Lesson 4: record again only where it fails

A player can do the same in any game: see where the AI fails, walk that piece a few more times, learn again.

**Rule, written 2026-12-26 10:15 before any extra walk:** start from the 8 walks of lesson 3. After every practice (the same 6
starts and limits; a try also ends after 25 s on one spot), find at most 3 spots where it failed and record 4 short teacher walks at each: from about
20 m before the spot to about 40 m after it, with the same pushes. Learn again from everything, at most 4 rounds. Final exactly as in lesson 2 (at least 5 of 6 in
practice first; seed 9002; at least 8 of 12, and at least 4 more than the simple players).

**Result of lesson 4 (2026-12-26 10:43): not learned, no final.** 0, 0, 0 and 1 of 6 after four rounds; the tool then stopped on an
extra walk without pictures. The same network that was never lost in lesson 3 was lost in all six tries here, so "never lost" was not a stable result.

**The route was wrong (found 2026-12-26).** The longer way was joined from four points. The first is a dead end: the way goes there, turns
round and comes back over itself (62 m of way between two places less than 8 m apart), and nothing in the picture marks the turn. A player that sees
only the last half second cannot know which of the two times it is. Most failures were there. So lessons 2 to 4 say nothing about how
many walks a longer way needs, nor whether more corrections help. The passed 350 m way does not come back to itself. The tool now refuses such ways.

# Lesson 5: a longer way that only goes forward

**Rule, written 2026-12-26 before the way was chosen:** from the same start, try eight directions in a fixed order (135, 180, 0, 90, 225, 45, 270,
315 degrees), four pieces of 140 m each. Take the first way that does not come back to itself and that the teacher walks 3 of 3 times in 60 to 150 s.
Record 8 walks with a push every 3 to 7 s, learn, practise on 6 starts; if fewer than 5 arrive, extra walks where it fails as in lesson 4, at most 3
rounds. Final exactly as in lesson 2 (at least 5 of 6 in practice first; seed 9002; at least 8 of 12, and at least 4 more than the simple players).

**Changed 2026-12-26 11:05, before anything was recorded or learned:** six pieces of 140 m instead of four. With four pieces the teacher needed only 48 to 59 s
in the first three directions, so the 60 s of the rule could hardly be reached. Everything else stays, also the order of the directions.

**Practice of lesson 5 (2026-12-26 11:33): 6 of 6** with the 8 recorded walks alone, no extra walks. The way: 135 degrees, the first direction, teacher 73 s.
The network (patch0) is frozen; its final is played once.

**Final of lesson 5: interrupted on 2026-12-26 12:50, not finished.** After 5 of the 12 starts the game window sent no picture for 5 seconds and the tool stopped (no crash in
the Windows log; cause not known). Until then: our network 5 of 5, hold W 0 of 5, fixed turn 0 of 5 (its fifth walk was the one cut off).

**How it goes on, written before it does:** the same frozen network, the same 12 starts, only the walks that are missing. The finished walks count as they are. A walk
of ours that a fault ends stays "not arrived"; a walk of a simple player that a fault ended is played again, so a fault never helps us. The rule to pass is unchanged.

**Final of lesson 5: PASSED, 2026-12-26 15:24.** Continued as written above, same frozen network (sha256 faae875a511ebebb...). Of 12 starts: our network 11, hold W 1, fixed turn 0
(to pass: at least 8, and at least 4 more than the better simple player). It learned a way of about 73 seconds from eight teacher walks, from the picture alone.
What it does not show: other ways, enemies (nothing can hurt the walker here), or a way that turns back over itself (lessons 2 to 4 failed on that).

**Films, 2026-12-26 17:03 (demonstrations, new starts):** two walks of the frozen network in 1920x1080 at 60 a second. The first arrived (77.8 s), the second left the way and did not arrive.
The owner approved publishing this network as a public model (2026-12-26). (Taken back the same day, see the next note.)

**Hidden (owner, 2026-12-26).** The longer-route walker was public for about an hour; the owner then judged the method too
simple (one learned route, half a second of memory) and asked to hide it until the explore engine
([explore-engine.md](explore-engine.md)) is ready. It is off the approved list, its Hugging Face page is private and it
has no Game Library card. Its result (11 of 12 on its one route) stands. It stays as the baseline the new engine is
compared with; `devtools/veloren/package_walker.py` rebuilds the package from the frozen network.
