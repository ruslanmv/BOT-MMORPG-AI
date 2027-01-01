# Dust Racing 2D • frozen student

The [original protocol](dust-racing-2d.md) was committed at `fc34c8bb` before training.

- Weights SHA-256 `fc14c7e895c8a1aba6bea63af4225e7fe6f852ce2ad0620a51f05912a625a029`
- Untrained SHA-256 `7aada47d9f02fe5cf2d428d36a89e1f989b54df6ebe9f9e44e9dc8fc1240f84c`
- Engine SHA-256 `ea8142c3f0c0322c51ef79e67912591d0844469c9f2f5d2163fff194c5e27033`
- Teaching SHA-256 `a6a50ce79ebfac5acd0e5c1478e08f15377ad06c1028e6db95a40810509014ed`
- Plan SHA-256 `26e663341a28eb0a3b0e0a974079d7a023e4db58ab71cdd664f2d43f017ce191`
- Freeze SHA-256 `061d3469ac6caccc69497adc46a607dbcc0b14a0ea35ab24744840ab4d9705b6`

Development checks before the sealed comparison

| Circuit | Lap | Ticks | Off track ticks |
|---|---:|---:|---:|
| twister | 1 | 1248 | 4 |
| Western Valley | 1 | 2236 | 90 |
| Crossroads | 1 | 3320 | 22 |

## One-shot comparison

**Pass.** The student finished four of five new circuits. It beat the
untrained control by four laps, one more than the required margin.
The teacher finished all five. At the cutoff the student was two checkpoints
short on Far Lands. The total off-track time was lower for the student
(278 ticks, about 4.6 seconds) than for the teacher (918 ticks, 15.3 seconds),
but it lost a finish. These five starts do not establish superiority, racing
skill against opponents or the ability to drive from pixels.

The freeze was pushed in `0c9cf504` before the first comparison drive.
The benchmark now verifies the archive without racing again.

The [private factory](dust-racing-factory.md) trained a 7 → 32 → 32 → 6 neural
policy on 16,869 decisions. Its 1,510 parameters choose steering and pedals.
For each track, **ticks / off-track ticks** reports a completed lap. A timeout
shows checkpoints reached after 5,400 ticks. Two ticks make one decision.
No incomplete case is dropped. All four drivers used the same start.

| Circuit | Neural | Teacher | Full throttle | Untrained |
|---|---:|---:|---:|---:|
| Diamond | 1708 / 0 | 1648 / 0 | 1548 / 374 | DNF 0/18 (5266 off) |
| curvastone | 3148 / 126 | 3026 / 200 | 3846 / 1166 | DNF 2/44 (5084 off) |
| Far Lands | DNF 39/41 (116 off) | 5250 / 68 | DNF 16/41 (3868 off) | DNF 1/41 (5064 off) |
| Radiator | 3082 / 36 | 3014 / 488 | DNF 12/19 (3744 off) | DNF 1/19 (5204 off) |
| straight | 2240 / 0 | 2316 / 162 | DNF 15/24 (218 off) | DNF 8/24 (4696 off) |
| Laps | 4 | 5 | 2 | 0 |
| Total ticks including timeouts | 15578 | 15254 | 21594 | 27000 |
| Total off-track ticks | 278 | 918 | 9370 | 25314 |

Report SHA-256 `b0cf756c069eecd45aae0908a788ff4e9da5f5c85428018c87b9ac7139c8f2e8`

## Development history

- The teacher finished all eight clean practice laps. Under forced steering errors,
  it finished seven. Twineburg stopped at 24/42 checkpoints. Keep the failed
  run in the evidence and its states in the lessons.
- The first student finished twister and Crossroads but reached only 19/34
  checkpoints on Western Valley. Its car stopped against a barrier, still
  asking for throttle. A slower experimental teacher got stuck on Twineburg.
- Keeping the demonstrations and changing only the pedal labels for earlier
  braking fixed the three-track development check. On Western Valley,
  off-track ticks fell from 4,192 to 90. Crossroads took 230 more ticks
  but off-track ticks fell from 454 to 22. A clean factory rebuild produced
  identical lesson and student bytes before the comparison.
- A separate recording of the frozen student on Infinity took 1,372 ticks
  and cleared 25/25 checkpoints. Suzuka took 2,104 ticks and cleared 73/73.
  Those are practice laps and contribute nothing to the unseen score.

## Private app check

The private backup restored byte for byte. All eight factory stages ran.
We verified the archived result, exported the restored student and report,
then exercised the authenticated Play router with the local Linux engine
on Xvfb. The practice view moved. The student completed Ring in 18.17
simulated seconds (18/18 checkpoints). Stop cancelled Infinity after it
started. The video brief is private. No Windows installer or public model
download was tested. Only a separate release check can establish those.

The browser walkthrough used the real My models UI and the Python sidecar
with a test bridge standing in for Tauri IPC. It also showed the moving map
and the Ring result. This is a separate check from the native practice video.
