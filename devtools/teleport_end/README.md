# When the walking screen does not come back after a jump

Asked for by the BOT session, 2026-12-28: at 03:47 a jump ended with "the walking screen did not come back after the jump", and the PC had to help. `ending.patch` is for `outdoor_map/teleport.py`
on `fix/teleport-out-of-rocks` at 4e96718. After Teleport is pressed:

| Seen | Done |
|---|---|
| walking screen | landed, as before |
| panel or map, five looks in a row, a second apart | Teleport was not taken: Escape once for the panel, 2 s, look; Escape once for the map if it is still there. She is where she was, no new area |
| neither | nothing is pressed; 60 s instead of 30 s of waiting, then the run ends and says so |

Never more than two Escapes, each only while map or panel is seen. Checked in a pretend game (6 new tests, 31 pass): slow loading, loading for ever, panel or map left open, a map that closes slowly, a map seen for
a moment while it fades, one Escape that closes both, a panel that does not close. **Not known:** which of these it was at 03:47, no picture was kept. Not tried in the game.
