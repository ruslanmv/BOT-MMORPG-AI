# Genre base models (design)

Status: **design, not built yet**. Strictly additive: nothing that exists today
changes unless a player or developer picks a base model.

![Genre base models](images/diagram-base-models.svg)

## The idea in one line

Today every game's AI starts from zero. Instead, we train a few **base models**,
one per type of game, from all our free-game recordings. A new game then starts
from the base of its genre, so it needs fewer pictures and learns things that carry
over to new levels. Every game we add makes its genre's base better.

## What a base model is

- **The same small networks as today:** MobileNetV3-Small (about 1.1 M parameters,
  fast on any PC) and, optionally, EfficientNet-simple (about 4.3 M). No new heavy
  models.
- **Only the "eyes":** the feature layers (backbone), without any game's answer
  layer. A base can't answer anything by itself; it's a starting point for training.
- **One per genre**, plus one for all games:

| Base | Trained on (free games) | Good start for |
|---|---|---|
| `autoteach-base-racing` | SuperTuxKart, MetaDrive, CarRacing, highway-env | kart and car games |
| `autoteach-base-flying` | FlightGear, LunarLander (+ PyFlyt later) | planes, drones, space |
| `autoteach-base-rpg` | Flare, NetHack, Knights Archers Zombies | RPG/MMORPG screens, menus, top-down fights |
| `autoteach-base-openworld` | Luanti, Crafter, Miniworld | block and sandbox worlds, first-person exploring |
| `autoteach-base-shooter` | ViZDoom | first-person enemies |
| `autoteach-base-all` | every game above | anything else |

Each gets one variant per network: `-mobilenet` (default) and `-efficientnet`.

## How a base is trained

1. **Pool recordings:** take the recordings of every game in the genre. Each game
   keeps its own labels.
2. **One shared backbone, one small answer layer per game** (multi-task). Each
   batch mixes the games in equal shares, so a big game doesn't drown a small one.
3. **Held-out test per game:** whole episodes are kept apart, as today.
4. **Save only the backbone** in a `base` bundle (`safetensors`/`weights_only`),
   with a manifest giving the kind (`base`), genre, network, input size, version,
   weights SHA-256, and **every game it learned from with that game's licence**.

## How a game model uses a base (the only change to AutoTeach)

- A new optional plan field, **`base_model`**: `none` (default, exactly today's
  behaviour) or a base id plus its pinned weights hash.
- **Plan hash:** the field is left out of the hash when it's `none`, so every
  existing plan keeps its hash. This is the same pattern `label_source` already uses.
- **Training:** load the base backbone (hash checked, `weights_only=True`), add a
  fresh answer layer for this game, train the answer layer for the first epochs,
  then lightly fine-tune everything.
- **Gate and fresh test: unchanged.** A model from a base must pass exactly the
  same checks as one from zero.

## Proof before a base is published: "leave one game out"

A base must make new games better. For each genre:

1. Build the base **without** one game (for example racing without SuperTuxKart).
2. Train that game twice, from zero and from the base, with the same pictures,
   effort and seeds.
3. Compare both on that game's **fresh recording**.

The base is published only if **starting from the base wins**:

- by at least +0.03 macro-F1 on the fresh test, or
- by reaching the same score with half the pictures,

and it must not lose badly on any game in its genre. The results go on its card.

## Sharing on Hugging Face

- Repos `ruslanmv/autoteach-base-<genre>-<network>`, tagged `bot-mmorpg-ai`
  and `autoteach-base`.
- **A separate approved list for bases** (`approved-bases.json` in the same
  approved-list repo). Today's app never reads it, so older versions can't mistake
  a base for a playable model. Today's `approved.json` doesn't change.
- **Licence:** a base learns from games with different licences (GPL-2.0/3.0,
  CC-BY-SA-3.0, MIT, Apache-2.0). It's unclear whether those licences carry over to
  the weights, so bases start **private (dev only)**. A base becomes public only on
  the owner's decision, with every source game and licence listed on its card.

## In the app (later, small)

The AutoTeach Setup step gets one extra choice under the AI Teacher:
**"Start from: Racing base (recommended for racing games) / Start from zero"**. The
recommendation comes from the game's genre; the player can always choose zero.

## Building it step by step

| Step | What | Changes existing behaviour? |
|---|---|---|
| B0 | Offline experiment: a racing base from MetaDrive + CarRacing + highway-env, leave SuperTuxKart out, compare on STK's 6 unseen tracks | No (scripts in `devtools/` only) |
| B1 | `base_model` plan field (hash-preserving), loading a base in the runner, tests that old plans keep their hash | No, default `none` |
| B2 | Factory: `factory.py base <genre>` builds a base and runs leave-one-out; connector tool `factory_base` | No |
| B3 | Publish bases privately to Hugging Face; `approved-bases.json`; `admin.py approve --kind base` | No |
| B4 | Setup step "Start from" choice; store section "Starting points" | No: an extra option, default zero |

## Rules that stay the same

- Free, open-source games only; commercial games never get a shared base or model.
- `allow_pickle=False`, `weights_only=True`, hash-pinned downloads.
- The gate and the fresh test are never loosened for a model from a base.
- New models stay `testing`; nothing is activated by itself.
