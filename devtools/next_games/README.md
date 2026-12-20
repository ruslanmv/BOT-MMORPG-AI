# Game Scout

Open [scout.html](scout.html) in a browser from a local checkout. Keep its sibling files together. The original [technical table](plan.html) remains available. Both pages are developer tools.

1. Filter by platform and test result. Choose **Best visuals** or **YouTube potential** for editorial estimates, or **Plan priority** for the original queue.
2. Select a heart to shortlist a game. Open a card to read connection details and blockers.
3. Pick a planning stage, enter the next concrete action and choose **Save plan**. An empty action displays a suggestion. Use the stage filter to find the next recording or Studio handoff.

Use **Ready to record** once the run or replay can be captured. Use **Ready for Studio** after reviewing the footage, events and evidence against the [tutorial handoff](../../docs/video-tutorials-handoff.md). These are manual planning labels. They never change the test verdict, certify a model, upload footage or approve publication.

## Share a plan

Changes are local to the browser and page location. **Export plan** downloads a JSON snapshot of all planning stages, tasks and favorites. **Import plan** validates game titles and replaces local planning data after confirmation. Export before switching machines, moving the checkout or clearing browser storage. There is no live team sync. Avoid secrets in task notes.

## Maintenance

Run `python3 devtools/next_games/plan_100.py` from the repository root after changing the game list. Commit the regenerated JSON and HTML together. Keep titles unique and stable because they identify planning records. Update preview keys and exported plans when renaming a game.

The page lazy-loads illustrative images from third-party sites listed in `previews.js`. Opening it contacts those hosts. Previews can differ from the tested build and are not cleared production footage. Missing or unavailable previews have a fallback. The planner and technical table work offline.

Run `python3 -m unittest discover -s devtools/next_games -p 'test_scout.py'` to check the generated pages and references.
