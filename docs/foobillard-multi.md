# Split the pack · FooBillard++ private preview

**One shot, five balls.** Can a network choose the ball, pocket and power when
the easiest angle is blocked? Open **ModelHub → My models**, choose
**FooBillard++ · Split the pack**, then **Play**. Look for the highlighted
pocket, watch the replay and check whether the cue ball stayed up. **Stop**
or **Escape** ends the shot. Use **Play** again for a new practice table.

This preview uses a source checkout on Linux. It draws real engine trajectories
from ball positions. It does not read a game window, play opponents or clear a
nine-ball rack. The [last-nine](foobillard-factory.md) player is a separate
experiment in the same game. Neither counts as a downloadable public game yet.

## What learned

The [teacher](../devtools/foobillard_multi/pilot.py) attempted both legal balls
(1 or 2), six pockets and three powers (18%, 26%, 38%) on each of 1,024 tables.
It found a clean shot on 941. We kept **all 36,864 outcomes**, including the 83
tables with no clean option. The [CPU trainer](../devtools/play/shot_outcomes.py)
uses class-balanced logistic loss and 400 full-batch Adam updates. One network
scores each candidate from 17 geometry and power inputs with 32 tanh units
and 608 parameters. At Play time it ranks 36 options without trying any shots.
Fixed geometry sets aim. The offline engine simulates just the chosen stroke.

On 160 development layouts the teacher made 143 and the student 142, including
65 of 80 with deliberate blockers. We committed the [rule](foobillard-multi-task.md)
before training and the [freeze](../devtools/foobillard_multi/freeze.json)
before the [single final test](../devtools/foobillard_multi/score.json).

| Same 300 new layouts | Clean pots | Of 150 deliberately blocked | Scratches |
| --- | ---: | ---: | ---: |
| Teacher with 36 trials | 268 | 125 | 0 |
| Neural student | 256 | 118 | 14 |
| Clear lane, smallest cut at medium power | 241 | 106 | 19 |
| Student's ball and pocket at medium power | 240 | 107 | 15 |
| Smallest cut ignoring blockers at medium power | 120 | 0 | 5 |
| Random choice | 38 | 12 | 22 |

The student passed with **85.3% clean pots**. It called the 1 on 160 layouts
and the 2 on 140. It chose soft, medium and firm 128, 111 and 61 times.
Changing power alone turned 17 failures into wins and one win into a failure.
Against the clear-lane rule the paired result was 19 gains and four losses.
The 44 misses or fouls include 14 scratches. Practice highlights are independent
of these scores. The earlier 219/240 result was on an easier, different task.

## Restore and check

Follow the [environment guide](foobillard-factory.md#reproduce-from-a-source-checkout)
and [build the five-ball helper](../devtools/foobillard_multi/native/README.md).
Use a new private work folder and the project backup with owner access.

```sh
export BOTMMO_FOOBILLARD_MULTI_ENGINE="$PWD/.dev-data/multi-shot"
export BOTMMO_FACTORY_HOME="$PWD/.dev-data/factory"
export BOTMMO_FACTORY_APP_ROOT="$PWD/.dev-data"
./factory register foobillard_multi
./factory validate foobillard_multi
python devtools/backup_models.py restore f61c32cc241d5ef3 .dev-data/restore-multi
cp -n .dev-data/restore-multi/models/f61c32cc241d5ef3/student.json "$BOTMMO_FACTORY_HOME/foobillard_multi/"
./factory benchmark foobillard_multi
./factory export foobillard_multi
./factory verify-play foobillard_multi
./factory prepare-video foobillard_multi
python devtools/foobillard/ui_check.py --game foobillard_multi --app-root .dev-data --output "$HOME/pool-ui-check" --chromium /usr/bin/chromium
```

For a local training reproduction, replace the restore and copy commands with
`./factory teach foobillard_multi` and `./factory train foobillard_multi`.
The archived comparison requires the exact pinned student. Never change hashes
to accept a new fit. Benchmark reads the saved score. Both finals are spent.

For playback from the review ZIP, extract into the app data root so that
`factory-previews/foobillard_multi/` contains just `student.json` and
`report.json`. Keep the native helper variable set for the app. No executable
is in the ZIP. A built Windows installer has not been tested.

Check `matching_engine` in the Play receipt and brief. If it is false, report
that practice used a different binary and keep the original score attached to
the frozen helper. Rebuilt binaries can differ across platforms.

Both students potted practice 17–19 and cancelled 20 using authenticated Play.
The Chromium walkthrough used the actual UI and FastAPI backend with a test
bridge for Tauri IPC. It verified missing and modified data, compact layout,
completed shots, Stop and Escape. It did not exercise a packaged desktop build.
