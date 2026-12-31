# Game Model Factory · FooBillard++ pilot

**Player experience.** In ModelHub, open **My models → FooBillard++ · Sink the 9 → Play**.
Watch the highlighted pocket, both balls and the result. Play again gives a fresh practice
layout. Stop or Escape cancels the shot. The private card appears only with a working local
helper, Pillow and the reviewed pair of files. This is a developer preview on Linux.

**Scope.** The player gets two ball positions and chooses one of six pockets.
A fixed controller aims one ball diameter behind the nine with power 0.31 and no spin.
FooBillard++ simulates the chosen stroke. The app draws a top view of that trajectory.
A clean pot needs contact, the nine down and the cue ball still on the table.
Full racks, opponents, image recognition and controlling the desktop game remain untested.

## What learned

The [teacher](../devtools/foobillard/pilot.py) tries all six options in the original
offline engine. Its demonstrations include 961 clean pots and 63 failures. The
[trainer](../devtools/play/neural_fit.py) fits a neural scorer to all 1,024 decisions
using cross-entropy and 400 CPU Adam updates. Each pocket gets the same nine geometry
features, 32 tanh units and one output score, with 352 learned numbers in total.
The [student](../src/bot_mmorpg/plugins/gameplay/neural_ranker.py) picks the highest
score. No trial shots, lookup table or teacher are available to that decision.

The [rule](foobillard-task.md) preceded training. Teacher and student passed development
checks on 128 layouts with 126 and 114 clean pots. Commit `4489a488` froze
[inputs and weights](../devtools/foobillard/freeze.json) before the
[one comparison](../devtools/foobillard/score.json) on 240 fresh layouts.

| Player, identical layouts and controls | Clean pots | Rate | Scratches |
| --- | ---: | ---: | ---: |
| Teacher with six simulations | 227 | 94.58% | 0 |
| Neural student | 219 | 91.25% | 10 |
| Smallest cut angle | 215 | 89.58% | 13 |
| Nearest pocket | 135 | 56.25% | 17 |
| Random pocket | 64 | 26.67% | 24 |

The student passed the preset pot, scratch, random and nearest gates. It picked the
same pocket as smallest cut on 232 layouts. Only four outcomes differed in wins,
all in the student's favor. This is weak evidence of an advantage over simple geometry.
The [five-ball follow-up](foobillard-multi.md) adds two blockers and learns shot power
on separate layouts. The narrow private pass earns no credit toward 100 public playable games.

## Save progress

Codex and Claude Code should use the current PR branch for each checkpoint.

1. After each meaningful change, run the relevant checks. Commit the scoped code,
   tests and documentation together. Record failures and the next step if unfinished.
2. Push that commit to the same working branch before starting the next milestone.
   Compare `git rev-parse HEAD` with `git ls-remote origin "refs/heads/$(git branch --show-current)"`.
   Report the branch and short commit ID once the hashes match. If a push fails,
   preserve the local commit and report that the remote copy is still pending.
3. For training runs, keep weights, lessons and logs in the private backup.
   Verify the backup and record the model key so another session can restore it.
   Never repeat a spent final to reconstruct lost evidence.
4. Resume from the last verified checkpoint. Keep the review PR open and leave
   `ultimate` unchanged until the owner authorizes a merge.

## Reproduce from a source checkout

Use the project's backend environment with NumPy, Pillow, FastAPI and httpx. The
reference was Linux x86-64, GCC 14.2, Python 3.12 and NumPy 1.26.4 with one BLAS
thread. Follow the [native guide](../devtools/foobillard/native/README.md) to
download and verify the Debian source, build the local helper and check its physics.
No upstream game assets or binaries ship with this repository or the model.

