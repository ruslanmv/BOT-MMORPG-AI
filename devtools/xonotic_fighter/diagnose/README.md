# Xonotic fighter: the measuring scripts that found the causes (2026-12-26)

Small scripts, kept as they were used, for the next time the eyes look worse than they should. Run them from the
repository root with `PYTHONPATH="src;."`. `XON_CLIPS` is the clips folder, `XON_EYES` the weights file.

| Script | Question | What it found on 2026-12-26 |
|---|---|---|
| `label_delay_curve.py`, `label_delay.py` | Is the picture older than its labels? | Yes, about 0.24 s: the film ran at 10 pictures a second and held frames. Fixed by filming at 60 and taking the newest picture. |
| `turn_from_game_log.py` | Does the game turn as much as we ask? | No: the measured turning factor was 5 times too low, because the safety timer let the keys go during the measurement. The player turned 5 times too fast and swung left-right. |
| `boxes_in_turns.py` | Are the boxes right while turning fast? | Yes, once the delay is taken into account, so turning pictures are kept for training. |
| `found_by_size.py` | Which fighters do the eyes miss? | On a training arena 99-100% of all sizes, on a new arena about half. We thought the eyes had memorised three arenas, but 15 arenas helped hardly at all (37.6% to 38.2%): the small network was the bigger problem. |
| `misses_sheet.py` | What do the missed fighters look like, and are the boxes on them? | Boxes and timing are right; big, bright fighters were missed by the small network. |
| `found_by_sureness.py` | Not seen at all, or seen but not sure enough to aim (0.65) or shoot (0.80)? | See the log in `docs/xonotic-team-fighter-task.md`. |

The first four read the first clip format (folder `clips`); `found_by_size.py` reads the current one (`clips2`).
Lessons in words: `docs/lessons-learned.md`, section "Labels from a running game".

Added 2026-12-27:

- `from_seeing_to_hitting.py`: what happens between an enemy in view and a hit, match by match; `compare_traces.py` adds the matches up and measures the delay until our turning works.
- `aim_simulation.py`: the aiming rule in a small world without the game.
- `answer_time.py`: where an answer spends its time, and whether a faster way sees the same.
- `eyes_in_the_game.py`: how many of the people in view the eyes found during those matches.
- `before_after.sh`: two versions of the player in turns on the same practice arenas and seeds. Write the rule for taking the new one down first.
