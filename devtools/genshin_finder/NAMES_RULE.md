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
