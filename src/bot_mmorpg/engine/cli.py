"""bot-ai: list games and models, test an AI, and see how to play (Phase 2 of docs/vision.md).

bot-ai list                    games and models in one go
bot-ai list --games            every game and what works for it here
bot-ai list --models           ready-made AIs (online) and, with --data-root, the ones on this PC
bot-ai evaluate --game mission_sim --agent teacher --mission farm --episodes 5
bot-ai mission "collect 10 herbs in 5 minutes" [--run --agent teacher]   a mission in plain words
bot-ai play --game supertuxkart     how to let that AI play (the app's ▶ Play does it; this never presses keys)
"""

from __future__ import annotations

import argparse
import json
import sys

from .core import Agent, Environment, list_games, list_models


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="bot-ai", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    ls = sub.add_parser("list")
    ls.add_argument("--games", action="store_true")
    ls.add_argument("--models", action="store_true")
    ls.add_argument("--data-root")
    ev = sub.add_parser("evaluate")
    ev.add_argument("--game", default="mission_sim")
    ev.add_argument("--agent", default="teacher")
    ev.add_argument("--mission", default="farm", choices=["farm", "fight", "travel"])
    ev.add_argument("--episodes", type=int, default=5)
    mi = sub.add_parser("mission")
    mi.add_argument("words")
    mi.add_argument("--run", action="store_true", help="run it in our mission world")
    mi.add_argument("--agent", default="teacher")
    pl = sub.add_parser("play")
    pl.add_argument("--game", required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "list":
            both = not (a.games or a.models)
            out = {}
            if a.games or both:
                out["games"] = list_games()
            if a.models or both:
                out["models"] = list_models(a.data_root)
        elif a.cmd == "evaluate":
            out = Agent.load(a.agent).evaluate(
                Environment.load(a.game), episodes=a.episodes, mission=a.mission
            )
        elif a.cmd == "mission":
            from bot_mmorpg.plugins.mission.words import describe, parse

            rd = parse(a.words)
            out = {"said": rd.said, "understood": describe(rd.spec) if rd.ok else None, "problems": rd.problems,
                   "notes": rd.notes}  # fmt: skip
            if rd.ok and a.run:
                from bot_mmorpg.plugins.mission.manager import MissionManager

                rep = (
                    MissionManager().run(rd.spec, Agent.load(a.agent).player).to_dict()
                )
                out["result"] = {
                    k: rep[k]
                    for k in (
                        "completed",
                        "progress",
                        "target",
                        "attempts",
                        "steps",
                        "status",
                    )
                }
            if not rd.ok:
                print(json.dumps(out, indent=1, ensure_ascii=False))
                return 2
        else:
            env = Environment.load(a.game)
            out = {"game": env.name, "supports": env.supports,
                   "how": ("Open BOT-MMORPG-AI -> ModelHub -> Download models -> find it -> Download -> ▶ Play."
                           if "play" in env.supports else "This AI can watch the game (Try it), not play it yet."),
                   "get_the_ai": env.info.get("ai"), "get_the_game": env.info.get("game")}  # fmt: skip
    except (KeyError, NotImplementedError, PermissionError) as e:
        print(json.dumps({"error": str(e)}))
        return 2
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
