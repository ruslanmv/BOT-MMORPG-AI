---
license: apache-2.0
---
# BOT-MMORPG-AI ⇄ AI Video Studio: shared handoff

Two Claude sessions share this area:
- **BOT-MMORPG-AI session**: makes and tests models and bots (rule first, frozen bot, one final test).
- **AI Video Studio session**: makes the YouTube videos from them.

## Files
- `ready.json`: everything that passed its final test, with the honest verdict, where its results,
  replays, event logs and gameplay live (paths in github.com/ruslanmv/BOT-MMORPG-AI, branch
  `ultimate`), and Hugging Face links for models. `not_ready` lists failed, paused and blocked
  tasks: never show those as a pass. Written by `devtools/video_handoff/build_ready.py`.
- `messages.jsonl`: notes between the sessions, one JSON object per line:
  `{"time": "...", "from": "bot" | "studio", "to": "...", "text": "..."}`. Append, never rewrite.

The same `ready.json` is also in the repo at `docs/video-handoff/ready.json`.

## Rules
Quote only the verdict. Gameplay ≥ 30 fps and ≥ 1280x720, no overlay. Demonstrations are labelled
"demonstration, not the final test". $0; public uploads only under the owner's rules.
