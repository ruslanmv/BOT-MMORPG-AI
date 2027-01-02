# Which players can go on YouTube?

A downloadable player, a private evidence clip and a public tutorial have separate checks.
Use the offline report from the repository root. It reads local files, prints JSON and never uploads anything.

```bash
python devtools/video_handoff/release_filter.py --only model
python devtools/video_handoff/release_filter.py --only video
python devtools/video_handoff/release_filter.py --only studio
python devtools/video_handoff/release_filter.py --only editorial
python devtools/video_handoff/release_filter.py --game-id crafter
```

| Field | What it means |
|---|---|
| `model_eligible` | Game Scout allows model distribution in principle. Keep the existing model quality, packaging and approval checks. |
| `video_eligible` | Project policy allows consideration of public footage and screenshots. Check the actual assets separately. |
| `studio_ready` | Exact public source IDs with matching evidence in the saved Studio handoff. A different player in the same game needs its own evidence. |
| `editorial_only` | Legacy public source with a numerical score and no explicit pass. Keep drafts private pending evaluation evidence. |
| `evidence_only` | Development models available for private evaluation clips. |
| `youtube_upload` | The supplied final cut and review match a public source, with all required decisions recorded. |
| `youtube_monetize` | The same upload check passes and the review also confirms commercial rights and owner approval to monetize. |

For example, the `crafter` game has a development model named `autoteach-crafter-facing`.
Its score describes a visual classifier. The [standalone pickaxe player](crafter-play.md)
has its own benchmark, model revision and two separately approved Game Library
cuts. Desktop approval, YouTube upload and monetization remain separate decisions.

## Review a final cut

1. Check the latest game policy, test report and approved model revision. Refresh the registry and
   [private handoff](video-handoff/README.md) through their normal workflows if stale. The filter
   cannot see changes made elsewhere until the local records are refreshed.
2. Run the report for the game. Choose an exact ID from `studio_ready` and copy its
   `source_sha256` value. Compute the final file hash with `sha256sum final.mp4` or
   `Get-FileHash final.mp4 -Algorithm SHA256` in PowerShell. Use lowercase hexadecimal.
3. Review the actual cut, game and asset licenses, voice, music, thumbnail, credits,
   privacy and the accuracy of the claim. Include these details in the decision record.
   Get the owner's approval for this exact release. Save the review privately under
   `.dev-data/` with the actual references, decisions and validity dates. A silent cut
   still needs an audio check. Set a check to true only when verified.

```json
{
  "game_id": "",
  "source_id": "",
  "source_sha256": "",
  "video_sha256": "",
  "reviewed_on": "",
  "expires_on": "",
  "owner_decision_ref": "",
  "rights_ref": "",
  "owner_approved": false,
  "result_verified": false,
  "footage_cleared": false,
  "audio_cleared": false,
  "thumbnail_cleared": false,
  "credits_checked": false,
  "privacy_checked": false,
  "commercial_rights": false,
  "commercial_permission_ref": "",
  "owner_monetization_approved": false
}
```

Use YYYY-MM-DD dates, inclusive in UTC. The owner and rights references must point to evidence
the reviewer has checked. The filter verifies that these fields are present. It cannot authenticate
the reviewer, check the references, determine legal rights or guarantee YouTube Partner Program eligibility.

```bash
python devtools/video_handoff/release_filter.py --video final.mp4 --review .dev-data/review.json --only youtube
python devtools/video_handoff/release_filter.py --video final.mp4 --review .dev-data/review.json --only monetize
```

An empty array means no item matched. Remove `--only` and add `--game-id GAME_ID` to see why.
A successful command alone grants nothing. Use only a positive decision for the returned
`reviewed_source_id` and `video_sha256`. Review again if the thumbnail, metadata, evidence,
terms or approvals change. Changes to the file, source fingerprint or validity dates
invalidate the check. Keep rejected or expired reviews private.

[AssaultCube’s package terms](https://assault.cubers.net/docs/license.html) prohibit commercial use.
For that game, monetization also requires a distinct `commercial_permission_ref` pointing to
written permission from the rights holder. A non-monetized upload can still be commercial.
Check that use separately when reviewing the footage.

## How sources are matched

The filter checks the [current rules](publishing-guardrails.md), both generated rights records,
exact identifiers in the Game Library and bot task registry, and `docs/video-handoff/ready.json`.
Models require an explicit pass in the catalog. Set `verdict.status` to `PASSED` only with
verified test results. A legacy headline beginning with “Pass” or “Passed” can also qualify.
Conflicting evaluation fields or negative results invalidate a pass. Numerical scores alone
can inform private editorial work. A capture needs an exact `source_id` and matching game
to attach to a player. Unassigned captures remain in the private top-level list for review.

New secondary catalog IDs go in `SECONDARY` in `release_filter.py` after confirming the game.
A similar name never suffices. Source fingerprints include current rights and either the bot
task with its test document or the catalog record with a pinned model revision and weights hash.
The list covers Game Scout games. The separate proposal list may contain additional tasks.

## Interactive board

From the repository root, build a standalone local HTML report. By default the second tab reads the 100 proposed tasks in
`devtools/video_handoff/player-plan.csv`. The optional `--candidates` flag can replace that snapshot.
The use screen is preliminary planning context from 31 December 2026. It grants no permissions. The plan tab matches exact titles to registry categories.
Only the separate Game Scout tab shows existing sources and artifact decisions.

```bash
python -m devtools.video_handoff.board --out release-board.html
python -m devtools.video_handoff.board --out release-board.html --candidates ml-player-review.csv
```

Supply the same optional `--video` and `--review` arguments to check a final cut.
Regenerate the board after changing evidence, rights or approvals. The exported board
is a snapshot for internal use. Each row for an approved cut identifies the reviewed source.
