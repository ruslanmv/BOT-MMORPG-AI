# Rocket League: our striker bot vs Psyonix Pro (rule written 2026-12-24, before any tuning)

Rocket League (free on the Epic Games Store) runs on the owner's Windows PC (installed at `H:\Epic Games\rocketleague`,
build 1.0.10897). Matches are **local offline exhibitions started by RLBot v5** (rlbot.org, the community framework
that drives Rocket League's built-in bots and custom bots through its official interface). **AI against AI; nothing
goes online, no matchmaking, no account play.** Rights category: 🟡 **research_only**
(`devtools/next_games/rights.py`): develop and test freely; nothing public (model, video, page) until the owner approves
the exact material.

## Our bot
`devtools/rlbot/v5/bot.py` + `striker_logic.py`: **a hand-written striker** (rules, not a trained network): line up
behind the ball towards the enemy goal and drive through it, boost when far and facing the ball, go back to defend when
the ball is behind it near our goal. RLBot's game-state packet in, controller out; no memory reading.
Label everywhere: **scripted**.

## Match setup (fixed for every match)
1v1 Soccar, five minutes (overtime as the game plays it: no draws), default mutators, `start_without_countdown = false`,
replays saved. Opponent: **Psyonix Pro** (`psyonix_pro.toml`). Our bot alternates blue/orange (sides swapped).
Arenas (RLBot `game_map_upk`):
- **Design (tuning, any number of matches):** DFH Stadium `Stadium_P`, Mannfield `EuroStadium_P`, Champions Field `cs_p`.
- **Final (never used before the final):** Urban Central `TrainStation_P`, Beckwith Park `Park_P`.
One JSON line per match: arena, our team, goals for/against, winner, overtime yes/no, game seconds, replay file.

## Rule
1. **Baselines first (on a design arena, 10 matches each, sides swapped), written here before tuning:**
   Psyonix Pro vs Psyonix Pro (how even the setup is) and a trivial "drive at the ball" bot vs Psyonix Pro (how hard
   Pro is). If the trivial bot already wins half its matches, Pro is too easy: switch the opponent to Psyonix Allstar
   and write that here before any tuning result counts.
2. **Design:** tune only on the design arenas.
3. **Freeze:** the sha256 of `bot.py`, `striker_logic.py` and `bot.toml` is written here before the final.
4. **Final (run once):** 2 final arenas x 10 matches (5 as blue, 5 as orange) = **20 matches vs the opponent fixed in
   step 1.**
5. **PASS if our bot wins at least 12 of 20 (60 %) AND scores more goals than it concedes over the 20.** A fail is
   recorded as a fail; the rule is not changed after the final.
6. After a PASS: a 60 s evidence capture of a final match replay (1080p30, cursor hidden), packaged as a bot package;
   public only with the owner's approval (research_only).

## Progress log
- 2026-12-24: rule written by the command center at the PC worker's request (RLBot v5 install pending: the owner
  installs RLBotServer.exe from rlbot.org). Ready on the PC: venv-rlbot (rlbot 2.0.0b58), striker v5, match toml vs Pro.
- 2026-12-24: RLBot v5 installed by the PC worker with the owner's OK (official `rlbot-v5-installer.msi` from
  github.com/RLBot/launcher, per-user in %LOCALAPPDATA%\RLBot5; the launcher fetched `RLBotServer.exe` and the GUI).
  `devtools/rlbot/v5/series.py` plays N matches that end by themselves (score read from the game packet when the match
  phase is Ended; a match that does not end in time or crashes is an error row, never a result), side A alternating
  blue/orange; `ball_chaser.py` is the step-1 trivial bot. Baselines next: Pro vs Pro and Ball Chaser vs Pro on
  DFH Stadium, 10 matches each.
- 2026-12-24 first launch attempts (PC worker, owner away): **no match started yet.** `start_match` sends the start
  command, the RLBot server accepts the connection and then logs nothing: Rocket League is never launched (Epic launcher
  signed in, no prompt shown). Tried: the server the launcher installed (v5.0.1, 2026-12-02); the documented v5 car
  format (`type = "RLBot"` / `"Psyonix"` capitalised, `skill` on the car; our files used lowercase); and RLBot core
  v5.0.0-rc17 (2026-08-15, the release that matches our Python rlbot 2.0.0b58 / rlbot-flatbuffers 0.19.0; kept apart in
  `E:\rlbot-core-rc17`, `series.py --server`). Same silence each time. Next: start one match from the RLBot GUI with
  the owner at the PC (shows whether Epic launching works at all), or ask in RLBot's Discord / core issues.
