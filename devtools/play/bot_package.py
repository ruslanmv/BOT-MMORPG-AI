"""Play packages for our scripted bots (tier A of docs/runnable-100-plan.md; owner 2026-12-23: "bots count").

A bot package has no weights: it ships the frozen bot code (``bot.zip``), its sha256, the final-test results and a
play manifest (play-package.v1, controller kind ``scripted``, ``package: "bot"``). Numbers are counted here from the
saved final-test files (one game per line with ``a_won``), never typed by hand, and the package is refused when the
bot file no longer matches the hash frozen before its final test or the counted result breaks its pre-declared rule.

    python3 devtools/play/bot_package.py list
    python3 devtools/play/bot_package.py build connectx --out .dev-data/play/bots
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from package import build_package, validate_manifest  # noqa: E402,F401

KAGGLE_ENGINE = "https://github.com/Kaggle/kaggle-environments"
KAGGLE_NEEDS = {"python": "3.11", "pip": ["kaggle-environments==1.33.3"]}

RPS_OPPONENTS = (
    "statistical",
    "counter_reactionary",
    "reactionary",
    "copy_opponent",
    "rock",
    "paper",
    "scissors",
)

# id -> how to package it. "rule": {opponent: minimum share of games won}, copied from the task doc's pass rule.
BOTS = {
    "connectx": {
        "repo": "autoteach-connectx-bot",
        "title": "ConnectX (Connect Four): the bot plays to win",
        "game": "ConnectX (Kaggle's Connect Four engine, kaggle-environments, Apache-2.0)",
        "game_id": "connectx",
        "genre": "puzzle",
        "site": KAGGLE_ENGINE,
        "files": ["devtools/connectx/bots.py", "devtools/connectx/duel.py"],
        "frozen": "f3a0cdc652cfda96",
        "doc": "docs/connectx-task.md",
        "finals": {"negamax": "docs/connectx-results/final-negamax.jsonl",
                   "random": "docs/connectx-results/final-random.jsonl"},
        "rule": {"negamax": 0.80, "random": 0.95},
        "rule_text": "wins >= 80% vs Kaggle's negamax and >= 95% vs random over 100 new games each (seeds 3001-3050, sides swapped)",
        "how": "Looks ahead as many moves as it can in 0.8 s (alpha-beta search); always takes a win and blocks four in a row.",
        "rerun": "python devtools/connectx/duel.py --a searcher --b negamax --seeds 3001-3050 --out final-negamax.jsonl",
        "video": {"kind": "kaggle", "game": "connectx", "opponent": "negamax"},
    },
    "hungry-geese": {
        "repo": "autoteach-hungry-geese-bot",
        "title": "Hungry Geese: the goose that stays alive",
        "game": "Hungry Geese (Kaggle, kaggle-environments, Apache-2.0)",
        "game_id": "hungry_geese",
        "genre": "puzzle",
        "site": KAGGLE_ENGINE,
        "files": ["devtools/geese/bots.py", "devtools/geese/duel.py"],
        "frozen": "4bbf64c3cf5cac32",
        "doc": "docs/hungry-geese-task.md",
        "finals": {"greedy": "docs/hungry-geese-results/final-greedy.jsonl",
                   "random": "docs/hungry-geese-results/final-random.jsonl"},
        "rule": {"greedy": 0.50, "random": 0.90},
        "rule_text": "finishes first in >= 50% of 200 new games vs 3 greedy geese (one seat alone would win 25%) and >= 90% vs 3 random geese (seeds 4001-4050, our goose in each seat)",
        "how": "Keeps lots of open space (flood fill), stays away from other heads and stays short on purpose.",
        "rerun": "python devtools/geese/duel.py --b greedy --seeds 4001-4050 --out final-greedy.jsonl",
        "video": {"kind": "speedup", "src": "docs/hungry-geese-results/gameplay/hungry_geese-final-seed4003-clean.mp4"},
    },
    "planet-wars": {
        "repo": "autoteach-planet-wars-bot",
        "title": "Planet Wars: the bot conquers the galaxy",
        "game": "Planet Wars (Google AI Challenge game, kaggle-environments, Apache-2.0)",
        "game_id": "planet_wars",
        "genre": "strategy",
        "site": KAGGLE_ENGINE,
        "files": ["devtools/planetwars/bots.py", "devtools/planetwars/duel.py"],
        "frozen": "a8dcc35e709010aa",
        "doc": "docs/planet-wars-task.md",
        "finals": {"nearest_enemy": "docs/planet-wars-results/final-nearest_enemy.jsonl",
                   "random": "docs/planet-wars-results/final-random.jsonl"},
        "rule": {"nearest_enemy": 0.90, "random": 0.95},
        "rule_text": "wins >= 90% vs Kaggle's nearest-enemy bot and >= 95% vs random over 100 new games each (seeds 6001-6050, sides swapped)",
        "how": "Every planet keeps enough ships to survive attacks already on the way; spare ships take the planets that grow fastest for the fewest ships.",
        "rerun": "python devtools/planetwars/duel.py --a planner --b nearest_enemy --seeds 6001-6050 --out final-nearest_enemy.jsonl",
        "video": {"kind": "kaggle", "game": "planet_wars", "opponent": "nearest_enemy"},
    },
    "lux-ai-2021": {
        "repo": "autoteach-lux-ai-2021-bot",
        "title": "Lux AI 2021: the bot builds cities that survive the night",
        "game": "Lux AI Season 1 (2021, Kaggle, kaggle-environments, Apache-2.0)",
        "game_id": "lux_ai_2021",
        "genre": "strategy",
        "site": KAGGLE_ENGINE,
        "files": ["devtools/lux2021/bots.py", "devtools/lux2021/duel.py"],
        "frozen": "59d0cc7450bcc737",
        "doc": "docs/lux-ai-2021-task.md",
        "finals": {"simple_agent": "docs/lux-ai-2021-results/final-simple_agent.jsonl",
                   "random_agent": "docs/lux-ai-2021-results/final-random_agent.jsonl"},
        "rule": {"simple_agent": 0.90, "random_agent": 0.95},
        "rule_text": "wins >= 90% vs Kaggle's simple_agent and >= 95% vs random over 80 new games each (seeds 7001-7040, sides swapped)",
        "how": "Workers mine and build next to the city; it never grows a city that cannot last the night and keeps fuel for two nights.",
        "rerun": "python devtools/lux2021/duel.py --a builder --b simple_agent --seeds 7001-7040 --out final-simple_agent.jsonl",
        "video": {"kind": "kaggle_long", "game": "lux_ai_2021", "opponent": "simple_agent"},
    },
    "rps": {
        "repo": "autoteach-rps-bot",
        "title": "Rock Paper Scissors: the bot that finds patterns",
        "game": "Rock Paper Scissors (Kaggle, kaggle-environments, Apache-2.0)",
        "game_id": "rps",
        "genre": "puzzle",
        "site": KAGGLE_ENGINE,
        "files": ["devtools/rps/bots.py", "devtools/rps/duel.py"],
        "frozen": "d62baac2d06a6f70",
        "doc": "docs/rps-task.md",
        # one file holds every opponent (field "b"); counted per opponent
        "finals": {o: "docs/rps-results/final.jsonl" for o in RPS_OPPONENTS},
        "rule": {o: 0.90 for o in RPS_OPPONENTS},
        "rule_text": "wins >= 90% against every one of Kaggle's 7 built-in opponents (seeds 5001-5010, sides swapped)",
        "how": "Runs several predictors of the opponent's next move and plays the counter to the one that has been right most often lately.",
        "rerun": "python devtools/rps/duel.py --a finder --seeds 5001-5010 --out final.jsonl",
        "video": {"kind": "prebuilt", "tool": "devtools/play/rps_video.py --games statistical:5001 counter_reactionary:5001"},
    },
    "starcraft2": {
        "repo": "autoteach-starcraft2-bot",
        "title": "StarCraft II: Skyfleet, the bot that wins with an air fleet",
        "game": "StarCraft II (Blizzard; free Starter Edition; bots through Blizzard's official AI API, python-sc2)",
        "game_id": "starcraft2",
        "genre": "strategy",
        "site": "https://starcraft2.blizzard.com/",
        "files": ["devtools/sc2/bots.py", "devtools/sc2/duel.py"],
        "frozen": "fac31bd16ee1e56e",
        "doc": "docs/starcraft2-task.md",
        "opponent_key": "difficulty",
        "finals": {"Hard": "docs/starcraft2-results/final.jsonl", "Medium": "docs/starcraft2-results/final.jsonl"},
        "rule": {"Hard": 0.70, "Medium": 0.95},
        "rule_text": "wins >= 95% vs Blizzard's Medium AI and >= 70% vs Hard on 4 new maps x 3 races x 2 games (round 1)",
        "how": "A Protoss strategy bot: defends its base, builds a fleet of void rays and attacks when the fleet is ready.",
        "rerun": "SC2PATH=... python devtools/sc2/duel.py --maps EphemeronLE,WorldofSleepersLE,DiscoBloodbathLE,WintersGateLE --difficulty Hard --repeats 2 --out final-hard.jsonl",
        "video": {"kind": "pc_live", "tool": "devtools/windows_pc/sc2_live.py (on the owner's PC)"},
        "rights": "official_ai_license",
        "requirements": {"python": "3.11", "pip": ["burnysc2"], "game": "StarCraft II (Battle.net, free Starter Edition) + Blizzard's ladder map packs"},
        "needs_note": "the StarCraft II game, Blizzard's map packs and `pip install burnysc2`",
    },
    "battlesnake": {
        "repo": "autoteach-battlesnake-bot",
        "title": "Battlesnake: the snake that keeps room to move",
        "game": "Battlesnake (official rules engine, AGPL-3.0; play.battlesnake.com)",
        "game_id": "battlesnake",
        "genre": "puzzle",
        "site": "https://play.battlesnake.com/",
        "files": ["devtools/battlesnake/snakes.py", "devtools/battlesnake/duel.py"],
        # the final test ran snakes.py at 0bbbc4a; today's file only adds the BIND address for hosting (moves identical)
        "git_rev": {"devtools/battlesnake/snakes.py": "0bbbc4a"},
        "frozen": "8fc0af75e33ed4d5",
        "doc": "docs/battlesnake-duel-task.md",
        "opponent_key": "opponent",
        "finals": {"safe": "docs/battlesnake-results/bs-final-safe.jsonl",
                   "random": "docs/battlesnake-results/bs-final-random.jsonl"},
        "rule": {"safe": 0.70, "random": 0.90},
        "rule_text": "score >= 0.70 vs the 'safe' snake and >= 0.90 vs random over 200 new games each (seeds 10001-10200; win 1, draw 0.5)",
        "how": "Counts how much room each move leaves (flood fill), never risks a head-to-head with a longer snake, and goes for food when it is safe.",
        "rerun": "python devtools/battlesnake/duel.py --engine $BATTLESNAKE_ENGINE --seeds 10001-10200 --opponent safe --out bs-final-safe.jsonl",
        "video": {"kind": "studio_capture", "src": "handoff dataset bot-captures/battlesnake/battlesnake-final-10003.mp4"},
        "requirements": {"python": "3.11", "pip": [], "engine": "the official Battlesnake rules CLI (Go): go install github.com/BattlesnakeOfficial/rules/cli/battlesnake@latest"},
        "needs_note": "the official Battlesnake rules engine (`go install github.com/BattlesnakeOfficial/rules/cli/battlesnake@latest`)",
    },
    "lux-ai-s3": {
        "repo": "autoteach-lux-ai-s3-bot",
        "title": "Lux AI Season 3: the planner that finds the scoring tiles",
        "game": "Lux AI Season 3 (NeurIPS 2024 / Kaggle, official luxai-s3 engine, Apache-2.0)",
        "game_id": "lux_ai_s3",
        "genre": "strategy",
        "site": "https://github.com/Lux-AI-Challenge/Lux-Design-S3",
        "files": ["devtools/lux/bots.py", "devtools/lux/duel.py", "devtools/lux/lux_video.py"],
        "frozen": "c22e90fb533a00de",
        "doc": "docs/luxai-s3-task.md",
        "opponent_key": "b",
        "finals": {"seeker": "docs/luxai-results/lux-final-seeker.jsonl",
                   "random": "docs/luxai-results/lux-final-random.jsonl"},
        "rule": {"seeker": 0.70, "random": 0.95},
        "rule_text": "wins >= 70% vs the starter-kit style 'seeker' and >= 95% vs random over 100 new games each (seeds 5001-5050, sides swapped)",
        "how": "Remembers relics and their mirror images, works out which tiles score from the point changes, parks one unit per scoring tile and sends the rest to explore.",
        "rerun": "python devtools/lux/duel.py --a planner --b seeker --seeds 5001-5050 --out lux-final-seeker.jsonl",
        "video": {"kind": "engine_replay", "tool": "devtools/lux/lux_video.py (replays a logged final game, films only if the result matches)"},
        "rights": "distribution_eligible",
        "requirements": {"python": "3.11", "pip": ["luxai-s3", "pygame"], "engine": "pip install luxai-s3 (JAX, CPU is fine)"},
        "needs_note": "`pip install luxai-s3` (the official engine; CPU is fine)",
    },
    "0ad": {
        "repo": "autoteach-0ad-bot",
        "title": "0 A.D.: Focus & Retreat, the army rule that pulls hurt soldiers back",
        "game": "0 A.D. Alpha 26 (Wildfire Games, free and open source; RL interface)",
        "game_id": "0ad",
        "genre": "strategy",
        "site": "https://play0ad.com/",
        "files": ["devtools/sim_games/zad_fight.py", "devtools/windows_pc/zad_replay.py", "devtools/windows_pc/zad_windows.py"],
        "frozen": "71ba50906d4bb466",
        "doc": "docs/0ad-feasibility.md",
        "finals": {"all": "docs/0ad-results/final-focus-retreat.jsonl"},
        "compare": {"key": "policy", "ours": "focus_retreat", "baselines": ["focus", "idle"], "metric": "exchange",
                    "metric_label": "exchange (enemies killed minus ours lost)", "wins_vs": "focus"},
        "rule": {},
        "rule_text": "on 10 new fights (seeds 101-110, 6 vs 6 plus random extras), focus_retreat has a higher mean exchange than both baselines (focus, idle) AND wins at least as many fights as focus",
        "how": "Every 2 s: attack the weakest enemy close to our army (walk closer if it is out of sight) and pull soldiers under 30% health back behind the line.",
        "rerun": "python devtools/sim_games/zad_fight.py --client <A26 rlclient> --seeds 101-110 --policies focus_retreat,focus,idle --variety --enemy-policy stalled --steps 1500",
        "video": {"kind": "pc_replay", "tool": "devtools/windows_pc/zad_replay.py (the logged fight seed 103, replayed with graphics)"},
        "rights": "distribution_eligible",
        "limit": "it passed narrowly: it wins 2 of 10 fights and on average still loses slightly more soldiers than it kills (-0.7) against the scripted enemy. A starting point, not a strong 0 A.D. player.",
        "requirements": {"python": "3.11", "pip": ["zero_ad (A26 rlclient)"], "game": "0 A.D. Alpha 26 from play0ad.com"},
        "needs_note": "0 A.D. Alpha 26 and its `zero_ad` RL client (source/tools/rlclient/python)",
    },
    "screeps": {
        "repo": "autoteach-screeps-bot",
        "title": "Screeps: the planner colony that grows its room faster",
        "game": "Screeps (open-source server engine, screeps-server-mockup, local private server)",
        "game_id": "screeps",
        "genre": "strategy",
        "site": "https://screeps.com/",
        "files": ["devtools/screeps/bots/planner.js", "devtools/screeps/bots/naive.js", "devtools/screeps/bench.js",
                  "devtools/screeps/replay.js", "devtools/screeps/render_replay.py"],
        "frozen": "8efc715cab49845e",
        "doc": "docs/screeps-economy-task.md",
        "finals": {"naive": "docs/screeps-results/screeps-3k-final.jsonl"},
        "score_rows": {"ours": "planner", "vs": "naive", "min_ratio": 1.2},
        "rule": {"naive": 0.80},
        "rule_text": "on 10 new rooms (seeds 3001-3010, 3,000 ticks each) the planner beats the naive bot in >= 8 rooms AND its mean controller points are >= 1.2x naive's",
        "how": "Builds the right workers in the right order (harvest, carry, upgrade), places extensions and roads near the spawn, and keeps the controller upgrading without stalls.",
        "rerun": "cd devtools/screeps && npm ci && node bench.js --seeds 3001-3010 --ticks 3000 --out screeps-3k-final.jsonl",
        "video": {"kind": "engine_replay", "tool": "devtools/screeps/replay.js + render_replay.py (a final room replayed, filmed only if its scores match the log)"},
        "rights": "distribution_eligible",
        "limit": "the rival is a simple naive bot of ours, in a sealed room with no enemies; this is colony growth, not combat. Nothing was entered on the official (paid) Screeps world.",
        "requirements": {"node": "18+", "npm": ["screeps-server-mockup"], "engine": "the open-source Screeps server engine through screeps-server-mockup (npm)"},
        "needs_note": "Node.js 18+ and `npm ci` in devtools/screeps (installs the open-source screeps-server-mockup)",
    },
    "neural-mmo": {
        "repo": "autoteach-neural-mmo-bot",
        "title": "Neural MMO 2.0: the survivor bot that lives longest",
        "game": "Neural MMO 2.0 (MIT, open-source massively multi-agent world; our own local world)",
        "game_id": "neural_mmo",
        "genre": "survival",
        "site": "https://neuralmmo.github.io/",
        "files": ["devtools/nmmo/bots.py", "devtools/nmmo/arena.py", "devtools/nmmo/nmmo_video.py"],
        "frozen": "88a11b4229bf3cf0",
        "doc": "docs/neural-mmo-task.md",
        "finals": {"forager": "docs/neural-mmo-results/final-forager.jsonl",
                   "random": "docs/neural-mmo-results/final-random.jsonl"},
        "rule": {"forager": 0.75, "random": 0.0},
        "min_ratio": {"forager": 1.25, "random": 2.0},
        "rule_text": "half of the 128 players run our survivor, half the other bot (sides swapped per seed, seeds 501-520): >= 75% of games won AND >= 1.25x the mean life vs the forager; >= 2x the mean life vs random",
        "how": "Keeps food and water up (walks to the nearest water and food tiles in time), avoids fights it cannot win and rests to heal.",
        "rerun": "python devtools/nmmo/arena.py --a survivor --b forager --seeds 501-520 --out final-forager.jsonl",
        "video": {"kind": "engine_replay", "tool": "devtools/nmmo/nmmo_video.py (replays a logged final game, films only if both mean lives match)"},
        "rights": "distribution_eligible",
        "limit": "the rivals are simple bots of ours (forager, random) on our own local world; no online play.",
        "requirements": {"python": "3.10", "pip": ["nmmo"], "engine": "pip install nmmo (Neural MMO 2.0, CPU is fine)"},
        "needs_note": "`pip install nmmo` (Neural MMO 2.0; CPU is fine)",
    },
    "openttd": {
        "repo": "autoteach-openttd-bot",
        "title": "OpenTTD: the bus company AI that makes money",
        "game": "OpenTTD 13.4 (GPL-2.0, free OpenGFX graphics; the official NoAI script interface)",
        "game_id": "openttd",
        "genre": "strategy",
        "site": "https://www.openttd.org/",
        "files": ["devtools/sim_games/ottd_ai/BotRoute/main.nut", "devtools/sim_games/ottd_ai/BotRoute/info.nut",
                  "devtools/sim_games/ottd_route.py"],
        "frozen": "85b32e3633251895",
        "doc": "docs/g09-openttd-route.md",
        "finals": {"all": "docs/g09-results/final-2000-2009.json"},
        "compare": {"key": "controller", "ours": "planner", "baselines": ["random", "idle"], "metric": "cash",
                    "metric_label": "cash after 3 years", "min_beats": {"idle": 8}},
        "rule": {},
        "rule_text": "on 10 new maps (seeds 2000-2009, 3 game years, at most 5 buses), planner ends with more cash than idle on >= 8 maps AND its mean cash is higher than random's",
        "how": "An in-game AI script: picks the town pair (20-70 tiles apart) with the biggest smaller town, builds the road (A*), two bus stops and a depot, and runs up to 5 buses.",
        "rerun": "python3 devtools/sim_games/ottd_route.py --seeds 2000-2009 --controllers planner,random,idle --out final.json",
        "video": {"kind": "game_capture", "tool": "OpenTTD with graphics (Xvfb + ffmpeg), the same seed and frozen script; deterministic"},
        "rights": "distribution_eligible",
        "limit": "a scripted bus planner through the game's own AI interface; one map of 10 lost money (a long hilly road ate the cash); no competitors.",
        "requirements": {"game": "OpenTTD 13.4 + OpenGFX (free; apt install openttd, or openttd.org)", "pip": []},
        "needs_note": "OpenTTD 13 with the free OpenGFX graphics (`apt install openttd`, or openttd.org)",
    },
    "mindustry": {
        "repo": "autoteach-mindustry-bot",
        "title": "Mindustry: the builder bot that holds off waves",
        "game": "Mindustry (free, open source, GPL-3.0; the official server's own script console)",
        "game_id": "mindustry",
        "genre": "strategy",
        "site": "https://mindustrygame.github.io/",
        "files": ["devtools/mindustry/bots/miner.js", "devtools/mindustry/bots/random.js", "devtools/mindustry/run_game.py",
                  "devtools/mindustry/final.sh", "devtools/mindustry/frozen-v11.sha256"],
        "frozen": "44ebbcd00388360d",
        "doc": "docs/mindustry-task.md",
        "finals": {"all": "docs/mindustry-results/final-v11-scores.jsonl"},
        "compare": {"key": "policy", "ours": "miner", "baselines": ["random", "idle"], "metric": "wave",
                    "metric_label": "wave reached", "min_beats": {"random": 8, "idle": 8}, "min_mean_ratio": {"random": 1.5}},
        "rule": {},
        "rule_text": "10 games on 5 new maps, a wave every minute, 20 minutes at most: our bot reaches a later wave than idle and than random in >= 8 of 10 games, and its mean wave is >= 1.5x random's",
        "how": "Plays through one small builder unit, like a player at the start: it digs copper, lays belts, builds turrets and carries ammo to the empty ones.",
        "rerun": "bash devtools/mindustry/final.sh",
        "video": {"kind": "studio_capture", "tool": "ai-video-studio tools/mindustry/film.py: a new game of the frozen bot in the official desktop game"},
        "evidence_note": "our frozen bot on the final map Maze, filmed in the official game after the test (a demonstration, not an extra test result)",
        "rights": "distribution_eligible",
        "limit": "random is a weak opponent. Our bot held the whole 20 minutes on one of the five maps; on the other four its core fell. It only uses copper and the smallest turret, and it reads the game's data, not the picture.",
        "requirements": {"game": "Mindustry v8 build 160.9 server (free, github.com/Anuken/Mindustry/releases) and Java 21", "pip": []},
        "needs_note": "the free Mindustry server v160.9 and Java 21",
    },
    "gfootball": {
        "repo": "autoteach-gfootball-bot",
        "title": "Google Research Football: Striker, the player that runs at goal and shoots",
        "game": "Google Research Football 2.10.2 (Google Research, Apache-2.0; full 11 vs 11 match against the built-in AI)",
        "game_id": "google-research-football",
        "genre": "sports",
        "site": "https://github.com/google-research/football",
        "files": ["devtools/gfootball/agent_v6.py", "devtools/gfootball/agent.py", "devtools/gfootball/duel.py"],
        "frozen": "69dda4785b9fa9a9",
        "doc": "docs/gfootball-task.md",
        "finals": {"easy": "docs/gfootball-results/final-easy.jsonl",
                   "medium": "docs/gfootball-results/final-medium.jsonl"},
        "opponent_key": "level",
        "rule": {"easy": 0.70},
        "min_goal_diff": {"medium": 1},
        "rule_text": "wins >= 14 of 20 new matches against the built-in AI on easy, and a goal difference above 0 over 20 new matches on medium",
        "how": "Controls the player nearest the ball (the game moves the other ten). Before every move it compares 8 running directions and every pass: how much closer to a shot, which opponents could get there first, is the teammate free and onside. Shoots from inside about a third of the half; handles kick-offs, corners, free kicks, throw-ins and penalties.",
        "rerun": "sh devtools/gfootball/setup.sh && .dev-data/sims/venv-gfootball/bin/python devtools/gfootball/duel.py --agent agent_v6 --level easy --seeds 5001-5020",
        "video": {"kind": "engine_replay", "tool": "devtools/gfootball/film_final.py (replays final match 5001 without graphics, films only if it ends 6:2, draws the engine positions top-down)"},
        "rights": "distribution_eligible",
        "audience": "public",
        "limit": "it controls one player at a time and the game moves the rest; the opponents are the game's built-in AI on easy and medium (hard was not tested). Hand-written rules, numbers chosen on practice matches.",
        "requirements": {"python": "3.12", "pip": ["gfootball==2.10.2 (built from source: devtools/gfootball/setup.sh)"],
                         "engine": "Google Research Football 2.10.2 (Linux build from source)"},
        "needs_note": "Google Research Football 2.10.2, built from source on Linux (`sh devtools/gfootball/setup.sh`)",
    },
    "robocode": {
        "repo": "autoteach-robocode-bot",
        "title": "Robocode Tank Royale: Hunter, the tank that never stops aiming",
        "game": "Robocode Tank Royale (official engine and bot API, Apache-2.0)",
        "game_id": "robocode",
        "genre": "action",
        "site": "https://robocode-dev.github.io/tank-royale/",
        "files": ["devtools/robocode/bots/Hunter/Hunter.java", "devtools/robocode/bots/Hunter/Hunter.json",
                  "devtools/robocode/bots/Hunter/Hunter.sh", "devtools/robocode/Bench.java", "devtools/robocode/Replay.java",
                  "devtools/robocode/fetch_lib.sh"],
        "frozen": "2c8d3dbbaef4ecf1",
        "doc": "docs/robocode-task.md",
        "finals": {"Spinner": "docs/robocode-results/robocode-final-Spinner.jsonl",
                   "Walls": "docs/robocode-results/robocode-final-Walls.jsonl"},
        "rule": {"Spinner": 0.80, "Walls": 0.80},
        "rule_text": "Hunter wins >= 80% of 30 new battles (10 rounds each) against Spinner and against Walls",
        "how": "Keeps its radar locked on the enemy, aims where the enemy will be (linear targeting), moves sideways to dodge and fires harder when close.",
        "rerun": "bash devtools/robocode/fetch_lib.sh && cd devtools/robocode && java -cp lib/robocode-tankroyale-runner.jar:. Bench Hunter Spinner 30 10",
        "video": {"kind": "replay_render", "tool": "devtools/robocode/Replay.java + render_replay.py (new battles drawn from the engine's tick log)"},
        "rights": "distribution_eligible",
        "requirements": {"java": "17+", "pip": [], "engine": "the official Robocode Tank Royale jars (fetch_lib.sh, Maven Central)"},
        "needs_note": "Java 17+ and the official Robocode Tank Royale jars (`bash devtools/robocode/fetch_lib.sh`)",
    },
    "bar": {
        "repo": "autoteach-bar-tank-commander",
        "title": "Beyond All Reason: Tank Commander, the robot army bot",
        "game": "Beyond All Reason (free robot-war strategy game, engine and game GPL; local offline matches)",
        "game_id": "beyond-all-reason",
        "genre": "strategy",
        "site": "https://www.beyondallreason.info/",
        "files": ["devtools/bar_commander/commander.lua", "devtools/bar_commander/final/numbers.json",
                  "devtools/bar_commander/play.py", "devtools/bar_commander/train.py"],
        "frozen": "bc75a0bcdced18a8",
        "doc": "docs/bar-commander-task.md",
        "finals": {"BARb:medium": "devtools/bar_commander/final/ours.jsonl"},
        "opponent_key": "against",
        # the same opponent and seeds, played by the same bot with its first hand-chosen numbers: the rule needs more wins
        "baseline_player": {"label": "first hand-chosen numbers vs BARb:medium",
                            "file": "devtools/bar_commander/final/comparison.jsonl", "vs": "BARb:medium"},
        "rule": {"BARb:medium": 0.60},
        "rule_text": "wins >= 12 of 20 new 30-minute wars (seeds 5001-5020, start positions swapped) against the game's own AI BARb at medium level on Red Comet Remake 1.8, and more than the same bot with its first hand-chosen numbers (that one won 2 of 20)",
        "how": "Plays one side as a normal player through the game's add-ons (widgets) and sees only what a player sees. It builds mines, energy, factories and gun towers, then sends about 13 bombers at the enemy commander; about 40 numbers in it were tuned by practice wars.",
        "rerun": "python devtools/bar_commander/play.py --final (see docs/bar-commander-task.md)",
        "video": {"kind": "studio_capture", "tool": "ai-video-studio tools/bar: the frozen bot in the real game at 30 fps"},
        "rights": "distribution_eligible",
        "limit": "One map, one opponent level, one army. It wins by one plan (a bomber strike on the enemy commander), not by better tank fights; against BARb hard it lost 6 of 6 in practice. 13 of 20 fits a true win rate between about 41 % and 85 %.",
        "requirements": {"game": "Beyond All Reason (free, beyondallreason.info): engine 2026.09.03, game test-32347", "pip": []},
        "needs_note": "the free game Beyond All Reason (engine 2026.09.03, game test-32347)",
    },
}  # fmt: skip


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def source(cfg: dict, rel: str) -> bytes:
    """The bot file exactly as it was frozen: from git when the config pins a commit (cfg["git_rev"])."""
    rev = (cfg.get("git_rev") or {}).get(rel)
    if rev:
        import subprocess

        return subprocess.run(
            ["git", "-C", str(REPO), "show", f"{rev}:{rel}"],
            capture_output=True,
            check=True,
        ).stdout
    return (REPO / rel).read_bytes()


def count_compare(cfg: dict) -> dict:
    """Comparative finals (one file, our rule and baseline rules on the same seeds): per rule, games, wins and the mean of
    the metric (0 A.D.: soldiers killed minus soldiers lost; OpenTTD: cash). 'beats' counts the maps where ours scored more
    than that baseline on the same seed."""
    c = cfg["compare"]
    rows = []
    for rel in cfg["finals"].values():
        text = (REPO / rel).read_text(encoding="utf-8")
        if rel.endswith(".json"):  # one JSON file with a 'rows' list (OpenTTD)
            rows += json.loads(text)["rows"]
        else:
            rows += [json.loads(line) for line in text.splitlines() if line.strip()]
    by = {}
    for r in rows:
        by.setdefault(r[c["key"]], {})[r["seed"]] = r
    ours = by[c["ours"]]
    out = {}
    for name in [c["ours"], *c["baselines"]]:
        mine = list(by[name].values())
        won = sum(1 for r in mine if r.get("win"))
        out[name] = {
            "games": len(mine),
            "wins": won,
            "share": round(won / max(1, len(mine)), 3),
            "mean": round(sum(r[c["metric"]] for r in mine) / max(1, len(mine)), 3),
            "per_game": {str(r["seed"]): float(r[c["metric"]]) for r in mine},
        }
        if name != c["ours"]:  # maps where ours scored more than this baseline
            out[name]["beaten_by_ours"] = sum(1 for sd, r in by[name].items()
                                             if sd in ours and ours[sd][c["metric"]] > r[c["metric"]])  # fmt: skip
    return out


def count_finals(cfg: dict) -> dict:
    """Per opponent: games, wins, share and per-game results counted from the saved final-test file."""
    if cfg.get("compare"):
        return count_compare(cfg)
    if cfg.get("score_rows"):  # Screeps: one row per room with every bot's score
        sr = cfg["score_rows"]
        rows = [json.loads(line) for rel in cfg["finals"].values()
                for line in (REPO / rel).read_text(encoding="utf-8").splitlines() if line.strip()]  # fmt: skip
        per = {
            str(r["seed"]): 1.0
            if r["scores"][sr["ours"]] > r["scores"][sr["vs"]]
            else 0.0
            for r in rows
        }
        ours = sum(r["scores"][sr["ours"]] for r in rows) / max(1, len(rows))
        theirs = sum(r["scores"][sr["vs"]] for r in rows) / max(1, len(rows))
        wins = int(sum(per.values()))
        return {sr["vs"]: {"games": len(rows), "wins": wins, "share": round(wins / max(1, len(rows)), 3), "per_game": per,
                           "mean_ours": round(ours), "mean_vs": round(theirs), "ratio": round(ours / max(1, theirs), 3)}}  # fmt: skip
    out = {}
    key = cfg.get("opponent_key", "b")
    for opp, rel in cfg["finals"].items():
        rows = [
            json.loads(line)
            for line in (REPO / rel).read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        # a file may hold several opponents, and some end with a summary line
        rows = [r for r in rows if "summary" not in r and r.get(key, opp) == opp]
        per = {}
        for r in rows:
            if (
                "seed" not in r and "battle" in r
            ):  # Robocode: battles are numbered, the engine has no seed
                r = {**r, "seed": r["battle"]}
            first = r.get("a_first", r.get("planner_first"))
            if "a_side" in r:  # Lux AI S3: each seed twice, sides swapped
                first = r["a_side"] == 0
            if (
                "a_parity" in r
            ):  # Neural MMO: even/odd player ids swapped on the second run
                first = r["a_parity"] == 0
            side = r.get("seat", "first" if first else "second")
            if "map" in r:  # StarCraft II: one game per map x enemy race
                side = f"{r['map']}-{r.get('enemy_race', '')}-{side}"
            if (
                "score" in r and "a_won" not in r and "won" not in r
            ):  # Battlesnake: 1 win, 0.5 draw, 0 loss
                per[f"{r['seed']}-{side}"] = float(r["score"])
            else:
                per[f"{r['seed']}-{side}"] = (
                    1.0 if r.get("a_won", r.get("won")) else 0.0
                )
        wins = sum(1 for v in per.values() if v == 1.0)
        out[opp] = {
            "games": len(rows),
            "wins": wins,
            "share": round(
                sum(per.values()) / max(1, len(rows)), 4
            ),  # = wins/games when there are no draws
            "per_game": per,
        }
        if rows and "ours" in rows[0] and "theirs" in rows[0]:
            out[opp].update(
                goals_ours=sum(r["ours"] for r in rows),
                goals_vs=sum(r["theirs"] for r in rows),
                drawn=sum(r["ours"] == r["theirs"] for r in rows),
            )
            out[opp]["goal_diff"] = out[opp]["goals_ours"] - out[opp]["goals_vs"]
        if (
            cfg.get("min_ratio") and rows and "mean_life_a" in rows[0]
        ):  # Neural MMO: mean life ours vs theirs
            la = sum(r["mean_life_a"] for r in rows) / len(rows)
            lb = sum(r["mean_life_b"] for r in rows) / len(rows)
            out[opp].update(
                mean_ours=round(la, 1),
                mean_vs=round(lb, 1),
                ratio=round(la / max(lb, 1e-9), 3),
            )
    return out


def room_scores(cfg: dict) -> dict:
    """Per bot, per room: the score (for the play manifest's evidence: the player and its baseline)."""
    sr = cfg["score_rows"]
    rows = [json.loads(line) for rel in cfg["finals"].values()
            for line in (REPO / rel).read_text(encoding="utf-8").splitlines() if line.strip()]  # fmt: skip
    return {
        who: {str(r["seed"]): float(r["scores"][who]) for r in rows}
        for who in (sr["ours"], sr["vs"])
    }


def baseline_player(cfg: dict) -> dict:
    """Another player against the same opponent on the same seeds (e.g. the bot before practice), counted from its log."""
    bp = cfg["baseline_player"]
    rows = [
        json.loads(line)
        for line in (REPO / bp["file"]).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    per = {
        f"{r['seed']}-second": 1.0 if r.get("won") else 0.0
        for r in rows
        if r.get("seed") is not None
    }
    return {"games": len(per), "wins": int(sum(per.values())), "per_game": per}


def verdict(cfg: dict, counted: dict) -> str:
    c = cfg.get("compare")
    if c:  # our rule's mean beats every baseline's, and it wins at least as often as the named baseline
        ours = counted[c["ours"]]
        better = all(ours["mean"] > counted[b]["mean"] for b in c["baselines"])
        better = better and all(
            counted[b]["beaten_by_ours"] >= n
            for b, n in (c.get("min_beats") or {}).items()
        )
        better = better and all(
            ours["mean"] >= m * counted[b]["mean"]
            for b, m in (c.get("min_mean_ratio") or {}).items()
        )
        if "wins_vs" not in c:
            return "PASS" if better else "FAIL"
        return (
            "PASS"
            if better and ours["wins"] >= counted[c["wins_vs"]]["wins"]
            else "FAIL"
        )
    ok = all(counted[o]["share"] >= m for o, m in cfg["rule"].items())
    bp = cfg.get("baseline_player")
    if bp:  # and more wins than the baseline player on the same games
        ok = ok and counted[bp["vs"]]["wins"] > baseline_player(cfg)["wins"]
    if cfg.get("score_rows"):  # and the mean-points ratio
        ok = (
            ok
            and counted[cfg["score_rows"]["vs"]]["ratio"]
            >= cfg["score_rows"]["min_ratio"]
        )
    for o, m in (
        cfg.get("min_goal_diff") or {}
    ).items():  # football: total goal difference per level
        ok = ok and counted[o].get("goal_diff", -(10**9)) >= m
    for o, m in (
        cfg.get("min_ratio") or {}
    ).items():  # Neural MMO: and the mean-life ratio per opponent
        ok = ok and counted[o].get("ratio", 0) >= m
    return "PASS" if ok else "FAIL"


def build(bot_id: str, out_root: Path) -> dict:
    cfg = BOTS[bot_id]
    if (
        not hashlib.sha256(source(cfg, cfg["files"][0]))
        .hexdigest()
        .startswith(cfg["frozen"])
    ):
        raise SystemExit(
            f"{bot_id}: {cfg['files'][0]} changed since its final test (frozen {cfg['frozen']}); not packaged"
        )
    counted = count_finals(cfg)
    v = verdict(cfg, counted)
    if v != "PASS":
        raise SystemExit(
            f"{bot_id}: the saved final test does not pass its own rule; not packaged"
        )
    out = out_root / cfg["repo"]
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    with zipfile.ZipFile(out / "bot.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for rel in cfg["files"]:
            if rel in (
                cfg.get("git_rev") or {}
            ):  # the frozen file from git, fixed timestamp
                z.writestr(
                    zipfile.ZipInfo(Path(rel).name, date_time=(2026, 12, 19, 0, 0, 0)),
                    source(cfg, rel),
                )
            else:
                z.write(REPO / rel, arcname=Path(rel).name)
    logs = out / "final-test"
    logs.mkdir()
    for rel in sorted(
        set(cfg["finals"].values())
        | ({cfg["baseline_player"]["file"]} if cfg.get("baseline_player") else set())
    ):
        shutil.copyfile(REPO / rel, logs / Path(rel).name)
    if (cfg.get("compare") or {}).get(
        "min_beats"
    ):  # OpenTTD: maps where ours beat each baseline
        wins = {
            f"maps better than {o}": f"{c['beaten_by_ours']}/{c['games']}"
            for o, c in counted.items()
            if "beaten_by_ours" in c
        }
    else:
        wins = {o: f"{c['wins']}/{c['games']}" for o, c in counted.items()}
    man = build_package(
        out, bundle=None, game_id=cfg["game_id"], game=cfg["game"], controller_kind="scripted",
        controller_note="a hand-written bot (rules + search), not a trained network: " + cfg["how"],
        metric=(f"mean {cfg['compare']['metric_label']} per fight" if cfg.get("compare") else "share of final-test games won (the engine's own result)"), pass_rule=cfg["rule_text"] + " (pre-declared)",
        verdict=v, results=(room_scores(cfg) if cfg.get("score_rows") else {**{f"vs {o}": c["per_game"] for o, c in counted.items()},
                 **({cfg["baseline_player"]["label"]: baseline_player(cfg)["per_game"]} if cfg.get("baseline_player") else {})}),
        seeds=sorted({k.split("-")[0] for c in counted.values() for k in c["per_game"]}), logs_dir=None,
        observation={"state": "the engine's game state (no pictures)"}, action_space=[{"name": "move", "values": ["engine moves"]}],
        safety={"local_only": True, "online": "never entered online without the owner's OK"}, rerun=cfg["rerun"],
        requirements=cfg.get("requirements", KAGGLE_NEEDS), doc=cfg["doc"],
        extra_evidence={"wins": wins, "final_logs": "final-test/*.jsonl (one game per line)", "bot_frozen_sha256_prefix": cfg["frozen"]},
    )  # fmt: skip
    z = out / "bot.zip"
    # rights category (devtools/next_games/rights.py): anything but distribution_eligible is published only after
    # the owner reviews that exact item (StarCraft II: official_ai_license)
    man["rights"] = cfg.get("rights", "distribution_eligible")
    man.update(package="bot", game_site=cfg["site"],
               bot={"file": "bot.zip", "sha256": sha256(z), "files": [Path(f).name for f in cfg["files"]],
                    "language": {".lua": "lua", ".js": "javascript", ".java": "java"}.get(Path(cfg["files"][0]).suffix, "python"), "entry": Path(cfg["files"][0]).name})  # fmt: skip
    (out / "play_manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
    (out / "README.md").write_text(card(cfg, counted, man), encoding="utf-8")
    return {
        "id": bot_id,
        "out": str(out),
        "verdict": v,
        "wins": wins,
        "bot_sha256": man["bot"]["sha256"],
    }


def card(cfg: dict, counted: dict, man: dict) -> str:
    if cfg.get("compare"):
        c = cfg["compare"]
        score = ", ".join(
            f"{o.replace('_', ' ')}: mean {v['mean']:+.1f}, won {v['wins']}/{v['games']}"
            for o, v in counted.items()
        )
        if c.get("min_beats"):  # OpenTTD: maps beaten instead of fights won
            head = f"| Rule | Mean {c['metric_label']} | Maps where ours did better |\n|---|---|---|"
            rows = "\n".join(f"| {o.replace('_', ' ')}{' (ours)' if o == c['ours'] else ''} | **{v['mean']:,.{0 if abs(v['mean']) >= 100 else 1}f}** | "
                             f"{'—' if o == c['ours'] else str(v['beaten_by_ours']) + ' / ' + str(v['games'])} |"
                             for o, v in counted.items())  # fmt: skip
        else:
            head = f"| Rule | Mean {c['metric_label']} | Fights won |\n|---|---|---|"
            rows = "\n".join(f"| {o.replace('_', ' ')}{' (ours)' if o == c['ours'] else ''} | **{v['mean']:+.1f}** | {v['wins']} / {v['games']} |"
                             for o, v in counted.items())  # fmt: skip
    else:
        score = ", ".join(
            f"won {c['wins']}/{c['games']} vs {o.replace('_', ' ')}"
            for o, c in counted.items()
        )
        head = "| Opponent | Games won | Needed |\n|---|---|---|"
        rows = "\n".join(f"| {o.replace('_', ' ')} | **{c['wins']} / {c['games']}** | {(str(int(cfg['rule'][o] * 100)) + '%') if cfg['rule'].get(o) else '—'} |"
                         for o, c in counted.items())  # fmt: skip
    for o, m in (
        cfg.get("min_ratio") or {}
    ).items():  # Neural MMO: the mean-life ratio is part of the rule
        c = counted[o]
        rows += f"\n| mean life vs {o}: {c['mean_ours']:,} vs {c['mean_vs']:,} ticks | **{c['ratio']:.2f}x** | {m}x |"
        score += f", {c['ratio']:.2f}x the life vs {o}"
    for o, m in (
        cfg.get("min_goal_diff") or {}
    ).items():  # football: the goal difference is part of the rule
        c = counted[o]
        rows += f"\n| goals vs {o}: {c['goals_ours']} : {c['goals_vs']} ({c['drawn']} drawn) | **{c['goal_diff']:+d}** | above 0 |"
        score += f", goal difference {c['goal_diff']:+d} vs {o}"
    if cfg.get("score_rows"):  # Screeps: the points ratio is part of the rule
        sr, c = cfg["score_rows"], counted[cfg["score_rows"]["vs"]]
        rows += f"\n| mean points: {sr['ours']} {c['mean_ours']:,} vs {sr['vs']} {c['mean_vs']:,} | **{c['ratio']:.2f}x** | {sr['min_ratio']}x |"
        score += f", {c['ratio']:.2f}x the points"
    public = cfg.get("audience") == "public"
    return f"""---
title: "{cfg["title"]} (runnable bot)"
game_name: "{cfg["game"].split(" (")[0]}"
game_genre: {cfg["genre"]}
summary: "Runnable bot: {cfg["how"][:150]}"
score: "{score}"
license: apache-2.0
tags:
  - game-ai
  - bot-mmorpg-ai
  - autoteach
  - research
  - bot
  - {cfg["genre"]}
  - {"recommended" if public else "dev-test-world"}
---
# 🎮 AutoTeach · {cfg["title"]} (runnable bot{"" if public else ", test world"})

> 🎮 **Runnable:** this AI really plays the game by itself.
> 🤖 It is a **hand-written bot** (rules and search), not a trained network.
> {"✅ Recommended: a good-looking free game." if public else "🧪 Test world: a simple free practice game, not yet a recommended model."}

Game: **[{cfg["game"].split(" (")[0]}]({cfg["site"]})** — {cfg["game"]}. The game is not included here; get it from its
official page.

**How it plays:** {cfg["how"]}

## Score: the final test (run once, on new games)

{head}
{rows}

**Verdict: PASS** (rule written before the test: {cfg["rule_text"]}).
Honest limit: {cfg.get("limit", "these opponents are the simple built-in bots, not strong players.")}

## Files

- `bot.zip`: the frozen bot code (sha256 `{man["bot"]["sha256"]}`); unzip and run it with the engine.
- `play_manifest.json`: play package (play-package.v1) with every final-test game.
- `final-test/*.jsonl`: one line per final-test game.
- `evidence.mp4`: {cfg.get("evidence_note", "real final-test games our bot won")}.

Re-run the final test: `{cfg["rerun"]}` (needs {cfg.get("needs_note", "`pip install kaggle-environments==1.33.3`")}).

Made with [BOT-MMORPG-AI](https://github.com/ruslanmv/BOT-MMORPG-AI) by Ruslan Magana Vsevolodovna (ruslanmv.com). Bot code: Apache-2.0.
"""


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    b = sub.add_parser("build")
    b.add_argument("ids", nargs="+")
    b.add_argument("--out", default=str(REPO / ".dev-data" / "play" / "bots"))
    a = p.parse_args(argv)
    if a.cmd == "list":
        for k, c in BOTS.items():
            counted = count_finals(c)
            print(
                k,
                c["repo"],
                verdict(c, counted),
                {o: f"{x['wins']}/{x['games']}" for o, x in counted.items()},
            )
        return 0
    for i in a.ids:
        print(json.dumps(build(i, Path(a.out))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
