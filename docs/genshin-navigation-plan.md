# Finding the way and good places: what we have, what is next

2026-12-28. Built and tested offline only. Pull requests wait for the owner; nothing here was merged or played.

## Three layers, mostly with parts that exist

| Layer | Question | Exists | Missing |
|---|---|---|---|
| **Where to?** | which place, and is it worth it | `camps.py` (new), `teleport.py`, `statue.py` (PR 487), `places.py` quiet list | connecting them, after the PC checks |
| **Which way?** | around what is near | `explore_live.choose`, `memory.Localizer`, `detect.Blocked` (walls by place **and** direction), way eyes (off), `trip.py`, `route.py` (branch) | the route follower in `ultimate` |
| **Now** | stuck, water, health, camera | `drive_explore.py`, `detect.Walk`, `memory.Corner`, `survival/` | nothing new planned |

Rules between them: a lower layer may always say no to a higher one. The small map alone never proves that ground is safe. Without `--route` she behaves as before.

**Order of connecting, one at a time, each with its own practice test:** 1. jumps (PR 487). 2. The level-up loop writes camp events, nothing listens. 3. `next` chooses the place. 4. The way from the waypoint to the camp with the route follower.

## Review of PR 486 (route around rocks), head c43e698 into feature/route-walk

**Good to merge into `feature/route-walk`, in my view.** The owner decides.

- **The cause is right.** A stall cost 4.5 points for that compass direction for the rest of the walk. Now it counts for the decision at hand; the wall stays remembered where it is.
- **Reproduced here:** 24 of 24 building worlds, worst 23.5 px (world 116), no water. Worlds 104, 105 and 114 fail on 9a854e0 with 6, 2 and 4 of 8 checkpoints, exactly as reported. 164 tests passed, none skipped. Worlds 201-216 were not run.
- **Small point:** on a route the line also forgets the 3 points from a climb before the next choice. The wall is still remembered at its place, and all worlds pass, so no change is asked for; a comment would help.
- **Before the route branch goes into `ultimate`:** `drive_explore.py` and `lessons-learned.md` conflict, because `ultimate` has gained the way eyes and the camp round since. That comes from the branch's age, not from this pull request. Repeat the 24 worlds after that merge.
- The Test 01 line is not measured (scale 1.0 is a placeholder). The owner's clean map picture and one own walk are still needed.

PRs 481 to 485 are in `ultimate`. What 487 repairs in them: 482 made waypoint jumps safe, the statue jump had its own unsafe copy.

## Handoff

**PC (private pictures stay there, no fight or walk without the owner):**
1. Finish the two way-eyes checks first (already prepared).
2. PR 487: run `statue.py` on saved map pictures; are the spots statues, also right of x = 940? Does an open panel change the right part of the picture by 12 or more?
3. PR for camps: turn the five good fights (6 to 16 seconds) and the empty rounds into events and `replay` them. Send counts only.
4. Then, with the owner watching: one landing at Dawn Winery, then Starfell Lake (an enemy was near there once), and the way back on foot.

**Video session:** nothing to film yet. A good scene later: she skips an empty camp and walks to a full one. Say "practice" for made-up worlds.

**Enemy seen before its health bar:** `enemy_eyes/eyes.py` exists with its rule (80 % found, 1 false alarm a minute, 100 ms). It was never tried on game pictures. It needs marked pictures from 8 places on the PC, so it stays off.
