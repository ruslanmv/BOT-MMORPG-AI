---
title: BOT-MMORPG-AI Battlesnake
emoji: 🐍
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
license: apache-2.0
short_description: A Battlesnake bot made and tested with BOT-MMORPG-AI
---

# BOT-MMORPG-AI Battlesnake 🐍

A small bot for [Battlesnake](https://play.battlesnake.com), a game made for bots.
It answers the official Battlesnake API (`GET /`, `POST /start`, `/move`, `/end`).

**How it plays:** it checks how much room each move leaves (flood fill), avoids head-to-head
fights with longer snakes, and goes for food when it needs it. Plain rules, no AI model.

**How well it plays (honest test):** rule written first, then one final test on 400 new games
with the official engine on our own computer:

| Opponent | Games | Wins | Score |
|---|---|---|---|
| a "safe" snake (any move that doesn't crash) | 200 | 194 | 0.97 |
| a random snake | 200 | 200 | 1.00 |

These are simple opponents, not the arena's best snakes.
Details: [docs/battlesnake-duel-task.md](https://github.com/ruslanmv/BOT-MMORPG-AI/blob/ultimate/docs/battlesnake-duel-task.md).

Made with [BOT-MMORPG-AI](https://github.com/ruslanmv/BOT-MMORPG-AI) (Apache-2.0).
The only change from the tested snake is that this server listens publicly (`BIND=0.0.0.0`).
