# Try it yourself: free games + our models

We tested BOT-MMORPG-AI on two free, open-source games. Here's how to get them
and see our AI work on your own PC.

> We never share game files. Get each game from its official page.

## 1. Get a game

| Game | Like | Get it |
|---|---|---|
| 🛣️ **highway-env** | Top-down highway traffic | Type `pip install highway-env`. Official page: [github.com/Farama-Foundation/HighwayEnv](https://github.com/Farama-Foundation/HighwayEnv) |
| 🚗 **MetaDrive** | GTA driving: roads, traffic, junctions | Install [Python 3.11](https://www.python.org/downloads/), then type `pip install metadrive-simulator`. Official page: [github.com/metadriverse/metadrive](https://github.com/metadriverse/metadrive) |
| ⚔️ **Flare** | An MMORPG: hero, monsters, items, skills | Download from [flarerpg.org](https://flarerpg.org/). On Ubuntu or Debian: `sudo apt install flare-game` |

## 2. Get our models

| Model | What it does | Download |
|---|---|---|
| Highway lanes | Tells which of the 4 lanes your car is in (highway-env) | [ruslanmv/autoteach-highway-lanes](https://huggingface.co/ruslanmv/autoteach-highway-lanes) |
| Flare screens | Tells you what's on screen: walking, inventory, character, powers, quest log or pause menu | [ruslanmv/autoteach-flare-screens](https://huggingface.co/ruslanmv/autoteach-flare-screens) |
| MetaDrive traffic | Tells you if a car is close ahead | [ruslanmv/autoteach-metadrive-traffic](https://huggingface.co/ruslanmv/autoteach-metadrive-traffic) |

Download the whole model folder (the "Files" tab, or `git clone` the link).

## 3. Try it

1. Get [BOT-MMORPG-AI](https://github.com/ruslanmv/BOT-MMORPG-AI) and install it.
2. Play the game and take a screenshot.
3. Type:

```bash
python -m bot_mmorpg.plugins.ai_training.cli predict --bundle autoteach-flare-screens my_screenshot.png
```

It prints what the AI sees, for example `"label": "inventory"`. Everything runs on
your PC: no account, no internet needed.

## Our results

<img src="results/img/flare-walking.jpg" width="420" alt="Flare: a hero in a fantasy world"> <img src="results/img/metadrive-drive.jpg" width="420" alt="MetaDrive: a red car on a highway">

| Test | Score | Guessing would get |
|---|---|---|
| Flare: our trained model, on screenshots it never saw | **48 / 48** | 8 / 48 |
| Flare: the AI teacher (free OllaBridge route), before any training | **29 / 30** | 5 / 30 |
| MetaDrive: GamePilot answers about the road that matched the picture | **3 / 3** | |
| MetaDrive: the AI teacher spotting "car close ahead" | **21 / 30** | 15 / 30 |
| Flare: our model on a brand-new play session, recorded later | **90 / 90** | 15 / 90 |
| MetaDrive (version 2): our trained model, on held-out pictures from the same drives | 97.5 % | 43 % |
| MetaDrive (version 2): the same model on new maps, recorded later | **155 / 167** (version 1: 121) | 112 / 167 |
| MetaDrive (version 2): a one-minute drive on another new map ([video](videos/metadrive-demo.mp4)) | **467 / 574** (version 1: 306) | |
| highway-env: "which lane am I in?" on new drives | **300 / 300** | 107 / 300 |
| MetaDrive: a model that steers the car by itself, share of the route driven on 3 new maps | 23 % | 25 % (always straight) |

Honest notes:
- Flare's screens look very different from each other, so that test is easy. It
  shows the whole system works from start to finish.
- For MetaDrive, "close" means under 12 m and "clear" means nothing within 40 m.
  Pictures in between are skipped, because 19 m and 21 m look the same.
- MetaDrive version 1 got only 72 % on new maps and missed close cars. Version 2
  learned from 11x more pictures (light, normal and heavy traffic) and gets 93 %.
  In heavy traffic it still sometimes calls a clear road "car close"; use it for
  learning, not as something to rely on.
- Our self-driving try did not beat "always steer straight", so we didn't
  publish it. Copying steering from single pictures needs more data or a model
  that sees several frames.
- Every model is checked by AutoTeach's test: it must clearly beat guessing, or
  it's thrown away. Our first MetaDrive model failed that test (it always said
  "car close"), so we balanced the pictures and trained again.

## How we made these (for developers)

The test worlds live in `devtools/sim_games/` and are never shipped to players.
`metadrive_run.py` and `flare_run.py` record pictures with the true answer, and
`train_from_sim.py` trains with the app's own AutoTeach (same plan check, test
and gate as in the app). See `devtools/sim_games/README.md`.

## Licences

- MetaDrive: Apache-2.0, by the MetaDrive team. Our MetaDrive model: Apache-2.0.
- Flare: engine GPL-3.0, art CC-BY-SA 3.0, by the Flare team. Our Flare model:
  CC-BY-SA 3.0, because it learned from Flare's art.
- Screenshots on this page were taken by us while testing.
