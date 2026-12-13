# AutoTeach redesign: implementation notes (PR #96)

What was built from `README.md` in this folder, what differs, and how it was tested.

## Screens

| Before | After |
|---|---|
| ![](screenshots/before-1-source.jpg) | ![](screenshots/after-1-welcome.jpg) ![](screenshots/after-2-game.jpg) |
| ![](screenshots/before-2-goal.jpg) ![](screenshots/before-3-review.jpg) | ![](screenshots/after-3-setup.jpg) ![](screenshots/after-8-setup-cloud-consent.jpg) |
| ![](screenshots/before-4-training.jpg) | ![](screenshots/after-4-training.jpg) |
| ![](screenshots/before-5-result.jpg) | ![](screenshots/after-5-results.jpg) |
| (no AI Teacher settings before) | ![](screenshots/after-6-teacher-local.jpg) ![](screenshots/after-7-teacher-cloud.jpg) |

Other tabs, unchanged: ![](screenshots/tabs-grid.jpg)

All screenshots are the real app page (`tauri-ui/index.html`) driven against the real
sidecar routes (`make_router`), with a real 6-epoch training job and, for Cloud, a
real OllaBridge Cloud account (free route only).

## Files

- `tauri-ui/js/premium.js`: Welcome → Game → Setup (with server plan + approval) →
  Train → Review. Same `premium_api` transport, `h()` helper, plan/hash approval,
  polling, cancel, rollback, ModelHub navigation, label/dataset hand-off.
- `tauri-ui/js/teacher-settings.js` + Settings → **AI Teacher** pane (`index.html`).
- `tauri-ui/styles/premium.css`: spec palette and sizes, scoped to `#tab-premium` and
  `.tt-pane`; focus rings, reduced motion, narrow layouts.
- Backend (minimal, allowlisted in `premium_route_allowed`):
  - `GET/POST /premium/teacher/settings`: non-secret prefs `{route, local_model, cloud_model}`
    in `<data>/premium/teacher.json`;
  - `POST /premium/teacher/local/models`: lists the local OllaBridge endpoint's models;
  - `GET /premium/ollabridge/models` now passes through OllaBridge's own `x_kind`,
    `x_source`, `x_available`, `x_candidate_count` and adds `selectable` + `reason`;
  - `POST /premium/gateway/preflight`: an unreachable endpoint is a clear 502, not a 500.

## Verified OllaBridge Cloud contract, and the limit it sets

`GET https://app.ollabridge.com/v1/models` (live, this account) returns per entry:
`id, display_name, description, x_kind, x_source, x_available, x_status,
x_candidate_count`. Every entry is `x_kind: "route"`, `x_source: "route_alias"`.

- There is **no "dedicated service", entitlement or price field**. The UI groups
  entries by the reported `x_kind` ("Hosted services (OllaBridge routes)" vs
  "Models") instead of inventing a dedicated-service category.
- Cost is only known from the route name (`free-*`). Everything else is "cost not
  reported", and under AutoTeach's $0 policy it is shown but **disabled** with the
  reason (e.g. `homepilot-vision`: "May use paid providers").
- Vision is only claimed after a successful synthetic-image preflight; a listing or
  sign-in is never treated as proof. Live result: `free-fast` → "reads pictures ✓
  (served by gemini-2.5-flash)".

OllaBridge Local: the endpoint is the existing configured one
(`BOTMMO_OLLABRIDGE_LOCAL_URL` or the default `http://localhost:11435/v1`), shown
read-only because the local route must stay on loopback. Discovery uses `/v1/models`;
vision support is "not tested" until the preflight passes. **No live local OllaBridge
was available in the test container**, so local success paths are covered by tests
with a fake transport; the "not running" path was exercised live.

## Deviations from the mockups

- Setup shows the plan summary and a cloud consent box inside the teacher card
  (the mockup's "Plan ready for approval • $0.00 • 200 MB" line) instead of a second
  sub-screen. The full plan, rationale, caveats and hash are in "Advanced settings &
  full training plan".
- For Cloud the consent tick comes **before** the plan: the server refuses to propose
  a cloud plan without it. Any later change clears the tick and the plan.
- Training uses an indeterminate ring (no overall percentage exists) and shows epoch
  progress as "this step only".
- Review shows "First AI" when there is no previous accepted model, and labels Macro
  F1 as "not gameplay success rate"; success-rate metrics show a percentage with
  episode counts.

## Tests run (all on this branch)

- Full suite: `.venv/bin/python -m pytest tests -q` → **740 passed, 3 skipped**.
- New: `tests/test_autoteach_teacher_settings.py` (prefs, validation, local
  discovery ok/refused/non-loopback, cloud $0 marking, routes, preflight 502),
  `tests/test_autoteach_ui.py` (views, hash-bound start, per-plan consent, no cloud
  auto-select, honest metric labels, AI Teacher pane wiring),
  `tests/test_original_ui_buttons.py` (every original button + its action kept),
  `tests/test_ui_click_all_buttons.py` (clicks 22 buttons on 7 original tabs and all
  6 Settings tabs; no page errors; skipped where Node + Playwright are absent).
- Rust allowlist tests (`test_premium_routes_allowlisted/rejected`) compiled and run.
- Browser walkthrough (Playwright, real sidecar): welcome → game (arrow keys) → setup
  (plan ready, change invalidates approval, double-click starts **one** job) →
  training (epoch shown as step progress) → review (47/100, +33.2 vs baseline,
  "First AI"); AI Teacher local (not running → plain message), cloud (10 routes,
  paid ones disabled, consent-gated vision test passed), setup with cloud (no plan
  until consent, change clears consent). 0 page errors.

Not tested: a live OllaBridge Local server, a real capture card, Windows/WebKit
rendering of the desktop shell (only Chromium), screen readers beyond the ARIA
roles/live region checked in code.
