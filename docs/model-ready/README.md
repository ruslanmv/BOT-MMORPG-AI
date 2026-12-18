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
