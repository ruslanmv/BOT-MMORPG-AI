# 📚 Game knowledge (optional)

Your game's wiki, saved on your own PC. Ask it anything, also without internet: *Where do Windwheel Asters grow?*

It uses **[WebClone](https://github.com/ruslanmv/webclone)**, a separate free program (Apache-2.0). Without WebClone the app is exactly as before:
the tab does not show.

![Settings, Game knowledge: save a wiki, then ask it (example data)](images/settings-game-knowledge.png)

## Turn it on
1. Install [uv](https://docs.astral.sh/uv/) (it also brings the newer Python that WebClone needs).
2. In a terminal: `uv tool install "git+https://github.com/ruslanmv/webclone@ultimate"`
3. Open **Settings**. After up to 20 seconds (close and open it again) there is a new tab: **📚 Game knowledge**.
4. Type your game, press **⬇ Save this wiki**, wait. Then ask.

Remove it with `uv tool uninstall webclone`. The saved wikis are in the folder `.webclone/kb` of your user folder; delete them there.

## What it is for
- **Ask the wiki.** The answers are the wiki's own words with a link. No AI makes them up.
- **💡 Help me plan my AI.** Six things every first bot needs: controls, travel, gathering, enemies, staying alive, first quests. Read them, then choose
  what to teach.
- **📜 Read the missions** shows *What the wiki says* about the goal on your screen, when the wiki of the active game is saved.

## How it fits together
| Part | Knows | Speed |
|---|---|---|
| Trained models (AutoTeach) | what is on the screen, how to move | many times a second |
| Rules (explorer, survival) | what is safe now | many times a second |
| **Game knowledge** | facts: where things grow, what an enemy is weak to | about a third of a second for a question; ask before or between actions, never in a fight |
| OllaBridge (optional) | puts facts into a plan | seconds |

The knowledge chooses **what** to do or learn. It never presses a key, never trains a model by itself and never changes a safety limit.

For bots: `Knowledge().for_bots("genshin-impact", "windwheel aster location")` in `src/bot_mmorpg/plugins/knowledge/bridge.py`. It answers nothing when the site
says its pages are not for AI (`ai-input=no`); a person can still read them in the tab.

For coding assistants: WebClone has its own MCP server, `webclone-mcp` (install with `"webclone[mcp] @ git+https://github.com/ruslanmv/webclone@ultimate"`). It is not
in our `.mcp.json`, because it is not on every PC.

## Good to know
- WebClone follows each site's `robots.txt` and its speed limits. Some wikis (Guild Wars 2, wiki.gg, Minecraft) allow about one page a second.
- Wiki text belongs to its writers. The licence is shown under the answers. Name the wiki when you share something; check the licence before
  anything commercial. **We never put wiki pages into this repository, a model or a public dataset.**
- The app runs WebClone as a program of its own, without the app's keys and tokens. A crash there cannot stop the app.
- A wiki can be wrong or old. The search looks for words, so it can miss: use the exact name from the game.
- A very big wiki may ask to slow down near the end (Genshin did, after 38,960 of about 42,800 pages). Press the button again later: it goes on.

Checked 2026-12-28 on Linux with WebClone 4046335 and the Genshin Impact wiki. Not checked on Windows yet.
Tests: `tests/test_game_knowledge.py`, `devtools/ui_checks/game_knowledge_ui.js`.
