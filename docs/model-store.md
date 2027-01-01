# Model Store: Official and Community models

Open **ModelHub → Download models** in the app to find free models for free games,
download them and try them on a screenshot.

New games appear here without a new app version: the app reads an online list
([how it works](online-store-design.md)). **My games** shows what is on your PC.

![The online game store](images/model-store/online-store.jpg)

| Browse | Details |
|---|---|
| ![Browse](images/model-store/mh-1-browse.jpg) | ![Details](images/model-store/mh-2-details.jpg) |
| **Try it** | **Community model: confirm first** |
| ![Try it](images/model-store/mh-3-try.jpg) | ![Community](images/model-store/mh-4-community-confirm.jpg) |

Players can also get each game from its official site, download a model and test it
on their own screenshots: everything runs on their PC.

## ✓ Official

Made or reviewed by the BOT-MMORPG-AI team, tested on new data, and on the team's
approved list. The app shows **✓ Official** only when the file you download is the
exact file that was approved (same fingerprint). Only the admin publishes Official
models and changes the list.

## Community

Shared by players on their own Hugging Face accounts. You can find and install them,
but first the app asks you to confirm: *not approved or signed by BOT-MMORPG-AI, you
install it at your own risk, BOT-MMORPG-AI is not responsible for it.* The app still
checks every file and loads it safely, and every download starts as "testing".

## Share your model (players)

1. Train it with BOT-MMORPG-AI (Premium · AutoTeach). Only free games you are allowed
   to use; never online games.
2. Upload the model folder (`model.pth`, `student_manifest.json`, a `README.md`,
   optionally `example.jpg`) to **your own** Hugging Face account, in a model repo whose
   name starts with **`autoteach-`**, with the tag **`bot-mmorpg-ai`**. It now appears
   in the app as Community.
3. Want it to become Official? Open a **pull request** on
   [`ruslanmv/bot-mmorpg-ai-approved`](https://huggingface.co/datasets/ruslanmv/bot-mmorpg-ai-approved)
   that adds your repo id to `approved.json`, and say which game and how you tested it.

The admin reviews it and, if accepted, runs the approve tool. That tool downloads your
model, runs the app's own safety check and records the fingerprint itself; nothing in a
submission is trusted as written.

## Model card fields the store reads

```yaml
title: "Flare screens"            # card title
game_name: "Flare"                # the game
game_genre: rpg                   # driving, racing, rpg, mmorpg, shooter, strategy, sports, puzzle, other
summary: "Knows which screen is open"
score: "90/90 on a new play session"
license: cc-by-sa-3.0
tags: [bot-mmorpg-ai, autoteach]
```

## Admin

`devtools/model_store/admin.py` (never shipped): `publish`, `approve`, `unapprove`,
`list`. See the top of that file.


## 🧪 Test worlds vs. recommended models

Some models are made on simple free games we use to tune and test the AI (CarRacing,
Crafter, ViZDoom, LunarLander and others). They work, but they are made for
developers, not for playing. The admin marks them **dev** on the approved list:

- They are **visible** under the **🧪 Test worlds** filter, with a "Test world" badge.
- They are **never among the recommended models** (All, Official, Driving, RPG…).

Only models for good, modern free games are marked **public**. Models for commercial
games (GTA, Genshin Impact, …) are never shared: you can train those yourself, on your
own PC, with the same AutoTeach pipeline.

**New games from 2027 on:** only good-looking (premium) games are added to the app. Simple-looking games go
online only: do not approve them and leave the tag `bot-mmorpg-ai` off their model card. Games that are in the
app today stay.

Admin: `admin.py approve REPO --audience dev|public` (default dev), or change it later
with `admin.py audience REPO dev|public`.

Which AI suits which game: see [which-model.md](which-model.md).

**Recommended now (public):** SuperTuxKart (kart close ahead) and FlightGear (banking),
both made for good-looking free games and approved by the owner on 2026-12-12.

## Evidence video (required)

Every published model ships with `evidence.mp4` in its repo: 30-60 seconds of the model
answering on a recording it never trained on, with the score counter checked against the
game's own truth. The factory makes it automatically when a model passes the gate and the
fresh test; `admin.py publish --video` requires it. All videos are also collected in the
dataset `ruslanmv/bot-mmorpg-ai-videos`.

## How our game AIs are made (technology guide)
Every technology we use to make, test and film game AIs (watchers, players, scripted bots, the honest-test protocol and
the video pipeline), written so a player can train and run models for other games the same way:
[AI Video Studio: GAME_AI_TECHNOLOGY_GUIDE.md](https://github.com/ruslanmv/ai-video-studio/blob/ultimate/docs/GAME_AI_TECHNOLOGY_GUIDE.md).
In this app: "watch" models come from Premium AutoTeach; playing AIs for CarRacing from ModelHub → 🎮 Teach it to play
(`docs/teach-to-play.md`).
