# Bot game videos (development only)

Short explainer videos for our bot games: a **real replay** from the game's final test
(our frozen bot against the built-in bot) recorded from Kaggle's official replay viewer,
plus a title card, three plain captions and an end card with the real final-test score.
No voice. Nothing is uploaded.

```bash
.dev-data/sims/venv-kaggle/bin/python devtools/bot_arena/video/make_bot_video.py \
    --games connectx hungry_geese planet_wars --out .dev-data/bot-videos
```

- `record_replay.js`: opens `env.render(mode="html")` in Chromium, sets the player speed,
  restarts at step 1 and stops when the player's own step counter reaches the end.
- Replays longer than 50 s are sped up (the video says "shown N x faster").
- Each video replays the **first final-test game our bot won from seat 1**; the end card
  says it is one of the wins. `video.json` next to each video records seed, rewards,
  speed and the recorder's output.
- Not included: Lux AI 2021 (its viewer plays 1 turn a second with no speed control),
  Rock Paper Scissors (numbers only), Kore Fleets (paused), and the non-Kaggle games.
