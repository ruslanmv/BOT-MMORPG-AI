# ModelHub → "Download models" sub-tab (design)

Design only, not built yet. ModelHub gets two sub-tabs:

- **My models**: today's ModelHub, exactly as it is (active model, trained models,
  validate, set active, delete). Nothing moves or changes.
- **Download models** (new): free models made with BOT-MMORPG-AI, from Hugging Face.

Goal: a player opens ModelHub, finds a model for a free game, presses **Download**,
and can **Try it** on a screenshot in under a minute. As more games get models, this
becomes the collection.

| Browse | Details |
|---|---|
| ![Browse](01-browse.svg) | ![Details](02-details.svg) |
| **Try it** | **States** |
| ![Try it](03-try-it.svg) | ![States](04-states.svg) |

## 1. Browse

- Search box ("Search games or models…") and filter chips: **All · Driving · RPG /
  MMORPG · Racing · Installed**. Chips come from a `game_genre` field in each model
  card; unknown genres only show under All.
- Cards in a grid (3 across on desktop, 1–2 when narrow), app-store style:
  game icon, **title**, game · licence, one-line summary, 🏆 score badge, and one
  button: **Download** → progress bar "Downloading & checking… 62%" → **✓ Installed**
  + **Try it**. The whole card opens Details.
- Sorted by most downloaded. A "More games coming" card explains the rules in
  two plain lines.

## 2. Details (side panel)

Example screenshot from the model page, "What it can tell" (the model's labels as
chips), "How well it works" (bars for each fresh-data test, next to guessing), the
honest note from the card, **Get the game** (official site link only), file size and
the safety line, then **Download** and **Model page ↗**. Esc or ✕ closes it.

## 3. Try it

Choose or drop a screenshot → "The model sees **Inventory**", with a plain
confidence word (very sure / fairly sure / not sure) and a bar per label. Runs on the
PC; nothing is uploaded. **Open in My models** jumps to the model there. A note says
these models recognise screens; playing needs Run Bot with your own model.

## 4. States

Skeleton cards while loading; **No internet** (My models still works) with Try
again; **Nothing found** with Show all; **Download refused** when the safety check
fails (nothing kept); **Added to My models** confirmation that says the active model
did not change.

## Rules kept (same as the Premium store panel today)

- Only public Hugging Face models tagged `bot-mmorpg-ai`; only huggingface.co is contacted.
- Each download is pinned to one revision, hash-checked and loaded with
  `torch.load(weights_only=True)` before it is kept.
- Downloaded models are registered as **testing**; only the player's "Set Active" in
  My models activates one. No accounts, no payments, games never bundled.

## What building it needs

- UI: sub-tab bar in the ModelHub tab (`index.html`), a `modelstore.js` view reusing
  `/premium/store/search`, `/premium/store/download`, `/premium/store/installed`.
  The Premium tab's "Get ready-made models" panel can then link here.
- Backend, small: `POST /premium/store/try` (image + model id → label and
  per-label confidence; today `autoteach predict` returns labels only), and
  `game_genre` + `example` fields read from the model card.
- Tests: extend the original-buttons baseline and the click-every-button test to the
  new sub-tab; store route tests already exist.
- Accessibility: tabs with `role="tablist"`, arrow keys between tabs and cards,
  focus moves into the Details panel and back, live region for download progress.
