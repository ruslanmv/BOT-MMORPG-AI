# AutoTeach AI — beginner-friendly Premium UI

## Task for Claude Code

Implement a production-quality frontend redesign of **the Premium · AutoTeach feature and its dedicated AI Teacher settings only** on the `ultimate` branch. Make it approachable for teenagers and first-time users, without reducing capabilities or changing the existing security boundaries. The core message is: **Choose a game → Set up your AI → Train → Review.** Offline learning is the simplest default where permitted; optional OllaBridge Local and dedicated OllaBridge Cloud services are first-class teacher choices, configured once in Settings and explicitly selected for compatible plans.

This is a design specification, not an implementation. The attached SVGs are editable visual references based on the proposed dark-purple gaming mockup; they are illustrative, not runtime screenshots. Do not copy example values into production.

## Visual references

| Welcome | Choose game |
| --- | --- |
| ![Welcome](01-welcome.svg) | ![Choose game](02-game.svg) |
| **Setup and approval** | **Training** |
| ![Setup and approval](03-setup-approval.svg) | ![Training](04-training.svg) |
| **Results** | |
| ![Results](05-results.svg) | |
| **AI Teacher settings — Local** | **AI Teacher settings — Cloud** |
| ![Local vision model](06-ai-teacher-local.svg) | ![Dedicated Cloud services](07-ai-teacher-cloud.svg) |

## Why

The current flow exposes architecture names, plan hashes, epochs, capability declarations, and raw evaluation metrics at the same visual priority as the main action. Small controls and repeated headings obscure the next step. The status banner can simultaneously suggest starting and running. Retain the data and functionality but present it progressively.

## Scope and implementation

- Inspect `tauri-ui/js/premium.js`, `tauri-ui/styles/premium.css`, and the Premium markup in `tauri-ui/index.html`; verify the current paths and existing tests before editing. The actual wizard has `renderStepSource`, `renderStepGoal`, `renderStepReview`, `renderStepper`, `renderJob`, `proposePlan`, `startJob`, `poll`, `cancelJob`, and `rollback`.
- Use the existing HTML/CSS/JavaScript and DOM helper `h()`. Scope selectors to Premium and its dedicated AI Teacher settings; do not redesign the sidebar, unrelated tabs, global theme or ModelHub. Preserve Rust/Python API contracts; any strictly necessary teacher-settings extensions must be minimal and allowlisted. Avoid new dependencies and remote decorative assets.
- Preserve the existing `premium_api` transport, route allowlist, server-side plan validation, approved hash, catalog IDs, job state machine and polling. No hardcoded catalog entries or training metrics. Keep server text as text nodes, not HTML.
- Maintain access to optional OllaBridge account/model settings, approved datasets, frame labeling, teacher request limits and capture settings. Do not remove capabilities to simplify the happy path. No new billing or paywall; Premium is a feature label.

## Screen 0 — Welcome (optional first visit)

Friendly robot illustration (local SVG or CSS), one sentence explaining the feature, and a single **Get started** button. Returning users go directly to game selection; active jobs take priority and resume their current view. No onboarding gate, subscription upsell or forced account setup.

## Screen 1 — Game

Use large keyboard-accessible platform cards with clear icons and labels. Populate platforms, games and sources from the catalog. Display Practice mode (offline) as an easy starting point for the research simulator. Keep original IDs unchanged. Show only compatible options as selectable; unavailable games and reasons must remain discoverable.

Rename Capture source to Game connection, suggest a source only when valid, and show required setup instructions and a link to capture settings when appropriate. Distinguish declared capabilities from verified capabilities; selected hardware is not proof of working capture. Clearly state observation-only limitations on real game sources. Never imply that a console or PC game can be controlled by AutoTeach. Continue only when the required selections are valid. Reset dependent selections and invalidate stale plans when platform/game/source changes.

## Screen 2 — Setup and explicit approval

Choose a permitted learning goal and a catalog-backed training effort. Default to Quick when valid; show the actual maximum duration in minutes, not an estimated promise or raw epochs. Use the existing permitted teacher-route defaults, never automatically select cloud. Keep required dataset/teacher inputs visible when applicable. Show the compatible teacher choice (built-in, local, optional cloud) in the main Setup view, with a Manage teacher link to the dedicated Settings pane. Keep endpoint, model, service and account configuration in that pane; advanced options may disclose label source, request limits, technical capability details and related diagnostics.

