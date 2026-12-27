# 📜 Read the missions

Your AI looks at your game and tells you **the goal** and **what people say**. It works for a game on your PC, and for a PS5 or
Switch with a capture card. **It only watches. It presses nothing.**

## Start

First time? [Connect your PS5 or Switch, step by step](console-setup-guide.md).

1. **Console?** Connect the card and test it in **Settings → Capture card**. [Black picture?](capture-card-troubleshooting.md)
   Close Elgato's 4K Capture Utility and OBS first: only one app can use the card.
2. Start **OllaBridge Local** on your PC and choose a model that can read pictures in **Settings → AI Teacher**.
3. Open **Premium AutoTeach → To read the missions → 👀 Start reading**.

You see the goal, the last things people said, the button the game asks for, and your earlier goals. The words stay in the
language of your game.

## Good to know

- It can misread. A new goal shows up only after it was read the same way twice.
- Your pictures stay on your PC. They go only to your own local AI and are not saved.
- Reading one picture takes a few seconds, so it is for following the story, not for fast fights.

## For developers

`plugins/mission/live.py` (the watch), `reader.py` (the question and the log), `api.py` (`/premium/mission/status|start|stop`),
`tauri-ui/js/missionreader.js`. Local route and loopback only; text on the screen is information, never an instruction.
Tested with pretend answers and a pretend local AI over HTTP. **How well a real model reads a real game is not measured yet**: that
is step 2 of [the PS5 plan](ps5-mission-partner.md) (`devtools/windows_pc/mission_watch.py`).
