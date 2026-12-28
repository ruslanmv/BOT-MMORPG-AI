# Run watch: how is the game going, in one line

Asked for by the owner on 2026-12-28: watch the gameplay better, fix faster, use fewer tokens.

```
the game's own notes ──► watch.py on the PC ──► one line every 15 minutes ──► the command center picks ONE problem
(steps, keys, fights)          │                                                      │
                               └─► alarm at once: health, a fallen character,         └─► show RUN PROBLEM: at most 25 rows ──► fix ──► practice ──► next round
                                   stuck for a minute, an error                                                                         compared by the same line
```

| Command | Says |
|---|---|
| `watch.py round --minutes 30 --save` | runs, new squares a minute, better or worse than the last rounds, marks → fights, chests, **what cost the most time**, where to look in the code |
| `watch.py alarm --minutes 3` | nothing, or one line when somebody must act |
| `watch.py show RUN stuck` | the rows round the worst moment |
| `video_handoff/messages.py read --new bot` | only unread messages |

Also as connector tool `run_watch`.

## How to work with it
1. Read the line. Take the problem at the front of LOST, only that one.
2. `show` its worst moment. No long logs, no videos, before that.
3. Fix, practice worlds, tests. In the next rounds the same line says whether it helped.
4. **One change per round**; the line carries the version. Better or worse counts only with 5 minutes of walking and three earlier rounds, and only outside their spread.

It reads only and sends numbers only: no pictures, no names. Limits: "stuck" is what the small map shows, so a wrong reading looks like it too; "won" without "hit seen" may be an enemy that left.