Retain a real review boundary: use the existing plan proposal call, then display a concise server-generated approval summary in the same logical Setup stage (a separate subview is fine). Show game, source, learning mode, teacher and data/label provenance, maximum duration, storage, requests, spending, relevant restrictions and privacy implications. Provide an expandable full plan including architecture, epochs, improvement rounds, rationale, caveats, evaluation threshold and plan hash. Surface blocking preflight reasons in plain language. The primary button must be **Approve & start training**, only for the current valid plan/hash; any change must require a fresh proposal/approval. Prevent duplicate start clicks and provide loading/error/retry feedback. Preserve explicit cloud consent and approved-frame boundaries; do not silently send data, spend money or require sign-in for offline paths.

## Optional AI Teacher settings — OllaBridge Local and dedicated OllaBridge Cloud

The Settings scope is extended **only for AutoTeach teacher configuration**. Add a dedicated Settings → AI Teacher pane (or equivalent AutoTeach-specific settings) without changing the existing Gemini/OpenAI AI Provider configuration used elsewhere. The Setup screen should show a simple teacher selector and a Manage teacher link.

Present three clearly differentiated options:

| Choice | Behavior |
| --- | --- |
| Built-in learning (default where permitted) | No external LLM, account or cloud dependency. Keep the built-in simulator planner where the selected mode requires it. |
| OllaBridge Local (optional) | Connect the user's local OllaBridge installation and select a compatible vision-capable model. |
| OllaBridge Cloud (optional) | Connect the user's OllaBridge account and use dedicated OllaBridge Cloud hosted services/models available to that account, without requiring a local LLM or local inference server. |

### Dedicated cloud service compatibility

- Reuse the existing OllaBridge Cloud device-link sign-in, account status, sign-out and account model discovery from `premium.js`. Support the existing environment-configured authentication path as appropriate. Do not invent a separate cloud API, service URL, entitlement, model list or authentication scheme.
- Discover dedicated cloud services/models actually available under the connected account; if the OllaBridge API distinguishes dedicated hosted services from other routed providers, expose the distinction and retain the exact service/model IDs. Inspect the existing gateway and supported OllaBridge API contracts before implementing; do not assume that a dedicated service selector or discovery metadata already exists. If unsupported, document the limitation and retain the verified existing cloud model route.
- Display real availability, image-input capability, account/entitlement status and cost information where returned. Unknown is not free, verified or available. Existing AutoTeach spending remains $0 and request caps remain enforced; do not enable paid services or add billing. If dedicated services require charges incompatible with current policy, disable them with a clear explanation rather than bypassing limits.
- Let users select an account-authorized vision model and explicitly test image input using a synthetic image via the existing gateway preflight. If testing uses cloud resources, obtain appropriate consent and honor request/cost limits before making the request. Distinguish declared vision support from an actual successful test. A cloud sign-in or model listing alone does not establish vision compatibility.
- Use only approved frames for authorized cloud teacher requests, with explicit per-plan cloud consent and disclosure of what is shared, destination, selected service/model, request limit and spending limit. Never silently upload gameplay frames, switch to another cloud provider, or fall back from local to cloud. Keep credentials and device keys in the existing secure sidecar storage; never expose keys in frontend state, logs or screenshots.
- Handle disconnected accounts, expired sessions, unavailable models, unsupported vision, quota/rate limits, network errors, and unavailable dedicated services. Offer retry, change teacher or explicitly choose offline; never make cloud a requirement for using AutoTeach.

### Local models and shared preferences

- Support explicit local model ID and existing configured OllaBridge local endpoint; offer model discovery only if the supported API allows it. Validate connection and image input. Example model families may include Qwen-VL, LLaVA or Gemma 3, but never hardcode availability or compatibility.
- Persist only appropriate non-secret AutoTeach teacher preferences (route, model ID, supported service ID if any); reuse them when the selected game/task permits, and clearly show the teacher used. A remembered cloud preference must not silently initiate cloud activity or reuse consent for a new plan. Cloud use requires an affirmative choice and fresh approval; incompatible modes retain their permitted teacher options. Changing route, model, service, dataset or consent invalidates stale preflight results and plan approval as applicable.
- Reuse the currently observed frontend calls: GET /premium/ollabridge/account, GET /premium/ollabridge/models, POST and GET /premium/ollabridge/signin, DELETE /premium/ollabridge/account, POST /premium/gateway/preflight, POST /premium/plan. Inspect backend contracts and tests before changes. Any missing discovery or persistence functionality should be implemented only as a minimal, scoped, allowlisted extension if necessary; preserve existing APIs, security boundaries and zero-spend policy.

### Additional acceptance criteria

