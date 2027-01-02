# Stunt Rally 3: an AI rally driver

Started 2027-01-02 by the AI Video Studio session ("continue with the next good looking games"). Not in the held-out ten.

## The game

[Stunt Rally 3](https://github.com/stuntrally/stuntrally3) version 3.3: free, GPL-3.0 or later; pictures, sounds and models under their own free licences
(`data/**/_*.txt`, credit them). Official Linux file from SourceForge, sha256 `6a509094158c21d40ba9cfb7487c0d10763699dbf117a435daad9309cb326fbb`
(named .txz, is really gzip). It starts here without a graphics card (Xvfb, Mesa software drawing, 1280x720): the first track was on the screen after about two minutes.
Needs in `ogre.cfg`: `Render System=OpenGL 3+ Rendering Subsystem`; in `game.cfg`: `ogredialog = off`, `autostart = on`.

## Rules, written before any driving

- Single player, offline, our own copy. No ladder, no network.
- **Practice and final tracks are split by name** before the first drive: a track is a **final track** when
  `int(sha256("stunt-final:"+name),16) % 5 == 0`, without the 'Test' tracks: 43 of 238. Final tracks are never loaded in practice.
  `Isl12-Beach` was loaded once for a first picture before this split existed (nobody drove). It is taken out of both groups: 42 of 237 left.
- **Scope:** tracks without loops (184 of 237: 154 practice, 30 final). The 12 final tracks with loops are not part of the test and stay unused.
- **A track is done** when the AI finishes one full lap by itself (the game counts it: every checkpoint in order), within **twice the time in the
  game's own list** (`config/tracks.ini`, `T=`: a person's first clean lap with the same car, ES, same "normal" physics, no boost), using the
  game's "back to the last checkpoint" key at most 3 times. The clock keeps running.
- **Pass:** at least 60 % of the final tracks done (18 of 30), and more than the simple comparison driver: same steering, but one fixed speed
  (the best of 10, 15, 20 and 25 m/s on practice), never looking at bends.
- No boost, no rewind, no changed physics. The driver reads the road's middle line, its own position and speed, not pictures: it is a program
  with rules, not a trained AI, and is called that.
- Final once, when the practice tracks reach 60 %, with the program frozen (sha256 here first). Nothing is tuned on final tracks.
- No final, no video. A failed final is reported as failed.

## Plan

1. Build the game from its source with a small control hook: steering, gas, brake in; position, speed and the road ahead out. **Running.**
2. Driver: follow the middle of the road, brake for what comes, jump and loop speeds learned in practice.
3. The game saves its own replays: drive first, film afterwards at 1080p with 30 or 60 pictures per second, however slowly this computer draws.

## Practice log (practice tracks only)

| Version | Tracks | Done | What changed |
|---|---|---|---|
| v1 | first 11 | 4 | looks at bends, brakes early, uses the game's own "last checkpoint" key |
| v2 | first 24 | 17 | calmer: slower and earlier braking, run-up before climbs (one more run was lost to a memory problem on the test machine, not to the driver) |
| v3 | first 24 | 17 | banked roads, remembers where it crashed and goes around |
| v4 | all 154, running | | keeps to its own side of the road in hairpins |

Runs repeat exactly: same program, same track, same time.

## Set aside for a second, trained driver (2027-01-02, before any of them was driven)

The first final uses up the 30 final tracks. A driver that learns gets its own 30: the last 30 practice tracks in hash order.
At this moment the practice run had reached track 90 of 154, and none of these 30 had been loaded by any version. From now on they
are not practice; practice is the other 124. The trained driver gets its own pass rule, written before its training.

Aus8-Cliff, Can5-Obstacles, Can3-Vast, Sur4-BlueWinter, Grc11-PickCave, Uni1-Magic, Mud5-Mudflats, Mos6-TaraMosses, Jng7-Hilly, Can7-RedWavy, Wnt1-Cross, For13-Castle, Vlc10-MtSulphur, Isl2-Sandy, Spc2-SpaceMine, Grc1-Long, Stn1-StoneQuarry, Sur2-GreenStar, Aus4-Snake, Sur3-Chaotic, Mos3-Air, Jng12-Fog, Des6-HighJumps, For17-BadCamber, Mud6-Weiriwasso, Uni4-Pipeline, Grc3-Butterfly, Isl7-Moses, Vlc8-Uncertain, Can6-Abyss
