# Today's way of fighting or focus mode? Twenty pairs decide

For the [fight school](../../docs/genshin-fight-school.md). BOT asked for the comparison, 2026-12-28. Numbers only, no keys. **No real fight has been counted yet.**

**Rule, before any fight:** one place, same enemies, same team, start above 85 % health. The ways take turns in pairs, and who begins changes (`next` says it). A fight counts 1 for a win, minus the health lost
(0 to 1). **After 20 pairs, not before,** one way is better if the difference is more than luck (signs turned round at random, below 5 %). Otherwise today's way stays. It stops at once if one way was badly hurt (60 % lost) three times more often.

A win needs a hit (BOT, 2026-12-28: 9 "wins" in practice were enemies she had run past). **Logs from before that repair do not count.**

What 20 pairs can see: a difference of 0.3 points (for example 30 % less health lost) in 3 of 4 cases, 0.2 in 2 of 5, 0.1 almost never. If nothing is found, that does not mean they are the same.

```
python devtools/fight_school/compare.py next --log .dev-data/enemy_eyes/school.jsonl
python devtools/fight_school/compare.py add --log ... --place camp-1 --way today --won yes --lost 0.12 --seconds 14 --enemies 2 --gap -12
python devtools/fight_school/compare.py judge --log ...
```
From the fight log: `gap`, `enemies`, `lost`, `won` are there. Missing: `place`, `way`, `seconds`, and the health at the start.
