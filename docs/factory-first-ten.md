# Ten games for the neural player series

The order below is the production queue. The questions are proposed challenges.
A video title must describe what the player actually did. Check the existing
catalog, Studio archive and open PRs before starting a title. Resume existing
work in place. Count one game once, even if it has several students.

| # | Game and proposed challenge | Evidence so far | Next playable test |
| ---: | --- | --- | --- |
| 1 | [FooBillard++][pool] · Can AI master nine-ball? | Two private one-shot players passed. The second scored [256/300](foobillard-multi.md) with blockers. | Show **Split the pack** now. Reserve “master nine-ball” for legal full racks with lowest-ball contact, fouls, turns and an opponent. |
| 2 | [Trigger Rally][trigger] · Can AI survive a mountain rally? | A [scripted driver](../devtools/trigger_rally/README.md) completed Warm Up in headless vehicle physics. | Collect steering, throttle and braking lessons. Hold out entire stages. Require a real mountain finish before using that title. |
| 3 | [Dust Racing 2D][dust] · Can AI beat experienced drivers? | Prior CPU check reached Play and listed 16 tracks. | First complete a timed lap. Compare races on new tracks at matched starting positions. Name the opponent difficulty and show the actual result. |
| 4 | [Blobby Volley 2][blobby] · Can AI win a volleyball match? | Main menu reached. | Track ball and jump timing, switch court sides, play full local matches against a fixed opponent. |
| 5 | [X-Moto][xmoto] · Can AI master impossible jumps? | Clean profile reached loading. | Complete a stock level. Test balance, landings and retries on unseen jumps. |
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

## What Trigger Rally needs next

Warm Up is an easy development stage. Its map and full car state are available
to the teacher. Agree on the inputs the final player can actually see before
collecting a dataset. Compare a compact network on local road direction and
vehicle motion against a speed-matched driver, a steering heuristic and its
teacher. Test a short history only if a single step loses control on bends.

The pool trainer ranks discrete choices. Rally driving needs a new adapter for
continuous commands. Keep steering in [-1, 1] and both pedals in [0, 1]. Log
ordered checkpoints, time off road, rollovers, resets and adjusted finish time.
Use new terrain families for the final. Multiple starts on one course measure
repeatability only. Keep the full game and headless simulation results separate.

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
