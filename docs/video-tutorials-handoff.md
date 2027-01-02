# Every new model gets a YouTube tutorial — made with AI Video Studio

Date 2026-12-18, updated 2026-12-20 · Owner request · Handoff from the AI Video Studio session.

**Standing rule:** after a model passes AutoTeach's gate and the fresh test and is published
(`model_publish`, `model_approve`), it gets a tutorial video draft, made with our
[AI Video Studio](https://github.com/ruslanmv/ai-video-studio) (branch `ultimate`). The video
explains how the model and its game work, honestly, to YouTube's best standards. The owner reviews
every video; **nothing is uploaded or approved automatically.**

This document is the contract between the two repositories. It does not change training, the
evaluation gate, evidence videos, showcase videos or the approved list.

**Owner review, 31 December 2026.** Before publishing a new or revised
episode, post direct links to both private cuts in the owner's chat.
Include their lengths, thumbnails and a short description of the challenge.
Wait for approval of the exact cuts. Past approvals apply only to the
versions already reviewed. Keep the existing series robot, colours,
narrator and captions. For the teen series follow
[the beginner guide](video-handoff/how-to-series.md).

## 0. Every new model → enable its tutorial (checklist, owner 2026-12-20)

Why: tutorials are how our games reach people on **YouTube** and bring players to BOT-MMORPG-AI and
ruslanmv.com. A model that works but has no video is invisible. So **enabling the tutorial is the last
step of publishing a public model**, not an optional extra. Do these steps every time, in this order:

| # | Step | Who | Done when |
|---|---|---|---|
| 1 | Model passes the gate + fresh test, evidence video, `model_publish`, `model_approve` (audience **public**, owner's word) | BOT session | approved list pins it |
| 2 | **Clean capture**: `devtools/showcase/` `--clean` → `presentation/<repo>.mp4` + `.json` (presentation-capture.v1) + `.events.jsonl` (presentation-events.v1), 30 fps, ≥1280×720, 60 s, a level the model never trained on; check with the Studio's `video-studio-models check-presentation`; publish to `bot-mmorpg-ai-videos/presentation/` with the owner's OK (section 2) | BOT session | file is on the Hub and passes the check |
| 3 | **Catalog entry** in `docs/games/catalog.json` with its media and `"tutorial": null` (= tutorial enabled, waiting for the video) | BOT session | the store page shows the game |
| 4 | **Tell the owner**: "model X is ready for its tutorial" (model repo, capture SHA-256). The Studio session (or this session, with the Studio's tools) runs `tools/produce_tutorial.sh` with the approved **template v3** (16:9 + 9:16), section 3 | owner → Studio | review pack delivered |
| 5 | Owner watches and approves the exact videos | owner | approval record (`tools/review_record.py`) |
| 6 | Publish to the Game Library (`tools/publish_to_library.py`), fill the catalog's `tutorial` block (title, video SHA-256, duration, chapters, captions, short) | Studio / BOT | store page plays the tutorial |
| 7 | YouTube: private upload from the owner's PC (`fetch_for_upload.py` → `approve-private` → `upload-private`), then the owner makes it public | owner | YouTube video id recorded |

Rules: only **public** models (good free games) get YouTube tutorials; dev test worlds and the bot
games (`devtools/bot_arena/`) keep their showcase/replay videos unless the owner asks. Tutorials never say
"use it only for offline play, never in online games" (owner, 2026-12-19); the AI-voice note, game credits
and licences stay. Nothing is uploaded or approved without the owner.

### Status (2026-12-20)

| Model | Tutorial | Where |
|---|---|---|
| `autoteach-supertuxkart-karts` | **done, do not redo**: owner-approved 2026-12-19, no offline-only ending, 2:34 — 16:9 `122295a63bfa…`, 9:16 `176ea144891c…` | Game Library `tutorials/autoteach-supertuxkart-karts/` (dataset `9b9c2ca0`), catalog `tutorial` filled; YouTube bundles ready in the Studio's private archive (`2026-12-19/upload-*`), upload is the owner's step |
| `autoteach-flightgear-bank` | clean capture published (`presentation/`); tutorial rendered 2:20 per cut (16:9 `fcc3b671…`, 9:16 `fceb956b…`) and **waiting for the owner's approval**; catalog `tutorial: null` | after approval: steps 6–7 |
| next public models (0 A.D., …) | not yet | follow the checklist |

Earlier SuperTuxKart cuts (v2 6 fps/30 fps, v3 2:38 `914b5d06…`/`a5fa746a…`) are superseded history in the
private archive. Known issue for every video: the voice says "BOT-MMORPG-AI" as "bottom M O R P G A I".

## 1. Who does what

| Step | Owner of the step | Output |
|---|---|---|
| Train, gate, fresh test, evidence video, publish, approve | BOT-MMORPG-AI (as today) | approved model, `evidence.mp4` |
| **Clean presentation capture + per-frame events** (new) | BOT-MMORPG-AI (`devtools/showcase/`) | `presentation/<repo>.mp4/.json/.events.jsonl` |
| Pinned sync, script, narration, motion graphics, overlay, walkthrough, render, QA | AI Video Studio (template v3) | private draft + review pack |
| Watch, listen, approve template and each video, decide on upload | Owner | approval record |

## 2. What BOT-MMORPG-AI adds after each new model

The existing showcase videos (`showcase/<model>.mp4`) have the AI's answer **burned in** and
smoothed (5 answers/s, majority over 1 s). That is right for the Game Library, but the tutorial needs
the **clean picture plus every frame's real answer**, so the Studio can draw its verified overlay,
pick real example moments (right / confidently wrong / not scored) and show the data flow.

Add a `--clean` mode to `devtools/showcase/` (do not change existing showcase or evidence outputs):

1. **Record** on a level/track/seed the model never trained on (prefer the fresh-test one). The game's
   own AI or scripted driver plays; offline only; free games only.
2. **Real frames:** simulator step = 1/fps (30 fps, or the game's native rate if lower, stated), keep
   every rendered frame; no interpolation, no duplicated frames, no generated imagery;
   ≥ 1280×720 (native, never upscaled), H.264 yuv420p, CRF ≤ 18, 60 s, skip countdowns/menus.
   **No overlay drawn** on the picture.
3. **Every frame:** the exact approved weights (hash = `weights_sha256`) answer with the
   student-manifest preprocessing; the truth comes from the **same rule as the labels**.
4. **Write `<repo-name>.events.jsonl`** (`presentation-events.v1`), one line per frame, in order:
   `{"frame", "prediction", "confidence" (0..1), "probabilities", "truth" (class or null),
   "scored" (truth is not null), "correct" (bool, or null when not scored)}`.
5. **Write `<repo-name>.json`** (`presentation-capture.v1`) with at least: `schema, purpose`
   ("presentation only; not training or evaluation data"), `game, game_version, simulator,
   simulator_version, track/level, seed, difficulty, driver, step_size_s, fps, frames,
   interpolated_frames: 0, size, model_input, repo_id, revision, weights_sha256, model_id,
   truth_rule, scored_frames, right, answers, video_sha256, overlay: "none (clean capture)",
   events, events_sha256, events_schema: "presentation-events.v1", classes, controller`,
   and the note *"Consecutive frames are highly correlated; this counter is not comparable to the model
   card's score."*
6. **Check before upload** with the Studio's own validator (same rules it applies later):
   `video-studio-models sync <repo-id>` then
   `video-studio-models check-presentation <repo-name>.mp4 <repo-name>.json` → `{"ok": true, …}`
   (smoothness: ≥ 90 % distinct frames over 5 s).
7. **Publish** (same owner approval as evidence videos) to `ruslanmv/bot-mmorpg-ai-videos` at
   `presentation/<repo-name>.mp4`, `.json`, `.events.jsonl`. Never overwrite; never put it in the
   model repo; it is never used for training or evaluation.

Reference implementation (SuperTuxKart, pystk2, owner-approved candidate):
`ai-video-studio/tools/stk_presentation.py --clean` (imports this repo's `stk_run.kart_scene` and
`export.load_bundle` read-only). `devtools/showcase/stk_capture.py` and `gym_capture.py` already do the
hard part (frame-stepping); they need the clean output and the per-frame event writer.

## 3. Making the video with AI Video Studio

```bash
git clone -b ultimate https://github.com/ruslanmv/ai-video-studio && cd ai-video-studio
bash tools/setup_media_env.sh                     # venvs, pinned Kokoro voice, voice policy (once)
export WORK=~/.video-studio-work VIDEO_STUDIO_DATA=~/.video-studio-work/studio-<round>
cp <clean capture>/<repo-name>.{mp4,json,events.jsonl} $WORK/presentation/   # until the Hub path is read
REPO_ID=ruslanmv/<repo> CARD_TEXT="<ModelHub card text>" BOT=../BOT-MMORPG-AI \
APPROVER="<who reviewed the walkthrough as a real capture>" \
  bash tools/produce_tutorial.sh sync model frames walkthrough render review asr
```

Read the Studio's `docs/VIDEO_PRODUCTION_PLAYBOOK.md` and `docs/TEMPLATE_V3.md` first. Output for the
owner in `$WORK/deliver/<repo-name>/`: 16:9 and 9:16 MP4s, SRT captions, contact sheet, phone view,
before/after, QA report (`review.json`), speech check (`asr.json`). Template v3 is **owner-approved** (re-approved 2026-12-19, fingerprint `3e50fb27…`); any change to it needs the
owner's re-approval of the new fingerprint; v2 is the approved fallback.

## 4. YouTube standard every video must meet

Template v3 implements most of this; the reviewer checks all of it.

**Story and pacing**
- Hook in the first 5–7 s with real footage: one right answer and one confident mistake.
- One clear promise in the title card; a 2–3 minute video; a new visual beat every 3–6 s.
- Structure: hook → what it is → how it works (frame → input size → network → answer) → honest
  score → real moments → real walkthrough (download → first answer) → one call to action.
- Show, don't tell: real gameplay and the real app, never mock UI. Zoom into the UI so phones can read it.
- Always a 9:16 cut for Shorts and phones (same facts, vertical layouts).

**Honesty (non-negotiable)**
- Macro-F1 is never called accuracy or shown as a percentage; it sits on a 0–1 scale next to the
  same-split baseline. The card's fresh test is quoted as written, with its source.
- Confidence is "how sure", not "how often right". A confident mistake is shown, not hidden.
- Clip counters state their denominator and that consecutive frames are not a test score.
- A perception model never "plays" the game: say who drives (game AI / scripted pilot).

**Picture and sound**
- 1080p, 30 fps (60 only if captured at 60), H.264 High, yuv420p; captions safe area (bottom 14 %),
  5 % margins; text ≥ the size floors; contrast ≥ 4.5:1.
- Narration: pinned Kokoro am_michael, 0.96, en-us; −16 LUFS integrated, true peak ≤ −1 dBTP
  (YouTube normalises to about −14 LUFS, so this sits safely); listen for mispronunciations.
- Captions: SRT, at most two lines of 42 characters, at least 0.7 s each.

**Packaging (owner decides before upload)**
- Title ≤ 60 characters, keyword first, no clickbait claims the video does not prove.
- Thumbnail: a real frame, 3–5 big words, high contrast (not yet automated in the Studio).
- Description: two-line value summary, links (BOT-MMORPG-AI, model, ruslanmv.com), copyable command,
  chapters, game and model licences/credits, synthetic-voice disclosure.
- End screen: the end card leaves the right side empty for YouTube elements; one call to action.
- YouTube settings: altered/synthetic content disclosure on, "made for kids" decided by the owner,
  private first.

## 5. The plan continues (owner, 2026-12-18)

The video rule above is **added to** the next-generation factory plan
([next-generation-model-factory.md](next-generation-model-factory.md)); it does not replace it, and the
SuperTuxKart video is **not** made again (section 0). Continue the plan in this priority order:

**~~G02 SuperTuxKart retry~~ (dropped by the owner on 2026-12-19: the SuperTuxKart model and tutorial already work) → 0 A.D. (new) → G03 steady flight → G07 Play mode → G06 review →
G05 LunarLander → G08 Luanti → G09**

| Item | Status | What | Video step |
|---|---|---|---|
| G06 Model-ready exporter for AI Video Studio | first draft | One standard file per model: version, fingerprint, scores, evidence video, licence, approvals. The Studio reads it to make videos safely. Next: agree the format (Studio position below), then freeze it. | — |
| G07 Play mode in the app | not started | Pick a model, press Play, the AI plays the free game; Stop always works. Starts with a game that has a passing model (CarRacing now, SuperTuxKart if the retry passes). | a "watch it play" video only after the control is certified |
| G08 Luanti (Minecraft-like) | — | Fix the weak parts of its seeing model (sand, trees), then a small task (walk to and gather wood), then surviving. | when a public model is approved |
| G09 OpenTTD and Endless Sky | — | Real goals with each game's own allowed scripting: one profitable OpenTTD route, or fly to a target in Endless Sky; scored against simple baselines. | when a public model is approved |
| G10 Smart Base research | basics built | Prove a shared genre starting model (Racing, Flying…) makes new models better or faster, tested fairly on unseen games. A base is promoted only after a repeatable gain. | — |
| G11 Five-game portfolio | — | Five games where the AI does a real, tested thing, each with clean videos, an easy "get the game" guide and honest limits: the showcase for players and for AI Video Studio. Likely SuperTuxKart, FlightGear, CarRacing, 0 A.D. or Luanti, and one more. | each gets a tutorial (SuperTuxKart already done) |
| G12 Scale | later | 20, then 50, then 100 free games, only after a review of quality, computing cost and real player demand. | — |

When any of these produces a newly **published public** model, do sections 2–3 for it.

### G06 — the AI Video Studio session's position on the format (for the owner to confirm)

Both repos currently call their file `model-ready.v1`, with different shapes. Proposal:

1. **Names.** BOT's exporter output becomes `bot-model-export.v1` (what BOT *declares*). The Studio keeps
   `model-ready.v1` for the manifest it *builds and verifies* (pinned approved list, weights download,
   evidence). One name, one meaning.
2. **The Studio never trusts the export as written.** It re-checks every hash and revision against the
   Hub (as `video-studio-models sync` does today) and refuses on any mismatch.
3. **What the export should add, because only BOT knows it** (the Studio uses these in videos):
   - `metrics.fresh_test`: `metric_name` (e.g. "accuracy on scored frames"), `numerator`,
     `denominator`, `levels` (e.g. 6 named tracks), `split_id`, `excluded` (e.g. "karts 12–35 m");
     today the Studio must say "the card does not define the metric";
   - `limitations`: the usual mistakes with counts (e.g. "kart_close when clear: 399");
   - `game.official_url`, `rights.game_license`, `rights.model_license`, `credits`;
   - `driver`/`offline_interface` and `control_certification` (null for perception models);
   - `presentation`: `path`, `video_sha256`, `events_sha256` of the clean capture (section 2).
4. **Freeze** after one model (FlightGear) round-trips: BOT export → Studio sync verifies → tutorial
   renders without hand edits. The Studio side then reads the export as an optional input.

## 5b. Every new model goes into the Game Library, as a store page (owner, 2026-12-18)

The live Game Library is https://ruslanmv.com/BOT-MMORPG-AI/games.html, built from `master` (`docs/games.html`);
`ultimate` reaches it when the owner merges it into `master`. Players are gamers, mostly teenagers: the page
should feel like Steam or the PlayStation Store, but **simpler**.

**Reference: the SuperTuxKart store block** (`#stkStore` in `docs/games.html`, PR from AI Video Studio):
big player with poster + English captions (muted autoplay only when on screen, never on reduced-motion or
data-saver), a media strip (🎓 Tutorial · ▶ Gameplay showcase · 📱 Short · 🔬 Test clip), clickable chapters,
an honest verdict box (the card's fresh-test score, with what "new" means), 4–5 plain facts (what the AI does,
runs on, AI size, game, licences), tags, a **Free** price box with **Get the AI** + **Get the game**,
collapsible system requirements, and a credit line (made with AI Video Studio, AI-voice narration, real gameplay).

**For every newly published public model:**
1. Its tutorial is made with AI Video Studio and approved by the owner (sections 2–3), then published with the
   Studio's `tools/publish_to_library.py` to `bot-mmorpg-ai-videos/tutorials/<repo-name>/`
   (`tutorial-16x9.mp4`, `tutorial-9x16.mp4`, `captions-en.srt`/`.vtt`, `thumbnail.jpg`, `tutorial.json` with
   titles, chapters and hashes).
2. The game gets a store page in the same style. Make it data-driven instead of copying HTML: one
   `docs/games/catalog.json` (per game: title, one-line pitch, verdict, facts, tags, links, media from
   `tutorial.json` and `showcase/`) and one small renderer, so the library grid card opens the game's store
   page and new games need only a JSON entry. Keep the SuperTuxKart block working while migrating.
3. Library cards stay simple: cover, one line, score, "▶ Watch", "🎓 Tutorial", "Get the AI".
4. Check in a real browser: desktop and phone, media loads from Hugging Face, captions show, no page errors,
   every number matches the model card. Then PR into `ultimate`.

Dev test-world models stay under 🧪 Test worlds with a showcase video only (no store page) unless the owner
says otherwise.

## 6. Things the Studio found for BOT-MMORPG-AI to fix (not changed by the Studio)

1. **ModelHub label:** the details drawer shows the held-out macro-F1 as *"Learning Score On New
   Pictures 90%"* and the baseline as *"Guessing 37%"*. Held-out test pictures are not "new
   pictures", and macro-F1 is not a percentage score. Suggested: "Test score (macro-F1): 0.90 ·
   guessing: 0.37", with the fresh-test line kept as it is.
2. **Truth rule height (hypothesis, unverified):** `stk_run.karts_around()` uses only x/z. On
   multi-level tracks a kart on another level may count as "ahead" (seen as "game says kart close"
   with no kart visible, e.g. Cocoa Temple). Check with y; change the training rule only through the
   normal gate and owner approval.
3. **Two `model-ready.v1` drafts:** this repo's `devtools/model_ready/exporter.py` and the Studio's
   `video-studio-models sync` (which builds its own manifest from the approved list, model revision and
   evidence video). Agree one schema before freezing v1; the Studio does not import the exporter's
   files yet.
4. **Bridged capture banner:** walkthroughs recorded through the Playwright bridge show
   "Sidecar: Starting… 0s/60s"; a status shim for the bridged shell (dev only) would remove it.

## 7. Prompt for the next BOT-MMORPG-AI session

> Read CLAUDE.md and docs/video-tutorials-handoff.md (section 0 first). Standing rule (owner, 2026-12-20):
> after every new public model, **enable its tutorial** so we can spread our games on YouTube: clean 30 fps
> capture + events published to `bot-mmorpg-ai-videos/presentation/` (with the owner's OK), a catalog entry
> with `"tutorial": null`, and a note to the owner that the model is ready for its tutorial; the video is made
> with AI Video Studio (branch ultimate, template v3, `tools/produce_tutorial.sh`) and approved by the owner,
> then published to the Game Library and the catalog's `tutorial` block is filled. SuperTuxKart is done (do not
> redo it); FlightGear's tutorial waits for the owner's approval. No tutorial says "offline play only / never
> online games". Continue the plan in the owner's order: 0 A.D., G03 steady flight, G07 Play mode, G06 review,
> G05 LunarLander, G08 Luanti, G09 (no more SuperTuxKart driving retries). Work on a branch from ultimate and
> open a PR into ultimate; never merge master; no upload, publication or approval without the owner.
