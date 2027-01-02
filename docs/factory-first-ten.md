# Ten games for the neural player series

The order below is the production queue. Check `./factory eligibility "X-Moto"` with each exact title before building an adapter. Skip reserved games. The questions are proposed challenges.
A video title must describe what the player actually did. Check the existing
catalog, Studio archive and open PRs before starting a title. Resume existing
work in place. Count one game once, even if it has several students.

| # | Game and proposed challenge | Evidence so far | Next playable test |
| ---: | --- | --- | --- |
| 1 | [FooBillard++][pool] · Can AI master nine-ball? | Two private one-shot players passed. The second scored [256/300](foobillard-multi.md) with blockers. | Show **Split the pack** now. Reserve “master nine-ball” for legal full racks with lowest-ball contact, fouls, turns and an opponent. |
| 2 | [Trigger Rally][trigger] · Can AI survive a mountain rally? | The [neural driver](trigger-rally-student.md) passed 10/10 recovery trials on Warm Up, tying both its teacher and a simple steering rule. | Hold out entire stages. Require a real mountain finish before using that title. |
| 3 | [Dust Racing 2D][dust] · Can AI beat experienced drivers? | The [neural time trial](dust-racing-results.md) passed 4/5 unseen laps. The teacher finished 5/5. | Compare races against named computer opponents on fresh tracks at matched starting positions. Keep the five solo tests closed. |
| 4 | [Blobby Volley 2][blobby] · Can AI win a volleyball match? | [Original 9/48](blobby-volley-results.md), [attack 8/48](blobby-volley-v2-results.md) on different opponents. Both failed. | Check serves and returns against quick defenders on practice starts. Keep both tests closed. |
| 5 | [X-Moto][xmoto] · Can AI master impossible jumps? | [Reserved for transfer](x-moto-evaluation.md). Exclude i01 after the early engine check. | No training or player trials. Use the canonical ID `x-moto`. |
| 6 | [CaveExpress][cave] · Can AI deliver cargo without crashing? | Difficulty selection reached with graphics and controller warnings. | Confirm cargo pickup, delivery and crash events. Compare safe deliveries on new caves. |
| 7 | [Trophy][trophy] · Can AI survive combat racing? | Start Racing menu reached with sound errors. | Verify laps and damage. Compare survival and finishing position against the same opponents. |
| 8 | [Extreme Tux Racer][tux] · Can AI master downhill racing? | [Paused practice](tux-racer-task.md) after round 4 of 10. | Resume the existing checkpoint when the pause is lifted. Keep the existing rules, course split and audio workaround. |
| 9 | [GL-117][gl] · Can AI become a fighter pilot? | Splash screen reached with missing pilot saves. | Verify a clean profile. Fly through waypoints and land or finish a stock training mission before trying combat. |
| 10 | [Stunt Rally 3][stunt] · Can AI master realistic rally driving? | Already queued. No verified run. | Measure frame rate and checkpoint timing first. Use the owner's GPU only if the CPU is inadequate and the owner agrees. |

The earlier CPU checks were isolated Linux launches. A menu cannot establish
that the track runs smoothly, a player works, or that media may be published.
The links above point to package notices or upstream sources. Check the exact
version, tracks, art, fonts, sound and attribution separately before releasing
a model or footage. Keep music out of recordings. Avoid community downloads
with unclear rights. This list leaves the public catalog and permissions unchanged.

## From teacher to Play

1. Demonstrate a reliable scripted player on practice content. Record the
   observation, action and outcome, including mistakes and recoveries. Write the
   comparison rule, baselines, controls and fresh split before training.
2. Train a small neural student. Give it only observations the app can supply.
   Test whether randomizing the network makes the player worse. Freeze the model
   and code before scoring once on fresh content. Report failures.
3. Restore the exact weights from the private backup. Verify **Play**, **Stop**
   and visible results through the app. A script, a classifier or a simulation
   alone earns no playable game credit. Public credit also requires approved
   distribution and successful playback from the release download.