- [ ] Offline/default, local vision, and optional dedicated OllaBridge Cloud are distinct choices; no forced sign-in or local server requirement for cloud.
- [ ] Cloud sign-in, model/service discovery and synthetic vision verification use actual supported APIs; dedicated service availability is verified rather than assumed.
- [ ] Unsupported, unentitled, paid or unknown-cost cloud routes are handled within the existing zero-spend policy; no hidden costs or silent fallback.
- [ ] Teacher preferences are reused safely; fresh consent and hash-bound approval remain mandatory for cloud plans.
- [ ] Test local connection/model errors, cloud sign-in/sign-out, dedicated service availability/unavailability, invalid vision input, consent rejection and offline fallback by explicit choice. Document any untested live service integration.

## Screen 3 — Train

Show a single prominent status heading and a calm progress indicator, with a readable phase timeline:
- preflight → Getting ready
- collecting → Collecting examples
- training → Learning from examples
- evaluating → Testing your AI
- improving → Improving your AI (when actually used)
- exporting → Saving your AI
- review_ready → Ready to review

Derive completion from actual job history. Use indeterminate progress if overall completion cannot be measured. Epoch progress must be labeled as phase progress, not total job completion; do not invent percent or ETA. Keep cancellation available during active jobs; report cancellation only when confirmed by the backend. Surface blocked, rejected, failed, cancelled and lost-connection states with useful next steps. Recover active jobs when re-entering the tab. Do not encourage endless retraining or use streaks/rewards.

## Screen 4 — Review

For review_ready, say **Your AI is ready to review** and explain that the current model has not changed. Only show ModelHub action when a reviewable artifact exists; do not activate models automatically. For other terminal states use truthful headings, not a generic success screen.

Render metric-appropriate results using the actual independent held-out test data. Macro F1 may be scaled to 0–100 as a learning score but is not accuracy or gameplay success rate. For success_rate use an appropriately labeled percentage and episode counts. Compare candidate against baseline and previous accepted model separately; handle missing metrics or previous model gracefully. Keep sample/episode counts, metric name, raw values, model ID, validation loss if present and test limitations available under View test details. Show actual improvement, including regressions and ties; do not imply statistical significance.

Illustrative screenshot values: candidate 0.520, baseline 0.134, previous accepted 0.520; 96 samples for candidate and baseline. Display 52/100, +38.6 points versus baseline and 0 points versus previous at displayed precision. Never hardcode these values.

Primary action: **Review AI in ModelHub** (existing navigation). Secondary: **Train another AI**. Move Restore previous AI into secondary model-management actions, require a clear confirmation of what changes, and use existing rollback behavior. Show restore only when supported and handle failures.

## Visual system and accessibility

Dark background #121217, surfaces #1E1E2E / #252535, primary purple #BB86FC, success teal #03DAC6, secondary text #B0B0C0. Use existing font or Inter with system fallback. Main headings 28–32px, normal text 15–16px, buttons 48px minimum, corners 12–16px, spacing 16–24px, content max-width around 900–1000px. Match existing theme where needed. Keep one clear primary action per screen, sufficient contrast, visible focus, native controls or correct radio-group keyboard behavior, text status in addition to color, reduced-motion support and accessible live announcements that do not repeatedly steal focus. Support narrow windows, zoom and scrolling without clipping. Avoid excessive glow. Scope status improvements to AutoTeach; do not refactor global indicators.

## Acceptance checklist for Claude Code

- [ ] The actual beginner flow is easy to understand without ML knowledge and visually matches the attached references.
- [ ] All existing catalog-supported platforms, tasks, connectors, efforts, teacher routes and dataset flows remain usable; unsupported/blocked paths cannot bypass checks.
- [ ] Offline Practice mode works without external teacher or account where supported; both optional teacher settings mockups are implemented, and the Setup view displays the actual selected route/model/service where applicable.
- [ ] Verify dedicated OllaBridge Cloud service support and local model compatibility according to the additional teacher acceptance criteria above.
- [ ] Review and explicit hash-bound approval are mandatory before starting; changed settings invalidate old approval; cloud consent remains explicit.
- [ ] Progress, cancel, reconnect and terminal states are driven by real backend state, not mock data.
- [ ] Macro F1 and success-rate results are labeled correctly; missing metrics, ties and regressions are handled.
- [ ] Candidate stays review-only; ModelHub navigation and confirmed rollback work as before.
- [ ] Keyboard navigation, focus, contrast, screen-reader labels, reduced motion and smaller desktop windows are tested.
- [ ] Existing relevant tests pass; add frontend regression tests following repository conventions. Exercise quick offline flow, blocked game, cloud consent, dataset path, API errors, duplicate start, cancellation, resumed jobs and failed/rejected results.
- [ ] Attach actual before/after screenshots of the implemented screens and list the exact tests run, including anything not tested. No fabricated test success.

Please implement on this PR branch, keep the changes focused and explain any deviation from the mockups. Do not merge automatically.
