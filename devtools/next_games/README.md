# Game Scout

Open [scout.html](scout.html) in a browser from a local checkout. Keep its sibling files together. The original [technical table](plan.html) remains available. Both pages are developer tools.

1. Filter by platform and test result. Choose **Best visuals** or **YouTube potential** for editorial estimates, or **Plan priority** for the original queue.
2. Select a heart to shortlist a game. Open a card to read connection details and blockers.
3. Pick a planning stage, enter the next concrete action and choose **Save plan**. An empty action displays a suggestion. Use the stage filter to find the next recording or Studio handoff.

Use **Ready to record** once the run or replay can be captured. Use **Ready for Studio** after reviewing the footage, events and evidence against the [tutorial handoff](../../docs/video-tutorials-handoff.md). These are manual planning labels. They never change the test verdict, certify a model, upload footage or approve publication.

## Filter players and videos

From the repository root, run `python -m devtools.video_handoff.board --out release-board.html`
and open the saved file in a browser. The two tabs separate registered games from
proposed player tasks. Follow the [release review](../../docs/video-release-filter.md)
for each proposed video. No file is uploaded by this command.

## Share a plan

Changes are local to the browser and page location. **Export plan** downloads a JSON snapshot of all planning stages, tasks and favorites. **Import plan** validates game titles and replaces local planning data after confirmation. Export before switching machines, moving the checkout or clearing browser storage. There is no live team sync. Avoid secrets in task notes.

## Held-out games

One free game in five gets no AI, so that later an AI can be tested on a game it never saw (owner, 2027-01-01).
`held_out.py` has the fixed rule and the list; `registry.py activity start` refuses these games. Check every new game
with `python3 devtools/next_games/held_out.py GAME_ID` before any work on it.

## Maintenance

Run `python3 devtools/next_games/plan_100.py` from the repository root after changing the game list. Commit the regenerated JSON and HTML together. Keep titles unique and stable because they identify planning records. Update preview keys and exported plans when renaming a game.

The page lazy-loads illustrative images from third-party sites listed in `previews.js`. Opening it contacts those hosts. Previews can differ from the tested build and are not cleared production footage. Missing or unavailable previews have a fallback. The planner and technical table work offline.

Run `python3 -m unittest discover -s devtools/next_games -p 'test_scout.py'` to check the generated pages and references.

## Game Scout v2: Mission Control, registry and public roadmap (2026-12-20)

One source of truth, three views:

| File | What it is |
|---|---|
| `registry.py` → `registry.json` | `game-scout.v2`: one record per game with a stable `game_id` (`game_ids.json`, append-only). Every status is **derived from evidence** on each build: test verdicts from `devtools/bot_arena/tasks.json`, published models and tutorials from `docs/games/catalog.json`, recordings/replays/event logs from `docs/*-results/`, screenshots from `screenshots.json`, live work from `activity.json`. A failed test can never show as passed. |
| `mission.html` (`mission.py`, `mission.js`, `mission.css`) | **Mission Control** (dev, read-only): counters, "Currently developing" (only jobs with a fresh heartbeat; otherwise "No active development job" + the next queued game), grid and list views, filters, search, gallery with full-screen viewer, next actions, blockers, evidence, recent activity, last sync. |
| `public/roadmap.html` (`public_roadmap.py`) | **Public Game Roadmap draft**: Available now / In development / Coming next / Recently completed / Planned. Built through an allowlist of fields and games (no commercial or watch-only games, no paths, logs, job ids, blockers, external research images or dates); only our own captures as images. Not under `docs/`, so nothing is published until the owner approves and moves it. |
| `audit_screenshots.py` → `screenshots.json` | Screenshot audit with provenance: our own captures (`media/`, Game Library images) first, external references marked research-only; checks downloads, real images, size, aspect ratio, duplicates; prints coverage. |

**Agents keep it up to date (no manual edits):**
```bash
python3 devtools/next_games/registry.py activity start <game_id> "<what you are doing>" --job <id> --stage DEVELOPING|TRAINING|EVALUATING
python3 devtools/next_games/registry.py activity beat  <game_id> "-"        # at least every 3 h while running
python3 devtools/next_games/registry.py activity done  <game_id> "<milestone reached>"
python3 devtools/next_games/audit_screenshots.py   # when screenshots change (needs network for external refs)
python3 devtools/next_games/registry.py build && python3 devtools/next_games/mission.py && python3 devtools/next_games/public_roadmap.py
```
A job with no heartbeat for 3 hours is not shown as active. Tests: `tests/test_game_scout.py`.

### On the website (2026-12-20, owner request)
`python3 devtools/next_games/public_roadmap.py --site` writes `docs/roadmap.html` (the site's own look: style copied
from `docs/games.html`), its images to `docs/images/roadmap/`, and refreshes one section between
`<!-- ROADMAP:START -->` and `<!-- ROADMAP:END -->` in `docs/index.html` (inserted once after the Game Library
section; nothing else on the home page changes). `docs/games.html` gets a "Roadmap" nav link. Same allowlist and leak
test as the draft. It goes live only when the owner releases `ultimate` to `master`.
