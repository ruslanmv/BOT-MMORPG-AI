# Reading the item's name from the prompt ("F  Sweet Flower"): the rule

**Written on 2026-12-27, before the first try.** The explorer saves each prompt row (48 x 320 pixels). `names.py` reads the text and answers with one item of our list, or
with nothing. A wrong name is worse than none: it would send the player to a wrong place.

**First check, here, on made-up rows** (item names and other texts written on pictures from Luanti, three fonts, none of them the game's). It only finds mistakes in the method.
Fixed before the check: seed 71001, 300 rows with an item, 300 with something else (people, actions, places, enemies). Tuning only on seed 70001.
1. at least **90 %** of the item rows get the right name,
2. at most **1 %** get a wrong name,
3. **not one** of the other rows gets an item's name.

**The check that counts, on the owner's PC:** at least 50 new saved rows with an item, from different places, and 30 others, typed in by a person before the reader sees them. The same
three numbers. Only then may names go into `Places`. The reader never decides whether F is pressed: that is `prompts.py`.

## Result of the first check, made-up rows (2026-12-27, seed 71001, once)
| | Rule | Result |
|---|---|---|
| Item rows with the right name | at least 90 % | **299 of 300** |
| A wrong name | at most 1 % | **0** |
| Other rows (people, actions, places, enemies) taken for an item | none | **0 of 300** |

Passed. The one row without a name: "Heavy Horn" was read as "Heavy Hom". About 0.07 s a row on one core. The fonts and the panel are ours, so **this is no result for the
game**; the check on the owner's PC decides. English names only: with the game in another language every row gets no name until that list is made.

**After a passed check on the PC:** `names.py fill <map>.finds.jsonl --area <map>` names the explorer's finds and puts them into `Places`, so that `loot_near` can answer. It
refuses without a passed check with exactly this reader and list. A find whose icon and text don't agree (chest or item) gets no name.
