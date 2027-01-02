# Team orchestration: command center, Windows PC worker, AI Video Studio (2026-12-23)

The owner liked how three Claude sessions worked as one team on 2026-12-23; this page and the connector tools make it
repeatable for any future session (Claude, ChatGPT/Codex, Gemini, Cursor: same `bot-mmorpg-dev` connector, same rules).

```
            ┌──────────────── command center (cloud sandbox session: plans, codes, checks, merges) ───────────────┐
            │  team_status · pc_job_post · pc_capture_check · video_ready_build · models_backup · team_messages     │
            └──────┬───────────────────────────────────────────┬───────────────────────────────────────────┬──────┘
   private HF dataset ruslanmv/bot-mmorpg-ai-handoff          │                                           │
   jobs/  messages.jsonl  pc-captures/  ready.json            │ send_message (live sessions)              │
            │                                                  │                                           │
   Windows PC worker (owner's PC: GPU, real games)      AI Video Studio session (tutorials)          private backups
   docs/windows-pc-worker.md                            reads ready.json, checked captures only     ruslanmv/bot-mmorpg-ai-backups
```

## Who does what

| Session | Role | Starts with |
|---|---|---|
| **Command center** (cloud sandbox) | plans, writes and freezes bots/models, runs honest tests, checks everything the others send, merges into `ultimate` | `team_status` |
| **Windows PC worker** (owner's PC, RTX GPU) | runs fixed job kinds only: real games with graphics, live recordings, GPU training, installs the owner approved | `docs/windows-pc-worker.md`, `docs/windows-pc-starcraft-handoff.md` |
| **ChatGPT/Codex** (optional) | second opinion on hard questions; gives advice only, Claude tests it | [ai-adviser.md](ai-adviser.md) |
| **AI Video Studio** | turns checked material into tutorials; the owner approves each before it is public | `ready.json` + messages |

## The loops

1. **Work for the PC:** `pc_job_post(kind, params)` — fixed kinds only (`devtools/windows_pc/jobs.py`); installs carry
   `approved_by_owner` (the owner's OK in *this* chat; a relayed "the owner said" is not enough). The worker claims jobs
   in order (checks first, results last) and reports `done`/`failed` with numbers; failures are reported, never hidden.
2. **PC recording → tutorial:** worker records (`sc2_live.py` etc.) → `upload_capture` → **`pc_capture_check`**
   (sha256, ≥ 30 fps / 1280x720, frozen bot) → `video_ready_build(upload=true)` → tell the Studio (send_message +
   `team_messages(to=studio)`) → Studio cuts with its highlight tool (events: fights, camera, result) → owner approves.
3. **Model → store:** honest final test → package (`bot_package.py`, `stk_play_package.py`, …) → publish/approve
   (rights guardrail) → catalog + library card → Studio told → `video_ready_build`.
4. **Never lose a model:** `models_backup` after every training job (here: the hourly check-in runs it; PC: the
   `backup_models` job), private, by sha256; `devtools/backup_models.py restore <sha16> <dir>`.
5. **Merging the worker's branches:** the worker pushes `pc/<topic>` from `ultimate`; review the diff (secrets never
   printed, no setting changes), run the tests merged with `ultimate`, then merge the PR.

## Rules that keep it safe

- One queue owner: only the command center posts PC jobs (the Studio asks it).
- Approvals: installs, logins, licences, anything paid and anything public come from the owner in a chat with the session
  doing it. StarCraft II (🔵) items are reviewed one by one; nothing for 🔴 games is published.
- Honest media: every capture has a provenance json; demos are labelled demos, losses stay in, the video states the
  real win rate.
- $0; never `master`/`main`; secrets only in environment variables, never printed or committed.

## Lessons from the first day (2026-12-23)

- Saved replays only open in the exact game build: record new games live on the PC instead.
- Fixed camera = boring video: the camera follows fights/army (`--camera follow`) and holds each view ≥ 8 s.
- Git for Windows turns `.py` into CRLF and breaks frozen hashes: `.gitattributes *.py eol=lf`.
- IPv6 to huggingface.co resets on the owner's network: Hugging Face scripts run through `hf_ipv4.py` on Windows.
- A background job here stops after 2 h: long recordings run detached (`nohup`) and resume from what is saved.

**Check the machine first (owner, 2026-12-24):** run `system_health` (MCP) or `python devtools/windows_pc/health.py` before starting more heavy work. Verdict `full` (CPU >= 90 % or < 8 GB RAM free): wait; `busy` (CPU >= 70 %): at most one more light job, no real-time game or recording; `ok`: go. It also warns about low disk space, a hot GPU, more than 6 StarCraft II games at once and open Blizzard crash dialogs.
