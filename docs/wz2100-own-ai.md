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
