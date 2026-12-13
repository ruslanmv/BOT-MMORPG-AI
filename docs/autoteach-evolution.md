# AutoTeach: where it is going

Every step is an **optional, additive module**. The app keeps working without it,
and each one ships only after it is measured on free games.

## Two brains

| | Fast brain (local) | Smart brain (OllaBridge) |
|---|---|---|
| What | Small AutoTeach models (MobileNet, about 1 M parameters) | Multimodal LLMs through OllaBridge Local or Cloud |
| Good at | Seeing the game many times a second, offline, on any PC | Understanding goals, planning, explaining, unusual situations |
| Cost | Free after training | Slower; Cloud needs consent and stays at $0 unless the owner says otherwise |

The smart brain teaches and advises; the fast brain does the real-time work. We
never need an LLM call for every frame.

## Phases

| Phase | Module | What the player gets | Status |
|---|---|---|---|
| Now | **AutoTeach** | An AI for one game, trained and tested on your PC | ✅ shipped |
| 1 | **Smart Base** | New games learn faster by starting from general "eyes" per type of game | 🔬 B0 experiment + B1 code (off by default) |
| 2 | **Smart Teacher** | A vision LLM labels pictures, and the small model learns from it (distillation) | ✅ AI labels exist; to be combined with Smart Base |
| 3 | **Smart Memory** | The AI remembers the last seconds (moving things, what just happened) | planned |
| 4 | **Smart Skills** | Reusable small actions (steer, aim, level the wings) learned and tested in free games | first proof: FlightGear pilot |
| 5 | **Smart Agent** | "Find wood and collect resources": the smart brain plans, skills carry it out | research, free offline games only |

## Example: Luanti

1. **Perception (Smart Base + AutoTeach):** sees trees, ground, water, stone.
2. **Reasoning (OllaBridge):** turns "find wood" into steps.
3. **Skills (Phase 4):** walk to the tree, look at it, collect. Only in the free
   game, offline.
4. **Learning (AutoTeach):** keeps what worked; a new model replaces nothing
   until it passes the tests and the player accepts it.

## Rules that never change

- AI that plays only does so in free, open-source games, offline, in a separate
  test copy.
- Never: online play, sending input to commercial games, reading game memory,
  or bypassing anti-cheat.
- Every new model is tested on new levels before anyone sees it, and nothing is
  switched on by itself.
- Cloud help needs the player's consent; local and offline always work.

Similar ideas exist in research (general game agents, vision-language-action
models, LLM-guided lifelong learning in Minecraft-like worlds). Our angle is small
models on normal PCs, data generated from free games, and big models used as
teachers, not for every frame. Whether that works as well here has to be measured;
each phase reports its numbers, including when something doesn't help.
