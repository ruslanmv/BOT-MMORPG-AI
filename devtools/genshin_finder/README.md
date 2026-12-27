# Loot finder for Genshin Impact

**Question it answers:** "I want 20 Cor Lapis. Where are they, how do I get them, when do they come back, and is one near me?"
It only knows and tells. It sends nothing to the game.

The item list is game text, so it is **not in the project**: run `python devtools/genshin_finder/build.py` once on each computer.

| Part | What | State (2026-12-27) |
|---|---|---|
| `items.json` | 983 items: how to get it, area, enemies, domains and their days, time until it is back. 550 can be taken while walking about | built; public facts, **not checked in the game** |
| `finder.py find / list` | search by name (small typing mistakes are fine), region, way | built, tested |
| `Places` | the exact spots our own explorer has seen, on its own map; knows what was taken and when it is back | built, tested; empty until the explorer writes to it |
| `chest_now()` | a chest is close: go there? open it? | built, tested; not connected to the game |
| MCP tools `loot_find`, `loot_list`, `loot_near` | the same for an AI helper | tried in a copy of our connector |
| `names.py` | reads the item's name in a saved prompt row | passed its first check on made-up rows ([rule and result](NAMES_RULE.md)); never tried on the game |
| Seeing a chest or a herb in the picture | a detector | **not built**, next after "is this way open?" |

**Numbers of items by way** (one item can have several): fight 164, domain 228, boss 147, pick up 118, fish 59, cut 33, mine 13, catch 12, chests 5.
129 items have no known way in our source (event things, keys); the finder says so.

## Exact spots
The list has areas ("Found on Mt. Hulao"), no exact spots. The complete spots are on the official map, which the answers link to. We don't copy its data: we found no
permission for that. Our own explorer fills `places.jsonl` instead; that file stays private, under `.dev-data`.

## Chests on the way (owner, 2026-12-27: "if we are exploring and there is a chest close, we can use it")
This changes one line of `AUTOLOOT.md`, which said never to press F on "Open". New rule, and everything unknown means no:
1. no enemy in view, **and somebody really looked**; health at least 60 %; walking on solid ground; at most 25 map pixels away;
2. close to it, the F panel is there and has been recognised as "open"; then F once. No panel means locked or guarded: leave it, remember it;
3. a chest can still start a fight: after F, look for enemies before anything else.

The panel test in `AUTOLOOT.md` stays: no other panel may be taken for "open" on held-out pictures before F is pressed at all.
Never on its own: Resin (bosses, domains), shops, talking to people.

## For the connector (three lines, its owner adds them before `if __name__ == "__main__":`)
```python
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "genshin_finder"))
from finder import register as _register_loot  # noqa: E402
_register_loot(tool, _obj)
```

## Sources
Items, enemies, domains: [genshin-db](https://github.com/theBowja/genshin-db) by theBowja, MIT licence, fixed version in `build.py`. Chests and return times:
Genshin Impact Wiki, pages [Chest](https://genshin-impact.fandom.com/wiki/Chest) and [Reset](https://genshin-impact.fandom.com/wiki/Reset), CC BY-SA; the wiki itself says its
return times need checking. Genshin Impact belongs to HoYoverse; this is not an official tool.
