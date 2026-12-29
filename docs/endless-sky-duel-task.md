# Endless Sky: can our pilot win a dogfight? (rule written 2026-12-29, before any pilot exists)

**Game:** Endless Sky 0.10.4 (GPL-3.0, https://endless-sky.github.io/), built here from its source with one small
added print (`devtools/endless_sky/state.patch`), offline, a private Xvfb window, CPU only. 🟢 distribution eligible.
Earlier probe (`docs/g09-endless-sky.md`): no live state in the packaged game, so it stayed watch-only.

## Feasibility check (2026-12-29): passed

- **State from the game itself:** with `BOTMMO_STATE=1` our build prints, 30 times per game second, our ship and every
  other ship in the system: model, hostile or not, position, velocity, facing, shields, hull, disabled/destroyed. The
  game is unchanged otherwise (the print only reads values the engine already has).
- **Control:** keys into the game window (arrows, Tab = fire, `r` = select nearest hostile, `e` = the game's auto steer).
- **The duel:** the save file holds one waiting mission (the game's own mission format, accepted automatically on load)
  whose NPC is one rival ship of our own government "BotMMO Rival" (hostile only to us, so other ships stay out of it).
  After takeoff the rival appears about 500 units away and attacks. Checked in Sol.
- Builds in about 2 minutes on 4 cores (`devtools/endless_sky/build.sh`).

## Task

Our ship is always a stock **Sparrow** (2 beam lasers). One rival ship, both start after takeoff from the same planet.
A duel ends when one ship is disabled or destroyed (that side loses) or after **120 s** (draw = not a win).

## Splits (systems by `sha256("es-duel-final:" + system) % 5 == 0`; rival ship models fixed here)

- **Practice:** rivals Sparrow, Scrapper, Wasp, Fury; any of the 103 other human systems with a spaceport. Any number of
  duels.
- **Final (20 duels, once, after the pilot is frozen):** rival models never used in practice: **Dagger, Finch, Lance,
  Barb**, each in 5 systems never used in practice: Aldhibain (Charon Station), Algorel (New Wales), Alheka (Shroud),
  Alnitak (Farpoint), Castor (Geminus).

## Baselines (same 20 duels)

- `idle`: presses nothing.
- `assist`: the game's own help: select the nearest hostile, hold the game's **auto steer** and fire, thrust when farther
  than 250 units.

## Pass rule (pre-declared, whole numbers)

1. Our pilot wins **at least 12 of 20** final duels, AND
2. **at least 4 more** than `assist`, AND more than `idle`.

**No verdict** (neither PASS nor FAIL) unless every one of the 60 final duels (3 players x 20) ran once without a harness
error. The verdict tool is checked first with two players that do nothing: they must not pass.

## Player

Not built yet. It will say honestly whether it is learned, partly learned or hand-written. It reads only the state line
and presses keys; it never reads game memory.

## Practice log (practice rivals and systems only)

Same 12 duels each (rivals Sparrow, Scrapper, Wasp, Fury x systems Achernar, Acrux, Adhara). W = won, L = lost, D = draw.

| Player | Won of 12 | Sparrow | Scrapper | Wasp | Fury |
|---|---|---|---|---|---|
| `assist` (game's auto steer) | 5 | WLW | WWW | LLL | LLL |
| `assist`, 3 other systems | 5 | WWW | WWL | LLL | LLL |
| `pilot` v1 (own aiming with lead) | 2 | LLW | DLL | LLL | LWL |
| `pilot2` (game's auto steer + fire only in beam range + keep 200 units) | 5 | WWW | WLW | LLL | DLL |

v1 aimed worse than the game's own auto steer. Weapon ranges from the game data: our beam 300 units, the rivals'
Energy Blaster 510 (10.6 x 48 frames), so staying out of reach is not possible.
| `pilot2`, fire only when lined up within 8° | 4 | LLW | WWW | LLL | LLL |
| `pilot2`, keep 120 units instead of 200 | 6 | WWW | WWW | LLL | LLL |

Every version, ours or the game's, beats the Sparrow and Scrapper and loses every duel against the Wasp (homing
missiles) and the Fury (4 blasters). The best variant is 1 duel ahead of `assist` on 12 practice duels: inside the noise,
far from the +4 the rule needs. Changing fire discipline and distance on top of the game's auto steer does not give an
edge.

## Decision (2026-12-29): paused before any final

No final duel was played; the 20 final pairings stay unused and the rule stays as written. To beat the game's own aim
the pilot needs something the auto steer does not do, e.g. dodging: that needs projectile and missile positions in the
state line (one more print in `state.patch`), or a learned pilot trained against these rivals. Kept for others:
`state.patch` + `build.sh` (live state of every ship from the real game), the duel set-up through the game's own
mission format (any ship against any ship in any system), `compare.py` with tests.
