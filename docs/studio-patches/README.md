# Patches for AI Video Studio (this session can only read that repo)

`v3-template-fixes.patch` (against ai-video-studio `ultimate` 111dde1), for the Studio session to apply:
- Driver wording follows the capture's provenance (no "Driver: game AI" / "race" on FlightGear).
- Fresh-test card shrinks to fit long scores.
- `produce_tutorial.sh review` no longer copies the 9:16 cut as the 16:9 one.
- **Owner request (2026-12-19):** the v3 end card no longer says "Use it only for offline play,
  never in online games" (narration, end-card disclosure and YouTube description).
  The owner-approved v2 template (`autotutorial.py`) still has the line: changing it changes its
  pinned fingerprint, so it needs the owner's re-approval first.

Apply: `git am docs/studio-patches/v3-template-fixes.patch` in the ai-video-studio checkout.
Studio tests: 50 passed with the patch.
