# G09 part 2 — Endless Sky: is there a permitted interface for a bounded flying task?

Probe, 2026-12-19. Endless Sky 0.10.4 (Debian package, GPL-3.0+), offline.

## What exists
- **Perception:** the published screen model (`autoteach-endless-sky-screens`, 104/108 on
  new sessions) stays as it is. It is not a pilot.
- **No AI scripting API** like OpenTTD's NoAI or 0 A.D.'s RL interface.
- **Built-in test runner:** `endless-sky --test <name>` (`--tests` lists them) runs test files
  from a resources folder. The Debian package ships **no** tests (`--tests` prints nothing).
  The upstream source has a `tests/` folder in this format: a test loads a saved game, sends
  fixed inputs or commands (such as "land" or "jump"), and checks game conditions. Steps are
  fixed in advance: there is **no live channel** where an outside model sees the screen and
  picks the next key, and no state readout while flying.
- **Save files** are plain text (`-c <config dir>`), so after a flight the result (planet
  landed on, system, credits) can be read without touching game memory.

## Verdict
**Blocked for closed-loop control through an official interface.** A bounded landing or
navigation task is possible only by sending keys to our own Xvfb dev-sandbox window (the way
the Flare and Luanti recorders already drive those games) and reading the save file afterwards.
That is not an official interface, so it needs the owner's OK before it becomes G09 work.
Per the plan ("if unavailable, keep perception and report the blocker"), Endless Sky stays a
perception model for now.

## If the owner OKs the dev-sandbox route later
Task idea (rule to be written first): start parked in orbit, fly to a marked planet and land
within 90 s; teacher = the game's own autopilot ("land" command through the test runner, in a
recorded run); baselines = hands-off and random keys; success read from the save file.
