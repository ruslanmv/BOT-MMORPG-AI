# Progress board

One page for all sessions. Read this first instead of the old history. Change only your own rows, keep it short, link the numbers.
Plan by the owner, 2026-12-29. **Goal: an AI that learns every new game faster because of the games before it, and shows it with numbers.**

| Session | Does | Share |
|---|---|---|
| Core AI (BOT, cloud, CPU) | walking, memory, getting off rocks, one engine for all games; checks and merges | 50 % |
| PC training (Windows, GPU) | trains on private recordings, compares with the model in use | 30 % |
| Games Lab (cloud, CPU) | new games, one at a time | 15 % |
| Video Studio (cloud, CPU) | shows what passed its test; idle when there is nothing new | 5 % |

**Raw logs are not in git** (owner, 2026-12-29): they are in the private dataset `ruslanmv/bot-mmorpg-ai-backups`, folder `repo-archive/`, under the same path; `python devtools/logs/store.py get <path>`.
**Research history, all sessions:** [physics/](physics/README.md). Add each result as its own small file, failures too.

## Milestones
| | Goal | Done when | State |
|---|---|---|---|
| M1 | Tests that cannot be fooled | comparisons without evidence are refused | **done 2026-12-29** (#497) |
| M2 | Rocks | half as many recoveries, at least 95 % of the new ground | practice only: 55 % fewer with "straight ahead only". Changing what she does **after** a rock was tried five times and never helped, so the work is now: see it before. PC trains better eyes |
| M3 | One walking engine | the same engine walks in Luanti and Veloren | **started:** eyes and an own map walk to a marker in Luanti ([rule](open-world-m1-task.md)); lessons are being recorded |
| M4 | Learning passes from game to game | experiment D needs less Veloren data than B | rule to be written first. Small step before it: do free Minecraft recordings help the Luanti eyes? [No: 0.889 with and without](../devtools/open_datasets/PLAN.md), 2026-12-29 |
| M5 | 25 games of level 3 or higher | each checked on its own | audit of the 19 first |
| M6 | Candidates are trained and compared by themselves | a worse model is never taken, the old one stays | parts exist |
| M7, M8 | 50, then 100 games | as M5 | later |

## M4: the experiment (Core AI)
A simple rules; B trained on Veloren only; C the Luanti model as it is; D the Luanti model plus a little Veloren. Same unseen
Veloren ways and the same training budget for all. The rule, the ways and the amounts of data are written down before any training.
**First to find out:** our patched Veloren client, which gives the true position, exists only as a Windows build. Either it
builds here too, or the recording runs on the PC.

## Levels of a game (Games Lab)
L0 connected; L1 recognises pictures; L2 single actions; **L3 reaches a stated goal by itself**; L4 also on levels it never saw;
L5 learned faster thanks to another game. Only L3 and higher count towards the 100. Say for each game too whether its player is
learned, partly learned or written by hand: a hand-written bot can be L3 and still teach the walking engine nothing.
Every game brings one thing others can use: a skill, a connection, data or a test.

## Targets (not results)
| | Now | Target |
|---|---|---|
| Luanti, blocked ways found | 76.0 % | 85 % |
| Luanti, false alarms | 7.1 % | 5 % |
| One look | 4.5 ms | 5 ms or less |
| Recoveries | 55 % fewer, practice | 50 % fewer, tested independently |
| New ground kept | open | 95 % |
| Reaches a goal it never saw | open | 80 % |

Finding more and fewer false alarms pull against each other: both together need a better model, not another limit. A new test
needs new worlds; 67001-67024 are used up. Practice numbers and Genshin numbers are never mixed.

## How we work
- One idea, one experiment, its rule first. Two failures with the same idea: change the method.
- A fault gets a test that fails, then the repair. Failed ideas go to [lessons-learned](lessons-learned.md).
- Read what changed, not everything. Long programs run alone and write short JSON.
- Pull requests only; merging needs the owner. Safety rules and written limits are not loosened.
- Tried and dropped, don't repeat: another way off a rock (back first, along the slope, one side, giving up the goal); a short look left and right after a rock; a planner on the local map; a larger rock memory
  (20 pixels); carrying a finished picture model from another game into Genshin.

**Genshin recordings (owner, 2026-12-29): only the dataset is uploaded, never videos.** The training features of each run (2 pictures a
second and labels, `devtools/learning_lab/video_features.py`) go to the PRIVATE dataset `ruslanmv/bot-mmorpg-ai-genshin-private`, so the
work can go on later. Then its video may be deleted to free the drives, only through `devtools/windows_pc/free_video_space.py`: it
proves first that every picture and label is online.

Details of the Genshin work: [work board](genshin-work-board.md).
