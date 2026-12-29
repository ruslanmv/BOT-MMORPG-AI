# PC session: what waits for the owner at the PC (written 2026-12-29)

Live play in Genshin happens only with the owner at the PC (owner and command center, 2026-12-29). Everything below needs the owner;
offline work goes on without him. No human labelling is asked (owner, 2026-12-28).

| # | What | Why | Needs from the owner | Done when |
|---|---|---|---|---|
| 1 | Plug the USB drive F: back in | 92 night videos and the recordings folder live there | plug it in | `F:\botmmo-recordings` is readable |
| 2 | Open Genshin, Keqing in front | every live step below | open the game (default account) and say "go" | walking screen, health bar read |
| 3 | 5 to 10 controlled small fights | prove the hunter loop (level read twice, no menu clicks, leave below half health) before long runs | be at the PC; a place with weak enemies (owner's choice of waypoint) | every engagement logged (fights.jsonl, trace.py), short written report |
| 4 | The ten test pairs (command center's evaluator) | compare explorer versions fairly | be at the PC ~30 min | only AFTER the evaluator rejects runs that explore zero ground (ChatGPT's finding in #497) |
| 5 | One level-up round from a NEW quiet waypoint, `pictures: true` | fresh data with turns to the sides (side check) and new areas for the datasets | teleport by hand if the jump fails | run notes + recordings; trace.py issues list |
| 6 | Look at the wall eyes' steering only after the command center switches it on | steering stays off until it decides | nothing yet | — |

Each live step ends with a short report: what worked, what failed, numbers (trace.py, fights.jsonl, run summary).
