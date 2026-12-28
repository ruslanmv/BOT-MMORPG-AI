# "Is this way open?" in Genshin: the rule

**Written on 2026-12-28, before anybody of the Studio saw a picture or a number of these walks.** The PC records (`tries.py`, switched on in the explorer), trains and tests; the
pictures never leave it. One file does everything: `genshin_train.py`.

1. **Enough first:** 1,000 labelled pictures, 200 of them not open, at least 3 areas; the test needs 2 whole areas with 100 not-open pictures, the training at least 2 others.
   Until then `plan` says what is missing, and nothing is decided.
2. **Whole areas kept apart.** `plan` picks the test areas by the sha256 of their names, once, from the numbers of the labels alone. No picture of them is looked at or trained on, also none recorded later.
3. **The labels are looked at before training:** 50 open and 50 not-open pictures of the training areas (`sheet`). At least 90 of 100 right, or the recorder is repaired first. "climb" also catches menus.
4. **Training:** three networks, each without one third of the areas. The limit comes from what each says about the third it never saw, aimed at 6 % false alarms. (In Luanti a limit
   from ten worlds only made the first test fail.) Going on from the Luanti network or from ImageNet: whichever finds more on those unseen thirds; both may be trained, only one is tested.
5. **Test, once. Pass, all three:** at least **60 %** of the ways that were not open are found, at most **10 %** of the open ways are called not open, more answers right than "always open".
   60 and not 70 % as in Luanti: it only advises, and every rock seen in time saves a climb; false alarms are what costs her new ground.
6. A pass writes `passed.json` for exactly these weights, and the explorer may listen (`--way-eyes`), as advice only. A fail is written down, and the used areas may be trained on; then a new rule and new areas.

What to watch when it passes: climbs a minute and new squares a minute, ten runs with and ten without, in turn. A detector that passes and doesn't help is switched off.
