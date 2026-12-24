# Warzone 2100 — our own AI plays (written before the AI exists, 2026-12-24)

Warzone 2100 4.4.2 (GPL-2.0+, https://wz2100.net/), offline and headless, through the game's official JavaScript AI
interface. This is different from `docs/wz2100-strategy-picker.md` (FAIL), where the game's own AIs played and ours only
picked one: here **our script plays** (builds, researches, makes units, attacks).

## Feasibility (2026-12-24)
- Our script loads as a skirmish AI from a mod zip in `<configdir>/mods/4.4.2/autoload/` holding
  `multiplay/skirmish/botmmo.js` + `botmmo.json` (`{"AI": {"js": "botmmo.js", "name": "BotMMO"}}`), with the match file in
  `<configdir>/tests/<file>` and `warzone2100.real --configdir=... --skirmish=<file> --autogame --headless --nosound`.
  Checked: `loadPlayerScript[1]: multiplay/skirmish/botmmo.js` and our `debug()` lines appear (`--debug=script`).
- The old runner's findings still hold: slot 0 is handicapped in `--autogame`, so the two compared AIs take slots 1 and 2
  of a 4-player map and slot 0 is a separate third team (NullBot) both face alike; the game ends when slot 0 is out.

## Task
Our AI (slot 1 or 2) against the game's **NullBot** (`nb_generic.js`, Medium) on 4-player skirmish maps, bases "advanced"
as in the picker runs, no scavengers. **Match result (as in the picker, pre-declared):** if exactly one of the two compared
AIs is defeated, the other wins; otherwise the one with more extracted power at the end wins.

## Splits
- **Design maps (any number of games):** Sk-Rush, Sk-Rush2, Sk-Mountain, Sk-Valley, Sk-FishNets, Sk-GreatRift,
  Sk-RollingHills, Sk-Basingstoke (the picker's training maps).
- **Final maps, used once, after our script is frozen (sha256 written here first):** Sk-LittleEgypt, Sk-Pyramidal,
  Sk-cockpit, Sk-Urban-Chaos, Sk-UrbanDuel — each played twice, sides swapped (10 games), plus the same 10 games for the
  `idle` baseline (our script doing nothing).

## Pass rule (pre-declared)
On the 10 final games our AI wins **≥ 7 of 10** against NullBot (Medium), AND wins more than the `idle` baseline.

## Design log (practice maps only)
- **2026-12-24 03:40, v0:** the first games looked like losses, but the script had **not loaded** at all: `FACTORY` is
  already a constant in the game's script engine ("redeclaration of 'FACTORY'"), so slot 1 played with no AI. All our
  names now start with `B_`; the runner keeps our debug lines (`wz_own.py`, `DEBUG_LOG`).
- **v1 (loads and plays):** Sk-Rush vs NullBot Medium: 10-11 derricks, 4 labs, 2 factories, extracted 37,844 vs NullBot
  42,774, but the army never passed 15 units → loss.
- **v2:** 4 factories + a cyborg factory, 3 labs, the army gathers at home and attacks as a group of 14: extracted 48,852
  vs 64,655, still a loss. Cause seen in the status lines: power is always low (~50-100) and the trucks die at far oil
  (0 trucks at minute 8). Next: power upgrades early, fewer labs early, keep trucks near the base and escort far oil,
  defensive towers at the base.
- **v3 (2026-12-24 04:45):** power module + power upgrades first, 3rd lab only after 8 min, oil only within 25 tiles while
  the army is home, guard towers at far derricks. Sk-Rush + Sk-Mountain, both sides: **1 win of 4** (Sk-Mountain slot 2,
  58,447 vs 9,698 extracted). The other three were worse than v2 on oil (10,002-17,772 vs NullBot 28,928-40,928): the
  25-tile limit leaves most oil to NullBot, which fields 110-137 units. Next: no distance limit for the first 3 minutes
  (all trucks rush the oil), then towers; army defends trucks; more factories once power allows.
- **v4 (2026-12-24 05:00):** oil rush for the first 3 min (no distance limit), then 40 tiles; the army waits at the
  middle of our oil fields; a 5th factory with spare power. Sk-Rush + Sk-Mountain, both sides: **0 of 4** (oil 18,583-49,865
  vs NullBot 26,808-68,603; NullBot 88-150 units). Worse than v3's 1/4. NullBot Medium out-produces every version so far;
  next ideas: copy nothing, but study what makes NullBot's production so high (factory modules early, cyborgs en masse,
  research of production upgrades) and measure units built per minute.
