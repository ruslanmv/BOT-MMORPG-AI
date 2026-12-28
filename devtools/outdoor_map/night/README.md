# Night loop (Windows PC, owner asleep)

`night_loop.py` is the loop the PC session ran on the night of 2026-12-27/28 (about 90 runs, 2,658 new squares, 8.1 a minute;
11.5 a minute in the last 73 minutes). It calls the connector's `game_explore` in 5-minute runs and, between runs:

- reads health and enemy bars; below 70 % or after a bad end it jumps to a Statue of the Seven whose panel names a quiet
  place (`genshin_finder/places.py` with RapidOCR from `.dev-data/venv-ocr`, called with an ABSOLUTE python path: a relative
  one is not found on Windows and every answer became "no"), and calls `teleport.Areas.moved` with the click so the map
  memory starts a new area;
- heals with the healer in slot 4 only if her slot bar is there (a fallen character opens the revival dialog);
- presses Escape only while the big map is really on screen (an extra Escape opens the game menu);
- waits after healing until two readings 3 s apart agree (rising health looked like a character switch);
- reacts to "a statue is needed" with a statue jump, and after two in a row waits 2 minutes and writes to the command center;
- records each run in 1080p60 with the NVIDIA encoder while the video drive has more than 15 GB free.

It is a script for the PC worker, not part of the app. Paths inside are this PC's (C:/workspace/wt-outdoor, F:/ for videos).
`upload_numbers.py` puts number-only files (times.jsonl, cone_jumps.jsonl) into the private handoff dataset.

## Added 2026-12-28 (morning)

- `way_eyes_pairs_loop.py`: plays WAY_EYES_PAIRS.md's pairs: goes to place A/B/C by the name on the map panel (statue or waypoint,
  quiet places only), heals, calls `checks/way_eyes_pairs.py run`, one line per pair to the command center. If the target is not
  in the map's view it first hops to a Springvale waypoint. The big map opened more zoomed in than at night, so the Starfell Lake
  statue was out of view: A became the Windrise statue.
- `review_pages.py levels|panels`: numbered pages for the owner (enemy level crops with the reader's guess; F panels with the finder's label).
- `eyes_before_climbs.py`: did the way eyes warn before real climbs in the test areas (numbers only).
- Lessons: a relative python path to `.dev-data/venv-ocr` is not found by Windows (use an absolute one); torch with 24 threads ran
  the way eyes at 140 ms, with 4 threads at 64 ms; an extra Escape opens the game menu; healing must finish before a run starts.
- `hunt_small.py`: fights small low-level enemies close by, only while the owner is at the PC (owner, 2026-12-28). Repaired before use: no click on a
  screen without her health bar, every level read twice, no blind walking, unreadable health ends the fight (`tests/test_hunt_small.py`).
  First 20 enemy levels are read from saved videos and compared by a person: none may be read too low.
