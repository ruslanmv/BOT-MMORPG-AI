"""A small, friendly front door to what BOT-MMORPG-AI can already do (Phase 2 of docs/vision.md).

Nothing here replaces existing code: it only connects it.

    from bot_mmorpg.engine import Agent, Environment
    game = Environment.load("mission_sim")
    agent = Agent.load("teacher")                    # or "random", or a trained mission model folder
    print(agent.evaluate(game, episodes=5, mission="farm"))

Command line: ``bot-ai list``, ``bot-ai list --games``, ``bot-ai list --models``, ``bot-ai evaluate ...``, ``bot-ai play ...``.
Every game says what it supports (``Environment.supports``); nothing is promised that is not implemented.
"""

from .core import Agent, Environment, list_games, list_models

__all__ = ["Agent", "Environment", "list_games", "list_models"]
