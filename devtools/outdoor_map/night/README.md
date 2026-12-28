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
