# Judging the 50 meetings with enemies

[Start here for panels, bars, keyboard review and the wall prototype](QUICK_START.md).

Fighting stays off until a person has judged at least 50 real meetings, 10 of them with a planned fight, and none of the fights was planned against a strong enemy or a group
(`survival/live.py`, `meetings_checked`). The reviewer checks the saved pictures and accepts only observation-only records with explicit intent.

1. **`keep.py`** saves up to five pictures per meeting while the explorer only watches: a second before, at the start, after 1.5 and 4 seconds, and at the first planned fight.
2. **`review.py`** opens a page on the same computer: *What do you see?* One small enemy / a strong one or more than one / no enemy at all / I can't tell. Only **after** the answer
   it says what the AI wanted to do, so that its choice can't influence the person. A wrong click can be taken back.
3. The first two answers go to `.dev-data/enemy_eyes/meeting_reviews.jsonl`, the file the lock reads. The other two are kept in `meeting_reviews_other.jsonl`, and don't count.
   `review.py --status` tells the numbers, also how often the AI wanted to fight **nothing**: more than 2 of those keep the lock closed too.

A risky answer is written down like any other and keeps the lock closed. Don't delete it: find out why the AI misjudged, change that, and collect new meetings in a new folder.

The pictures stay on the PC. The page listens on 127.0.0.1 only and needs the key in its address. Meetings in which the explorer really fought are never offered.
Tested without a game (`tests/test_meeting_review.py`). Use number keys 1–4 in button order or click a button.

**In the explorer:** `drive_explore.py --meetings`, or `game_explore` with `meetings: true`. It does this:

    meetings = keep.Keeper(DEV_DATA / "meetings", run=a.out.name)
    meetings.look(now, full, mode, not live.fighting, live.mind.why)     # right after live.judge(...)
    meetings.close()                                                      # at the end, also after an error
