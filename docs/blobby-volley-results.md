# Blobby Volley 2 results

[Rules and splits](blobby-volley-task.md) were committed at `92921dba` before training.
The selected network won **8 of 16** development starts against Union.
Development is for selection. It is not the independent test.

## Freeze before the one-time test

- Student SHA-256 `4a402224675c413dfa814117ab61c16f0824cbba100d69b104c1ea3525e28fe6`
- Original random network SHA-256 `b48bd753fb5eaf117a8ba44f135499dff9dc6426eaec06de5a7b6022ce2eb5d5`
- Source, engine, training evidence and development freeze SHA-256 `c4a27dad39cc36d63a7773401e265c09ec850564b0ef12a46691741c9e75fe13`
- DuelMatch build SHA-256 `02c3acad540275109e6ad6ebfe16b95c63f631dc98790f75915920ce1d615ece`

## Verdict • failed

The neural player won **9 of 48** starts (18.75%). It needed 24.
It beat both unfamiliar opponents at least once. Its margin over the untrained
network was nine wins, below the required twelve. All 192 comparison matches
are spent. The [factory guide](blobby-volley-factory.md) explains how to
check the report without spending them again.

| Player | Wins | Losses | Timed out |
| --- | ---: | ---: | ---: |
| Neural student | 9 | 4 | 35 |
| Scripted teacher | 10 | 0 | 38 |
| Follow the ball and jump | 0 | 48 | 0 |
| Same net before training | 0 | 24 | 24 |

Each group below splits the same 48 student starts. Never add different groups.
Matches reuse seeds across sides, serves and delays. These are paired
observations and should not be treated as 48 independent samples.

| Group | Starts | Wins | Losses | Timeouts |
| --- | ---: | ---: | ---: | ---: |
| com_11 | 24 | 7 | 4 | 13 |
| gintonicV9 | 24 | 2 | 0 | 22 |
| Delay 24 (easiest tested) | 16 | 9 | 0 | 7 |
| Delay 17 | 16 | 0 | 2 | 14 |
| Delay 8 | 16 | 0 | 2 | 14 |
| Played left | 24 | 3 | 1 | 20 |
| Played right | 24 | 6 | 3 | 15 |
| Served first | 24 | 6 | 3 | 15 |
| Received first | 24 | 3 | 1 | 20 |

The game applies a one-sided position error to some left-side Lua bots
at high delay values. Side effects and repeated starts limit generalization.
The student led in 12 timeouts, was level in 16 and trailed in seven.
Even converting all 12 leads to wins would yield just 21 of 48.
The separate first-to-15 match against reduced ended **7–5 at 15 minutes**.
It was a timeout. No wins are awarded for leading at the deadline.

## What changed during development

A 32-unit network using low returns won 6/16. Adding high contacts and
a second attack reduced this to 4/16. A loose return sometimes looked
like the player's own set. We added an estimated origin for the ball,
more contact features and widened the hidden layers. The selected student
reached 8/16. Those changes were tested together, so we cannot assign the
gain to one feature. All eight other development starts timed out.

The teacher won 18 of 24 training matches and timed out six times.
We kept 161,803 labeled decisions including difficult rallies. No
development or final observations entered the lessons.

## App check and next experiment

In a temporary developer fixture, the real neural policy won a practice
match 3–0 against axji-0-2 (seed 17). Stop cancelled seed 18 against reduced.
Escape cancelled seed 19 against hyp014. Headless Chromium used the app's
My models UI, simulated Tauri IPC and an isolated package list, with the
real authenticated Play API, PlayManager, adapter and local game engine.
The ordinary package list excludes this student. No packaged Windows test,
public Play card or game count change. Export correctly refuses this result.

The teacher also timed out in most starts. Before retraining, compare
the existing teacher with a version that aims at uncovered court space.
Use the opposing player's visible position, record rally length and points
per minute, and require more complete wins within the same time limit.
Use practice opponents and new seeds. Reserve new opposition for a fresh
preregistered test. Never reuse this comparison to choose the next model.

Archived report SHA-256 `05c406233907791c0f1e3b166bcc0ef1a4bfdce15ab6b5b62196566c36d8a3f0`.