4. Save an [unedited practice clip](foobillard-factory.md#private-review-video)
   for each playable model. After a pass, send the evidence to the video team
   for the existing series. Show the owner the exact cuts privately. Review
   rights and get approval before public release.

## Trigger Rally in the factory

The [Warm Up experiment](trigger-rally-student.md) uses the offline vehicle
simulator. A road planner and simulator telemetry supply three numbers to a
small network. It controls steering, throttle and braking at 10 Hz. The ten
practice trials changed the driving disturbances on a single familiar road.

First follow the [native setup](../devtools/trigger_rally/README.md) through
the build step on Linux x86-64. The factory uses the same Python environment
with NumPy and Pillow. Use a fresh work folder to reproduce the training.

```sh
export BOTMMO_DEV=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
./factory register trigger_rally --work .dev-data/reproduction
./factory validate trigger_rally --work .dev-data/reproduction
./factory teach trigger_rally --work .dev-data/reproduction
./factory train trigger_rally --work .dev-data/reproduction
./factory drive trigger_rally --work .dev-data/reproduction
```

With `--work BASE` or `BOTMMO_FACTORY_HOME=BASE`, files live under
`BASE/trigger_rally/`. Without either setting, the default is the trainer's
`.dev-data/trigger-rally-student/`. The `drive` command checks the saved
weights, training evidence, code and engine before one undisturbed demo.
It reports checkpoint times, resets, time off road and adjusted time.

The comparison schedules are spent. Restore the original private run folder,
including the training files, freeze, report and trace, before using these
commands. A new training run alone has no archived result.

```sh
./factory benchmark trigger_rally
./factory trace trigger_rally
./factory prepare-video trigger_rally --output .dev-data/warm-up-review.mp4
```

These commands check the recorded comparison without driving again. The last
uses FFmpeg to make a private replay from the first recorded trajectories.
Choose a new MP4 outside the run folder. No game window was recorded.
The [private app check](../devtools/trigger_rally/app_check.py) drives the
same simulator through the authenticated Play and Stop API. With access
to the private archive, run the following from the repository root with the
native build in place. Start with **no** existing student directory. The
copy step refuses to overwrite an experiment.

```sh
python devtools/backup_models.py restore 61a94ecff7b8cd42 .dev-data/restore-rally
python -c "import shutil; shutil.copytree('.dev-data/restore-rally/models/61a94ecff7b8cd42', '.dev-data/trigger-rally-student')"
BOTMMO_DEV=1 PYTHONPATH=src python -m devtools.trigger_rally.app_check
```

The undisturbed demo finished all four checkpoints in 74.4 simulated
seconds with 2.0 seconds off road. A second drive stopped on request.
It rejected unauthenticated and online requests. This is a private backend
test. The full client, camera driving, unseen terrain and desktop Play
remain untested. This pilot has no app export or public release.

[pool]: https://metadata.ftp-master.debian.org/changelogs/main/f/foobillardplus/foobillardplus_3.43~svn170+dfsg-7_copyright
[trigger]: https://metadata.ftp-master.debian.org/changelogs/main/t/trigger-rally/trigger-rally_0.6.6.1-4_copyright
[dust]: https://metadata.ftp-master.debian.org/changelogs/main/d/dustrac/dustrac_2.1.1-2_copyright
[blobby]: https://metadata.ftp-master.debian.org/changelogs/main/b/blobby/blobby_1.1.1+ds-1_copyright
[xmoto]: https://metadata.ftp-master.debian.org/changelogs/main/x/xmoto/xmoto_0.6.3+repack-1_copyright
[cave]: https://metadata.ftp-master.debian.org/changelogs/main/c/caveexpress/caveexpress_2.5.2-4_copyright
[trophy]: https://metadata.ftp-master.debian.org/changelogs/main/t/trophy/trophy_2.0.4-1_copyright
[tux]: https://metadata.ftp-master.debian.org/changelogs/main/e/extremetuxracer/extremetuxracer_0.8.4-1_copyright
[gl]: https://metadata.ftp-master.debian.org/changelogs/main/g/gl-117/gl-117_1.3.2-5_copyright
[stunt]: https://github.com/stuntrally/stuntrally3
