# "Is this way open?" in Genshin: the rule

**Written on 2026-12-28, before anybody of the Studio saw a picture or a number of these walks.** The PC records (`tries.py`, switched on in the explorer), trains and tests; the
pictures never leave it. One file does everything: `genshin_train.py`.

1. **Enough first:** 3,000 labelled pictures, 750 of them not open, at least 4 areas (raised, see below); the test needs 2 whole areas with 100 not-open pictures, the training at least 2 others.
   Until then `plan` says what is missing, and nothing is decided.
2. **Whole areas kept apart.** `plan` picks the test areas by the sha256 of their names, once, from the numbers of the labels alone. No picture of them is looked at or trained on, also none recorded later.
3. **The labels are looked at before training:** 50 open and 50 not-open pictures of the training areas (`sheet`). At least 90 of 100 right, or the recorder is repaired first. "climb" also catches menus.
4. **Training:** three networks, each without one third of the areas. The limit comes from what each says about the third it never saw, aimed at 6 % false alarms. (In Luanti a limit
   from ten worlds only made the first test fail.) Going on from the Luanti network or from ImageNet: whichever finds more on those unseen thirds; both may be trained, only one is tested.
   With less than **65 %** found on those unseen thirds the test is not started: more is recorded first.
5. **Test, once. Pass, all three:** at least **60 %** of the ways that were not open are found, at most **10 %** of the open ways are called not open, more answers right than "always open".
   60 and not 70 % as in Luanti: it only advises, and every rock seen in time saves a climb; false alarms are what costs her new ground.
6. A pass writes `passed.json` for exactly these weights, and the explorer may listen (`--way-eyes`), as advice only. A fail is written down, and the used areas may be trained on; then a new rule and new areas. (since 2026-12-28 only together with `looked_at.json` and `looked_at_sides.json`, see `drive_explore.eyes_approved`; since the owner's yes of 2026-12-29 `walked.json` may stand in for those two: judged by what really happened on walks recorded after the training, `walked.py`)

What to watch when it passes: climbs a minute and new squares a minute, ten runs with and ten without, in turn. A detector that passes and doesn't help is switched off.

## Changed on 2026-12-28, before any picture of the PC was looked at or counted: the minimum was too low
The first version asked for 1,000 pictures. Rehearsed with Luanti walks that were used up long ago (areas of five worlds, tested on ten other worlds, 6 % false alarms aimed at):

| Training pictures | not open | Found, unseen thirds | Found, other worlds | False alarms there |
|---|---|---|---|---|
| 1,094 | 299 | 49 % | 42 % | 3 % |
| 2,204 | 585 | 63 % | 60 % | 4 % |
| 4,443 | 1,132 | **74 %** | **68 %** | 5 % |

So the minimum is now 3,000 and 750, and rule 4 has the gate of 65 %. Every doubling still helps: more is better. The number that counts is "not open", because those pictures are
the rare ones. The first rehearsal (1,175 pictures, shorter training) had failed its test, 57 % and 11 %.
