# 🧪 AI Learning Lab — plan (additive, optional, isolated)

Status (2026-12-26): **step 1 built** (`devtools/learning_lab/inspect_recordings.py`; first use: the 68 Luanti walking lessons are all clean, so the round-1 student's failures are not bad data); the rest is design. The app and every current workflow keep working exactly
as before; the Lab is a separate developer tool that is used only when someone runs it.

## Why
Today every new game needs a hand-written teacher, and we only learn *that* a model failed, not *why*. The Lab adds
teachers, judges and coaches that work for many games, so each new game gets cheaper and each failure teaches us
something. Example that motivates it: the Luanti walking student (round 1, copied only good teacher walks) reached
0 of the first check worlds; it needs lessons from its own mistakes and an explanation of where it gets stuck.

## Rules (must hold for every Lab feature)
1. **New files only**: `devtools/learning_lab/`, `tests/learning_lab/`, `docs/learning-lab/`. Existing source files,
   app screens, installer, dependencies, permissions and defaults are not changed for the Lab.
2. **Read-only inputs**: existing recordings, weights, results and worker jobs are only read. Everything the Lab makes
   goes to `.dev-data/learning-lab/<experiment-id>/` (one fresh folder per experiment; nothing is overwritten).
3. **Local inference only**: Lab code calls OllaBridge **Local** explicitly (never the Cloud default of
   `devtools/pc_control/vision_agent.py`), runs the gateway preflight first and **stops** if local inference is not
   available. No automatic Cloud fallback; no request is sent in a dry run.
4. **Never activates or publishes**: a Lab model is a candidate; it reaches players only through the existing gates,
   final tests and approval.
5. **Measured**: each feature has a written goal and a test before it is used to decide anything.
6. **Polite with resources**: the scheduler waits while training, recording or a final test runs on the same machine;
   vision inference never shares a GPU with training or timed gameplay.
7. **Same game rules**: `game_profiles/permissions.json` decides where the Lab may record or press keys.

## Parts
```mermaid
flowchart LR
    R["Recordings & results<br/>(read-only)"] --> Q["Inspector"]
    R --> J["Judge"]
    J --> G["Regression tester"]
    T["Teacher<br/>(local vision model)"] --> S["Student<br/>(existing trainers)"]
    S --> G
    G --> C["Coach"]
    C --> T
    M["Experience library"] <--> C
```

| Part | What it does | Built from (unchanged, reused) | New file |
|---|---|---|---|
| Inspector | Checks recordings: black/frozen pictures, missing keys, wrong length, labels that contradict the picture | `devtools/own_play`, `devtools/open_world` and Veloren readers | `inspect.py` |
| Judge | Answers "won? closer to the goal? boss down?" from pictures, with a score of how often it is right | OllaBridge gateway (`ai_training/gateway.py`), results files | `judge.py` |
| Regression tester | A new candidate must keep what older models could do (same seeds, same rules) | Mission bench, `walk.py`, play packages | `regression.py` |
| Teacher | A local vision model (or Claude through `pc_*`) finds routes/actions; `route_walk.py` films them smoothly | `vision_agent.py` logic, `route_walk.py`, `teach.py` | `teacher.py` |
| Student | Trains candidates in fresh folders | `open_world/learn.py`, `mission_bench.py`, `picture_lesson.py` | `student.py` (thin) |
| Coach | Watches a failed run and says why; asks the teacher for lessons right there (DAgger) | Judge + teacher | `coach.py` |
| Experience library | Index of good and bad moments (picture, action, outcome) to reuse across games | JSONL/NPZ, SQLite if needed | `memory.py` |
| Scheduler | Splits work across PCs, waits for busy machines | `devtools/windows_pc/jobs.py` | `scheduler.py` |
| Dashboard | Plain-words HTML report for players: report card, "why did it fail?", AI vs its younger self | Benchmark page style | `dashboard.html` |

Modules are created only when their experiment needs them.

## Order (lowest risk first)
| Step | What | Goal before it is used |
|---|---|---|
| 1 | **Inspector** on existing recordings (read-only report) | finds the known bad recordings we already found by hand |
| 2 | **Judge validation** on games with known results (mission world, Beyond All Reason finals, Luanti walks, TORCS) | judge agrees with the real result in ≥ 95 % of runs, on runs it never saw; otherwise it is not used |
| 3 | **Regression tester** for candidates | the old model passes its own check again on the same seeds (sanity) |
| 4 | **Experience library** | can find the 10 most similar past moments to a new picture |
| 5 | **Local teacher + coach** (Windows PC GPU, Ollama vision model) | coach's reason for a failure matches what the trace shows in ≥ 80 % of checked failures |
| 6 | **Recovery training + curriculum** | candidate beats the round-1 student on the same check worlds and keeps its old abilities |
| 7 | **Dashboard** for teenagers | reads only Lab results; works without the Lab installed (shows "nothing yet") |
| 8 | **Several PCs** | jobs never overlap a running final test or training |
| 9 | **Self-practice programme** | research: only after steps 1-8 pass |

## First experiment (proposal): recovery and new routes
A. keep the frozen models and their final results untouched (Veloren picture walk 20/20 on one route; Luanti round 1)
B. test them on new, independently chosen routes/worlds
C. add controlled obstacles in practice worlds only
D. train a separate candidate with corrective lessons (student drives, teacher labels)
E. compare both on the same fresh worlds; F. check the candidate keeps what the old one could do.
Measured: arrivals, time, recoveries, interventions, teaching effort. Finals stay as they are.

## Technical precautions found in the code
- `vision_agent.py` defaults to `--route cloud`, and its `--dry-run` still sends model requests: the Lab passes
  `local` explicitly and does not call the model in a dry run.
- `open_world/learn.py` writes `model.pt` into its `--out` folder: the Lab always gives a new folder.
- Veloren (`devtools/veloren`, PC worker) and Luanti (`devtools/open_world`) store lessons differently: separate
  readers, no conversion of the originals.
- Some experiments keep state files (e.g. Veloren probes): the Lab works on copies.

## Who does what
| Machine / session | Part |
|---|---|
| Cloud session (command center) | plans experiments, inspector, judge validation, regression tests, reports |
| Windows PC (RTX 4080) | games with graphics, local vision model (Ollama), GPU training, one heavy job at a time |
| AI Video Studio | videos of passed experiments only |

Needs the owner for: running a local vision model on the Windows PC (install via the PC worker's install rules).
