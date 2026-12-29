# Farming round: collect chosen things, over known ground, in little time

Asked for by the owner (three ways to play, 2026-12-28); BOT gave this part to the Studio session. **State: plans on made-up land only. No keys, not tried in the game.**

`farming.py` takes the explorer's saved map (`<map>.json`: where she walked) and the places where she saw things (`genshin_finder`, `Places`) and answers at every think step: **walk to this point now.**
- **Only known ground.** The way follows her own trails; from one trail to another at most 14 pixels. A trail is a little dearer against the way it was walked (it may have been a drop).
- **As many things as fit into the time**, then the shortest way. After every pick it plans again.
- **Stuck** for 12 seconds: that piece is shut in this direction, new plan. The second failure at a place leaves it out.
- **"Don't know" is an answer:** fewer than 3 places in reach, she is not on known ground, or there is no way. A thing that was taken and whose return time nobody knows is left out.
- Three hours of walking: 0.2 s to build, 0.2 s to plan.

```python
f = farming.from_map(mem.with_suffix(".json"), Places(), area, ["Cor Lapis"], time.time())   # wishes in plain words
r = f.start(now, pos, minutes=5)      # {"ok": False, "why": ...} -> go on exploring
p = f.next_target(now, pos)           # map pixels, or None: finished
if f.at_goal: ...                     # look for the thing, press only through the item check
f.arrived()                           # picked up, or it is not there;  f.failed(now, pos): cannot get there
```
BOT: survival, water and cliffs come first as always. `f.start` may be asked at any time; it changes nothing outside. `Places` must know what was picked (`taken=True`), or she walks there again.

## Rule, written before lands 1001-1200 were played (2026-12-28)
`bench.py`: land with 38 rocks and 10 drops, 36 minutes of exploring, then 5 minutes of collecting; 15 of 100 things are gone and nobody told her. Once, all of them:
1. more things than "always the nearest" on the same trails, the 95 % range above 0,
2. not fewer than walking straight to the nearest thing over any ground,
3. never more than 15 pixels from known ground,
4. at least 80 % of the things promised at the start.

Practice, lands 1-40: 6.2 things of 12.7 known; nearest 5.8, straight 5.2, wandering 0.7; 8 pixels at most; 85 % of the promise.
Made up: the rocks, the drops, that she always knows where she is, that every thing in reach is picked. In the game those four will cost most.

## The test: passed (2026-12-28, lands 1001-1200, once, numbers (`repo-archive/docs/farming-results/test-1.json` on Hugging Face))
Things collected in 5 minutes: **round 5.6**, nearest 5.2, straight 5.0, wandering 0.5 (12.8 known).
1. +0.39 against nearest (95 % range +0.21 to +0.55): yes. 2. Not fewer than straight: yes. 3. At most 9.1 pixels from known ground: yes. 4. 81 % of the promise: yes, just (80 needed).

**What this says:** knowing the places is worth ten times wandering; planning the order adds only 8 % to "always the nearest".

## In the walking explorer (BOT, 2026-12-28)
`devtools/outdoor_map/farm_round.py`, on with `--mode farming` or `--farm "Cor Lapis, Mint"`. Without names it collects whatever she met before and did not take.
With names it needs the list of items and named places (`genshin_finder/build.py`, `names.py fill`). F still needs its passed check (`--items`).
Enemies, low health, chest markers and getting free come first; a round waits meanwhile. It never leads over a place where she fell.
Whatever an older map calls a wall counts as such a place, because those maps do not say which is which.

**Practice, eight new made-up worlds (491-498, played once, no enemies, a quarter of the things gone):** 39 things in 2.5 minutes each against 18 for exploring on, for less
new ground (198 squares against 313). Better in 3 worlds, worse in 2, the same in 3 (in two of those she knew nothing, so there was no round). 36 of 38 planned things were reached
or found gone. Numbers (`repo-archive/docs/farming-results/explorer-491-498.jsonl` on Hugging Face), `checks/farm_compare.py`. With enemies (4 worlds, two of them used for building): not less safe than exploring. **Not tried in the game.**
