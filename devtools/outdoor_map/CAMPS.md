# Camp memory: where enemies live, and where to go next

`camps.py` remembers camps and picks the next one. **Offline: nothing in the game uses it yet.** The file with the owner's camps stays on the PC (`.dev-data/`).

## The rule of the comparison, written before any result (2026-12-28)

`checks/camps_week.py` plays a made-up week: 4 to 7 camps, 2 hours a day in visits of 4 minutes. Every camp fills again after a hidden time (8 to 30 hours, another one each time). Nobody is told that time.

- Against: **one after the other** (every place in turn, what the level-up loop does today without a memory).
- Building weeks 1-40: may be looked at. **Test weeks 1001-1200: once.**
- Passed when, over the test weeks, visits to an empty place are **at most half** as many **and** enemies met are **at least 90 %**.

## Result: passed, one run on the test weeks (2026-12-28)

| A made-up week, mean of 200 | One after the other | With the memory |
|---|---|---|
| Visits to an empty place | 124.1 | **7.1** (6 %) |
| Enemies met | 82.9 | 79.3 (96 %) |
| Hours played | 14.3 | **3.5**: she stops when nothing is worth a visit |

**What it does not say:** nothing about Genshin. The hidden time, the camp sizes and the ways are invented, every way there works and every place was checked before. In the game the memory is only as good as what is written into it.

## How it decides

1. **May she go?** The name is on the quiet list, no danger, an arrival was seen, a way there is known, the way back was walked once.
2. **Is it worth it?** Somebody was seen there in the last 30 minutes, or the time to look again has come.
3. **Which one first?** Enemies to expect in five minutes with the way there included, less for health lost, falls, climbs and help by a person.
4. **None left?** `next` answers with no camp, the reason for every place and when to look again. The loop should stop then.

| State | Means |
|---|---|
| UNKNOWN | nobody was ever seen |
| AVAILABLE | two looks agreed on a level, at most 30 minutes ago |
| CLEARED | beaten or empty, not time to look again |
| WAITING_FOR_REVIEW | worth another look; **not** "they are back" |
| UNREACHABLE | three ways in a row in vain |
| DANGEROUS | too strong, a character fell, or 40 % of her health lost; only a person takes it back (`trust`) |

Times (30 minutes, 6 to 48 hours) are guesses for when a look is worth it. The PC's own numbers should replace them.

## For the PC, private

Write what was seen as events (one JSON line each, see `replay`), then:

```
python devtools/outdoor_map/camps.py .dev-data/game_sessions/memory/camps.json replay EVENTS.jsonl
python devtools/outdoor_map/camps.py .dev-data/game_sessions/memory/camps.json next
```

`next` also lists `a_person_must_check`: the owner's five places in the owner's order, until each has an arrival, a way back and a sighting. **All five are unchecked today**, so the answer is "no place" until then.
