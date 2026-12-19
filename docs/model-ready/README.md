# model-ready.v1 (draft) — handoff to AI Video Studio

One JSON file per **approved** model, written by
`devtools/model_ready/exporter.py export <repo_id> --out <file>`. Field names follow AI Video
Studio's `docs/GAME_MEDIA_FACTORY.md` ("Proposed model-ready.v1 fields"). Status is **draft**
until the Studio session confirms the schema; nothing imports it automatically yet.

What the exporter guarantees (checked in `tests/test_model_ready_exporter.py`):

- the model is on the admin's approved list, and the pinned Hugging Face revision's weights
  still match the approved fingerprint (`validate --online` re-checks against the live list);
- `manifest_sha256` and `evidence.sha256` are hashes of the real downloaded files;
- `model_kind` is `perception` for every model so far, with `control_certification: null` —
  none of them plays a game; a `policy`/`hybrid` model must carry a certification;
- game licence, model licence and the official site are present (credit, never bundling);
- deterministic output (same inputs → byte-identical file); no path traversal, no credentials;
- unknown values stay `null` (`game_digest`, `evaluation_report_sha256`, `signature`) —
  nothing is invented. `model_approved` ≠ `gameplay_approved` ≠ `media_approved`.

`examples/` holds the manifests for all 16 approved models, generated 2026-12-18 from
BOT-MMORPG-AI `ultimate`. Weights and videos are referenced by pinned URL and hash, never copied.

Validate a file: `python devtools/model_ready/exporter.py validate FILE [--online]`.

## G06 review: `bot-model-export.v1` draft and the FlightGear round trip (2026-12-19)

Following the AI Video Studio's position (`docs/video-tutorials-handoff.md` section 5), BOT's
exporter now writes **`bot-model-export.v1`** (what BOT declares); the Studio keeps `model-ready.v1`
for the manifest it builds and verifies itself. Old `model-ready.v1` files still validate.
**Draft only, not frozen** (the owner decides).

Added (only BOT knows these; from `docs/model-ready/fresh_tests.json`, re-checked against the model
card at export, a mismatch stops the export):
`metrics.fresh_test` (metric name, numerator/denominator, baseline, named levels, what was left
out), `limitations` (usual mistakes with counts), `driver`, `rights.credits`, and `presentation`
(the published clean capture's video/events hashes). `control_certification` stays null for
perception models.

**Round trip, live Hub, 2026-12-19:** BOT export vs the Studio's own `video-studio-models sync`
(downloads and checks everything itself):

| Field | FlightGear | SuperTuxKart |
|---|---|---|
| model revision | match | match |
| weights SHA-256 | match | match |
| student manifest SHA-256 | match | match |
| evidence video SHA-256 | match | match |
| presentation video SHA-256 | match (Studio re-checked: 149/150 distinct in 5 s, 1122/1141) | none published |
| game name, model licence | match | match |
| fresh test 391/427 · 1283/1782, levels, limitations | BOT only (the Studio says "the card does not define the metric") | BOT only |

Next (owner): confirm the names and fields; then the Studio reads the export as an optional input for
the honest-score and limitations scenes, and the schema is frozen. Exports:
`docs/model-ready/bot-model-export/*.json`.
