# Teach an AI from your own play: walk, gather and fight, one quest

For open-world RPGs where only the picture is available (no open client, no built-in teacher). One lesson after the
other, one AI per lesson; the next lesson starts only when the one before passed. Tool: `devtools/own_play/own_play.py`
(`check` and `train`; reads recordings only). Recording: the app, Premium AutoTeach → To play the game → I'm the teacher.

| Lesson | What the player records | Why this way |
|---|---|---|
| 1 Walk from A to B | 4 sessions of 10 min. Track a target so its marker is on the screen, walk there, take the next one. Different places, always daylight. No fights, no menus, no map while recording | The AI sees one picture at a time: B must be visible in the picture, or nobody could learn where to go |
| 2 Gather and fight | 5 sessions of 10 min of the same short round: walk, pick up, one small group of enemies, go on. Same characters, same skills | Few kinds of situations, each seen often. Rare moments are learned worst |
| 3 One simple quest | 10 repeats of the same kind of quest: go to the marker, talk, do it, come back | Needs memory of the step. **Not solved yet**: today's network has none (Flare quests 0/10) |

**Changed on 2026-12-26, before any lesson was recorded:** lesson 1 starts with **one clear road** between two places the
player recognises (20-30 s), walked there and back again and again, with some deliberate mistakes that are corrected.
That is the smallest walk that can be checked. Markers and different places come after it.

**One request for everything:** `own_play` with `what: lesson`, the game's program (`exe`), its window title and a lesson
name. It opens the game, records pictures, keys, mouse and a video while the player walks from A to B, checks every
recording, and when there is enough play and the game is closed it trains and writes `<data>/own_play/<lesson>-report.md`.
Menus and standing still are cut from a copy before training; the originals stay as they are. Earlier recordings with the
same lesson name count. The walk itself is the player's. Tested with a pretend game only so far; the video part and the
opening of the game have not been tried with a real one.

**The simple way, step by step (connector tool `own_play`, or `devtools/own_play/launch.py`):** `record` (the player says yes to
Windows once, then holds W in the game: beep, play, beep; no window to click) → `status` → `check` → `train` →
`result`. It is the app's own recorder and folder, so the recordings also show up in the app. Why it exists: a normal
program can neither click in the app nor read keys when the game and the app run as administrator.
First real try, 2026-12-26: picture, W and camera saved from a game that runs as administrator.

Give each lesson its own game name in the app, always the same one: recordings with one name are learned together.

## Before recording for real
One minute first, then `own_play.py check`. It finds: black pictures (exclusive fullscreen), no keys (the game runs as
administrator, the app does not), camera not saved (controller), a menu recorded instead of play, too few minutes.

## Rules, written before any recording exists (2026-12-25)
- Test parts are separate stretches of the play (`split_recording`), used once.
- **Picture test:** better than a player who never looks at the picture, in micro- and macro-F1 (the trainer's gate).
  Lesson 1 also needs the camera turned to the correct side in at least 60% of the test moments with a clear turn.
- **A picture test is not proof of playing.** It says "predicts the player's next move", and is reported that way.
- **Proof of playing** is done with the same lesson in a game where bots are allowed: Veloren on our own offline world,
  from the picture only. Lesson 1 there: 20 walks of 60-150 m to a visible target, at least 12 arrive, and at least 4
  more than always walking straight ahead.
- Our sessions never send input to online games that forbid bots, and publish nothing for them
  (`docs/publishing-guardrails.md`). Recordings and models of such a game stay on the player's PC.

## Still to build
1. Memory: several pictures in a row instead of one, and the current step of the task (lesson 3 needs it).
2. The Veloren window player for the proof above (picture in, keys out, our own offline world).

## Walking lessons: the network that passed in Veloren

`devtools/own_play/walk_net.py` trains the small network of `docs/veloren-picture-walk-task.md` (20 of 20 there) on the
player's own walks. It learns the average camera turn of the next half second, because a person moves the mouse in bursts,
and reports how well it predicts pieces it never saw, next to never turning. For a good walking lesson record the same way
several times, start a little wrong each time, and now and then drift off and come back.
