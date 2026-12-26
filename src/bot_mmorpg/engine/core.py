"""Environment / Agent: thin wrappers around the Mission Manager, the Game Library catalog and the play packages."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[3]
CATALOG = ROOT / "docs" / "games" / "catalog.json"


def _catalog() -> List[Dict[str, Any]]:
    try:
        return json.loads(CATALOG.read_text(encoding="utf-8"))["games"]
    except (OSError, ValueError, KeyError):
        return []  # an installed package without the docs folder: the built-in world still works


BUILTIN = {
    "mission_sim": {
        "name": "Mission world (our own little MMORPG test world)",
        "supports": ["evaluate", "train", "missions"],
        "about": "Farm herbs, fight monsters, walk to flags. Runs inside Python, no game to install.",
    }
}


@dataclass
class Environment:
    """A game the engine knows. ``supports`` lists what really works for it here."""

    game_id: str
    name: str
    supports: List[str]
    about: str = ""
    info: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, game_id: str) -> "Environment":
        if game_id in BUILTIN:
            b = BUILTIN[game_id]
            return cls(game_id, b["name"], list(b["supports"]), b["about"])
        for g in _catalog():
            if g["id"] == game_id:
                supports = ["watch"] + (
                    ["play"] if "Runnable" in (g.get("badge") or "") else []
                )
                return cls(game_id, g["title"], supports, g.get("card_line", ""), {"score": g.get("score_line"),
                           "ai": (g.get("links") or {}).get("ai"), "game": (g.get("links") or {}).get("game")})  # fmt: skip
        known = ", ".join(sorted(list(BUILTIN) + [g["id"] for g in _catalog()]))
        raise KeyError(f"unknown game {game_id!r}; known: {known}")

    def world(self):
        """A fresh world to play in (only for games that run inside Python)."""
        if self.game_id != "mission_sim":
            raise NotImplementedError(
                f"{self.name} runs in its own game program; use the app (▶ Play) or the game's own runner"
            )
        from bot_mmorpg.plugins.mission.world import MissionWorld

        return MissionWorld()


class Agent:
    """Who plays: 'teacher' (reads the world's truth), 'random', or a trained mission model folder (model.pt + train.json)."""

    def __init__(self, name: str, player):
        self.name, self.player = name, player

    @classmethod
    def load(cls, name: str, seed: int = 0) -> "Agent":
        from bot_mmorpg.plugins.mission import policies as P

        if name == "teacher":
            return cls(name, P.Teacher())
        if name == "random":
            return cls(name, P.RandomPlayer(seed))
        folder = Path(name)
        if (folder / "model.pt").exists():
            import torch

            from bot_mmorpg.plugins.mission.temporal import PlayNet

            meta = (
                json.loads((folder / "train.json").read_text())
                if (folder / "train.json").exists()
                else {}
            )
            net = PlayNet(
                meta.get("arch", "mnv3"),
                size=tuple(meta.get("size", (96, 96))),
                grid=int(meta.get("grid", 1)),
            )
            net.load_state_dict(torch.load(folder / "model.pt", weights_only=True))
            return cls(folder.name, P.ModelPlayer(net, folder.name))
        raise KeyError(
            f"unknown agent {name!r}: use 'teacher', 'random' or a folder with model.pt"
        )

    def evaluate(self, env: Environment, episodes: int = 10, mission: str = "farm", target: Optional[int] = None,
                 first_seed: int = 5000) -> Dict[str, Any]:  # fmt: skip
        """Run the same missions the Mission Manager benchmark uses and return its summary."""
        if "evaluate" not in env.supports:
            raise NotImplementedError(
                f"evaluate is not available for {env.name} here (supports: {env.supports})"
            )
        from bot_mmorpg.plugins.mission import manager as M
        from bot_mmorpg.plugins.mission import report as R
        from bot_mmorpg.plugins.mission import spec as S

        target = target or {"farm": 8, "fight": 10, "travel": 3}[mission]
        lim = S.Limits(max_attempts=2, max_steps=150, max_seconds=600, max_actions=400)
        rows = [M.MissionManager(game_id=env.game_id).run(S.MissionSpec(mission, target, lim, seed=first_seed + i), self.player).to_dict()
                for i in range(int(episodes))]  # fmt: skip
        return {
            "agent": self.name,
            "game": env.game_id,
            "mission": mission,
            "target": target,
            **R.summary(rows),
        }


def list_games() -> List[Dict[str, Any]]:
    out = [
        {"game_id": k, "name": v["name"], "supports": v["supports"]}
        for k, v in BUILTIN.items()
    ]
    for g in _catalog():
        e = Environment.load(g["id"])
        out.append({"game_id": e.game_id, "name": e.name, "supports": e.supports})
    return out


def list_models(data_root: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Models in the Game Library (online) and, with data_root, the ones downloaded on this PC."""
    out = [{"model": (g.get("links") or {}).get("ai") or g["id"], "game": g["title"], "kind": g.get("badge", ""),
            "score": g.get("score_line", ""), "where": "online"} for g in _catalog()]  # fmt: skip
    if data_root is not None:
        from bot_mmorpg.plugins.gameplay.packages import scan

        for r in scan(Path(data_root)):
            out.append({"model": r.get("repo_id") or r["folder"], "game": r["game_id"], "kind": "runnable" if r["playable"] else "downloaded",
                        "score": (r.get("evidence") or {}).get("metric", ""), "where": "this PC"})  # fmt: skip
    return out