From the repo root, use a fresh working directory and the same environment for every stage.
`python factory` also works. The local app root defaults to the Tauri development folder
`.dev-data`. Use `--app-root` or `BOTMMO_FACTORY_APP_ROOT` to match another sidecar.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export BOTMMO_FOOBILLARD_ENGINE="$PWD/.dev-data/foobillard-shot"
export BOTMMO_FACTORY_HOME="$PWD/.dev-data/factory"
./factory register foobillard
./factory validate foobillard
./factory teach foobillard
./factory train foobillard
./factory benchmark foobillard
./factory export foobillard
./factory verify-play foobillard
./factory prepare-video foobillard
```

- Registration records a reviewed adapter, rights and rule locally. Validation checks
  the teacher. Teaching and training keep private data under the working directory.
- **The final layouts are spent.** Benchmark now validates the saved score against
  the student, rule, freeze and pinned report. It prints `archived=true` and
  `reran_layouts=false`. Check `matching_engine` before comparing local behavior.
  The original freeze includes the CLI as it was at evaluation. Delivery and archive
  handling changed later. The teacher, feature extractor, model and native source
  hashes are checked against that freeze. Never replace the pins to fit a rebuild.
- Different numerical libraries can change the bytes. A new student has no claim on
  the archived pass. To use the exact student instead, start with an empty work
  folder, run register, follow the restore steps below and resume at benchmark.
- Export creates only `factory-previews/foobillard/{student,report}.json` under the
  app data root. A modified model, changed report or extra file blocks Play.
  Keep the engine variable set when starting the app.
- Verify-play uses the authenticated Play router and the real offline adapter.
  Practice shots 17, 18 and 19 all potted and the fourth stopped. Delivery checks
  completed shots separately from wins. A failed retry withdraws the previous brief.
- Prepare-video writes a private `foobillard/video-brief.json` for the separate studio.
  It never renders or publishes. Rights remain `research_only`. Require review of
  the exact media, owner approval and normal release checks before public use.

### Restore the private model

Use an authenticated Hugging Face environment with access to the project backup.
The model key is `87fff7cf4e10c39e`. The two JSON files are data only. Keep the weights,
full lessons, per-shot traces and recordings outside Git.

```sh
python devtools/backup_models.py restore 87fff7cf4e10c39e .dev-data/restore
cp -n .dev-data/restore/models/87fff7cf4e10c39e/student.json "$BOTMMO_FACTORY_HOME/foobillard/"
```

### Review in the app

Run the optional walkthrough with Playwright and Chromium installed. It exercises
the real frontend and ModelHub FastAPI backend in a temporary data root, with a test
bridge in place of native Tauri IPC. It checks hidden / changed files, Play, replay,
Stop, Escape and a compact layout. The packaged desktop shell is still unverified.

```sh
python devtools/foobillard/ui_check.py --app-root .dev-data --output "$HOME/foobillard-private-checks" --chromium /usr/bin/chromium
python -m pytest -q tests/test_game_factory.py tests/test_factory_preview.py
```

Choose a private output folder outside the app root. Omit `--chromium` to use
Playwright's browser. Keep any screenshots out of Git.

## Private review video

For every new playable model, generate a private clip after verify-play. Keep
the misses. If verification fails, report the failure and withhold the tutorial.
Install FFmpeg with H.264 support. Run from the checkout with the same app
root and engine settings. Choose a new output file outside the repository.

```sh
python -m devtools.game_factory.review_clip foobillard_multi --app-root .dev-data --output "$HOME/split-the-pack.mp4"
```

The two pool adapters support this command. Use `foobillard` for Sink the 9.
The clip shows all three practice shots in order, without audio, from the
actual Play traces. This is separate from fresh-test evidence. For each pass,
give the studio the prepare-video brief for a narrated landscape and vertical
review. Label selected shots, retain a failure and show what the app actually
does. Follow [the series guide](video-handoff/how-to-series.md), close on the
app and omit QR codes. Send private links to the owner before publication.
A new adapter needs its own practice capture and failure tests.

## Adding the next game with Claude Code or Codex

1. Check the existing catalog and rights, write an independent task rule and commit
   it first. Set aside separate practice, teaching, development and final streams.
2. Implement the [pilot interface](../devtools/foobillard/pilot.py). Specify the
   plan digest, action order, feature names, source files, counts, engine, teacher
   checks, lessons, comparison, pass rule, Play check and studio guidance. Each
   lesson contains one feature row per action, the teacher's index and a success
   flag. Test with the tiny two-action example in `tests/test_game_factory.py`.
3. Register trusted code in `GAMES` and `PLAY_SOURCES` in the
   [CLI](../devtools/game_factory/cli.py). This first trainer supports a fixed set
   of discrete actions. Vision, continuous control or temporal models need another
   trainer and runtime with their own tests.
4. After the check passes, review and commit the generated `freeze.json` under
   `devtools/<game>/` before running benchmark once. One coordinator owns this
   comparison. The local `final.started` guard only covers its working directory.
   Any interruption consumes that split. Preserve failures and commit the small
   `report.json` as `score.json` for either verdict.
5. For a pass, review the code, add the app adapter, permit the offline game and
   register both data digests and the trusted policy in `factory_preview.py`.
   Run export, verify-play and the UI walkthrough. Back up the student privately,
   prepare the brief and open a review PR into `ultimate`. Keep release separate.
