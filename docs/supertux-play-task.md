# SuperTux: does our player reach the end of levels it never practised on? (rule written 2026-12-29, before any player exists)

**Game:** SuperTux 0.6.3 (GPL-3.0 code, CC-BY-SA / GPL art; `apt install supertux`, https://www.supertux.org/), offline, a
private Xvfb window, CPU only. 🟢 distribution eligible.

## Feasibility check (2026-12-29): passed

`devtools/supertux/harness.py` (shared tool: any SuperTux level becomes a play world):
- **Control:** keys into the game window with xdotool (Right, Left, Space). Checked: Tux runs and jumps.
- **Score from the game itself:** a copy of the level gets one init-script that prints Tux's position every 0.1 s of game
  time (`BOTPOS tick x y`). A restart of the tick at 0 is a death. The level counts as **finished** when Tux reaches the x
  of the level's own `endsequence` trigger (read from the level file). Runs in real time on the CPU (10 readings/s).
- **Levels:** 50 of the 54 story levels of world 1 (Icy Island) and world 2 (Rooted Forest) have an end trigger; the 4
  boss/challenge levels without one are left out.
- Probe (hold right, jump every 0.75 s) on Welcome to Antarctica: reached x 1,284 of 8,960, 2 deaths in 60 s.

## Task

Play one level from the start; it ends when Tux reaches the end trigger or after **180 s** (wall clock). Deaths are
allowed (the level restarts as in the game). One run per level.

## Splits (by a stable hash of the level name, `sha256("stx-play-final:" + name) % 4 == 0` is final)

- **Practice (35 levels):** all the other world 1 and world 2 levels with an end trigger. Any number of runs.
- **Final (15 levels, never played by any version before the final):** world1/23rd_airborne, between_glaciers, into_stars,
  living_inside_fridge, miyamoto_monument, or_just_me, path_in_the_clouds, somewhat_smaller_bath, under_the_ice;
  world2/ancient_ruins, ghostly_misery, going_underground, i_spy_with_my_little_eye, through_dark, welcome_forest.
  (The old SuperTux picture model used a different split; this player does not use that model.)

## Baseline

`hold-right`: hold Right and press Space every 0.75 s (the probe above), on the same 15 final levels.

## Pass rule (pre-declared, exact numbers)

1. Our player finishes **at least 8 of the 15** final levels, AND
2. it finishes **at least 4 more** final levels than the baseline.

**The verdict is refused (no PASS, no FAIL, written down as "no verdict")** if fewer than 15 final runs completed without
a harness error for either player. The comparison tool is checked first with two players that do nothing: they must
not pass. Counts are compared as whole numbers, never as rounded shares.

## Player

Not built yet. It will say honestly whether it is learned, partly learned or hand-written. It may read the level file
(tiles, enemy start places) and the position line; it never reads game memory.

## Practice log (practice levels only; no final level played)

**v1 `planner` (2026-12-29), hand-written, reads the still tiles of the level file + Tux's position:** finished
Welcome to Antarctica alone (171 s, 11 deaths). On the first 12 practice levels (3 games at once): **0 of 12 finished**,
progress 0-27 %, 0-40 deaths per level.

Why (screenshots at the death spots): most deaths repeat at **exactly the same x** (entrance_cave 488, end_of_tunnel
1658, fork_in_the_road 1139, ice_in_the_hole 796). Those places need **moving things**: a wooden platform that rides up
and down over a spike pit (entrance_cave), a `jumpy` enemy that jumps in place at the start (above_arctic_skies). The
level file gives only their start place and path; SuperTux 0.6.3's scripting gives no position for enemies, so the
player is blind to anything that moves. Three games at once also loaded the 4 cores to ~9.

Not a final: nothing is decided for the rule. Possible next methods: (a) predict platforms from their path in the
level file and the game clock; (b) see moving things on the screen. Both are bigger than the map reader.

**v2 `planner2` (2026-12-29), hand-written, adds moving platforms predicted from their paths in the level file and the
game clock, and waits at an edge until a place to land is in reach:** on 6 practice levels (2 games at once; the batch
was stopped after 6 of 8): **0 of 6 finished**. Progress per level, v1 → v2: above_arctic_skies 9.6 → 4.9 %,
crystal_mine 0 → 0 %, end_of_tunnel 10.8 → 16.4 %, entrance_cave 3.0 → 9.8 %, fork_in_the_road 7.5 → 7.5 %,
frosted_fields 19.6 → 3.8 %. Deaths stay at 14-41 per level, mostly where enemies move.

## Decision (2026-12-29): stopped before any final

Two tries with the same method (a hand-written player that knows only the level file and Tux's position) failed on
practice levels. The owner allowed one more try, then Endless Sky. **The final levels were never played and stay
unused**; the rule above stays as written for a future try. What would be needed next is a different method: seeing
moving enemies on the screen (a picture model or pixel tracking) or a learned player. Kept for others:
`harness.py` (keys in, position, deaths and goal out of any SuperTux level), `levelmap.py` (tiles, enemies, platform
paths), `compare.py` (whole-number verdict that refuses without full evidence, with tests).
