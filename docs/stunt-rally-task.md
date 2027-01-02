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
- The pass rule (which kinds of tracks, how many, the time limit, the simple comparison driver) is written here before practice numbers exist, and frozen before the final.
- No final, no video. A failed final is reported as failed.

## Plan

1. Build the game from its source with a small control hook: steering, gas, brake in; position, speed and the road ahead out. **Running.**
2. Driver: follow the middle of the road, brake for what comes, jump and loop speeds learned in practice.
3. The game saves its own replays: drive first, film afterwards at 1080p with 30 or 60 pictures per second, however slowly this computer draws.
