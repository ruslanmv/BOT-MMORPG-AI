# MMORPG AI: production review (2026-12-25)

What we checked: everything a player goes through with an MMORPG in **Premium AutoTeach → To play the game → I'm the
teacher**: record → train → check → ▶ Play. What was wrong, what changed, and what is still open.
Player-facing design: `docs/teach-to-play.md`. Release gate: `docs/TODO.md`.

## What was wrong and what changed
| Step | Problem found | Now |
|---|---|---|
| Record | Everything was kept in memory; long sessions could run out of it | Written to disk while you play (`teach_me.py`) |
| Record | The whole screen and all keys were recorded, also with another window in front | Only your game window, only while it is in front (`game_window.py`); private windows never end up in a recording |
| Record | Each picture was paired with the keys pressed *before* it | The picture is paired with what you did right after seeing it |
| Record | Many MMORPG keys were never seen (number pad, F keys, side mouse buttons); short taps were missed; chat typing was learned | 97 keys and buttons, short taps counted, chat left out (`inputs.py`, `ChatGuard`) |
| Train | One recording per AI; random parts of the same play in training and test | All your recordings of the same game made the same way; the test part is separate in time |
| Train | Rare keys ignored, fixed 0.5 limit for every key | Rare keys count more; every key gets its own limit, tuned on a part kept for that (`key_policy.py`) |
| Train | No early stop, no progress, no cancel; training blocked the app | Own process, progress, cancel, stops when it no longer gets better (`teach_mmo.py`) |
| Train | A rare key (open a chest) was pressed about 5 s too late | The 2 pictures just before a tap also teach that tap (`LEAD`), see below |
| Train | Turning the camera counted for only a tenth, so the AI often turned the wrong way | Higher weight (`LOOK_WEIGHT`), see below |
| Play | Taps of 0 ms, which games miss; keys fluttered on and off | Real press lengths; held keys only let go when the AI is clearly sure |
| Play | Clicks landed in the wrong place; one mouse button could only click *or* turn | The AI points at a place (`aim_net.py`); right button: short = click, moving = turn the camera |
| Play | No quick way to take over | Your own key press pauses the AI; ■ Stop and the stop key let go of everything |
| App | After a restart your recordings and AIs could not be found | Shown in a list; you can play, retrain or delete them (`teach_library.py`) |
| Installed app | Windows input parts (`win32api`) could not be loaded, so slower replacements were used silently | Loaded, and the build now fails if they are missing (`src-tauri/embedded/sitecustomize.py`) |

The network design is unchanged (MobileNetV3); the pointing part is an addition for "all my keys + mouse" AIs.

## How we test it without a real game
`python -m bot_mmorpg.plugins.gameplay.selftest` runs the whole chain in a pretend MMORPG drawn by the app: follow a
path with the camera, click enemies and use a skill when it is ready, open chests. A pretend player shows how for
4 minutes; then the AI plays new worlds from the picture only. **Rule, fixed beforehand:** at least half of what the
player reaches in each of the three jobs, and no key left down. A wrong press costs a second, so pressing at random
gets almost nothing (0-2 enemies, 0-1 chests).

**Final result: PASS on two recordings never used for tuning (seeds 11 and 12, run once, 2026-12-25).** Share of what
the pretend player reaches, summed over 3 new worlds:

| Recording | Enemies beaten | Chests opened | Time on the path |
|---|---|---|---|
| seed 11 | 72% | 82% | 108% |
| seed 12 | 88% | 56% | 92% |

How the two big training fixes were chosen (tuning recordings "c" and "d", one run each, so treat small differences
as luck):

| Setting | Recording | Enemies | Chests | Path |
|---|---|---|---|---|
| before (no early pictures, camera 0.1) | d | 7% | 12% | 22% |
| + 2 pictures before a tap (`LEAD = 2`) | d | 86% | 82% | 27% |
| + camera weight 0.5 | d | 52% | 76% | 78% |
| + camera weight 1.0 (**chosen**) | d | 82% | 68% | 93% |
| `LEAD = 2`, camera 0.1 | c | 85% | 94% | 80% |
| `LEAD = 2`, camera 0.5 | c | 66% | 91% | 115% |

Chests are the weakest part (56% at worst): there are only a few examples in a 4-minute recording. Longer recordings help.

## Still open (honest)
- It is a pretend game. A real MMORPG on the owner's Windows PC is the next proof (see `docs/TODO.md`, B).
- The AI sees one moment at a time. "Same screen, different goal" (go to the person or walk away?) needs memory: the
  Flare quest milestone failed 0/10 for that kind of reason (`docs/flare-quest-v2.md`).
