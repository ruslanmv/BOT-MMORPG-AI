"""The AI Mission Manager: runs a mission try after try within its limits, recovers, checks the rewards, reports.

  manager = MissionManager(MissionWorld, memory_path)          # any world with reset/step/render/state
  report = manager.run(spec, player)                           # player: policies.Teacher(), ModelPlayer(...), ...

What it does each step: give the player the picture, send its action, watch the world's events. It never lets a
mission go over its limits (tries, steps, seconds, actions): those are checked BEFORE each action, so the budget is
never exceeded. Rewards are verified: the player's own claim (from what it saw happen: the event recognizer or its
own count) is compared with the world's own count after every try. Stuck (the picture stops changing while moving):
a short recovery (step back, side step) and the step counts as an intervention. A failed try (the hero falls or the
steps run out) starts a new try; progress made so far is kept in mission memory, also across a crash.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Callable, Optional

from .memory import MissionMemory
from .navigation import StuckDetector
from .policies import ModelPlayer
from .report import Report
from .spec import MissionSpec
from .world import ACTIONS, MissionWorld

RECOVERY = (1, 2, 3, 0)  # down, left, right, up: back off and go around
NO_PROGRESS = 40  # decisions without any progress: try a recovery


class MissionManager:
    def __init__(self, world_factory: Callable[[], MissionWorld] = MissionWorld, memory_path: Optional[Path] = None,
                 event_counter: Optional[Callable] = None, game_id: str = "mission_sim", switched_on: bool = False,
                 owner_named: bool = False):  # fmt: skip
        """event_counter(frames_so_far) -> claimed count of the goal event, from pictures only (optional).
        game_id: which game the world is. The manager plays it only if game_profiles/permissions.json lets the AI press
        keys there (execute), with the player's switch (switched_on) or the owner's exact naming (owner_named)."""
        self.world_factory, self.memory_path, self.event_counter = (
            world_factory,
            memory_path,
            event_counter,
        )
        self.game_id, self.switched_on, self.owner_named = (
            game_id,
            switched_on,
            owner_named,
        )

    def _allowed(self) -> None:
        from bot_mmorpg.config import game_permissions as gp

        if gp.can(
            self.game_id,
            "execute",
            switched_on=self.switched_on,
            owner_named=self.owner_named,
        ):
            return
        level = gp.for_game(self.game_id)["execute"].level
        hint = {"owner": "; only the owner can allow it, by naming this game", "ask": "; switch it on for this game first"}  # fmt: skip
        raise PermissionError(
            f"the AI may not play {self.game_id} (execute = {level!r} in game_profiles/permissions.json){hint.get(level, '')}"
        )

    def run(self, spec: MissionSpec, player, resume: bool = True) -> Report:
        spec.validate()
        self._allowed()
        mem = (
            MissionMemory.load(self.memory_path)
            if (resume and self.memory_path)
            else None
        )
        if (
            mem is None
            or mem.data.get("spec") != spec.to_dict()
            or mem.data.get("status") != "running"
        ):
            mem = MissionMemory(self.memory_path, spec.to_dict())
        rep = Report(spec, player.name)
        t_start = time.perf_counter() - float(mem.data.get("seconds_used", 0.0))
        lim, field = spec.limits, spec.goal_field
        while mem.progress < spec.target:
            if len(mem.data["attempts"]) >= lim.max_attempts:
                mem.finish("out_of_attempts")
                break
            seed = spec.seed * 1000 + len(mem.data["attempts"])
            world = self.world_factory()
            frame = world.reset(seed)
            player.reset(spec.kind)
            att = mem.start_attempt(seed) if self.memory_path else {"n": len(mem.data["attempts"]) + 1, "seed": seed, "steps": 0, "gained": 0, "recoveries": 0}  # fmt: skip
            if not self.memory_path:
                mem.data["attempts"].append(att)
            stuck, recover, base, claimed, frames, end = (
                StuckDetector(),
                [],
                0,
                0,
                [],
                "steps",
            )
            last_gain = 0
            for _ in range(lim.max_steps):
                # limits first, so they are never exceeded
                if mem.data["actions_used"] >= lim.max_actions:
                    end = "action_budget"
                    break
                if time.perf_counter() - t_start >= lim.max_seconds:
                    end = "time_budget"
                    break
                t0 = time.perf_counter()
                if isinstance(player, ModelPlayer):
                    proposal = player.propose(frame)
                    a = recover.pop(0) if recover else proposal
                elif recover:
                    a = recover.pop(0)
                else:
                    a = player.act(frame, world if player.sees_truth else None)
                rep.latency(time.perf_counter() - t0)
                # Inference itself can use the remaining time.
                if time.perf_counter() - t_start >= lim.max_seconds:
                    end = "time_budget"
                    break
                frame, _, done, info = world.step(a)
                if isinstance(player, ModelPlayer):
                    player.commit(a)
                mem.data["actions_used"] += 1
                att["steps"] += 1
                rep.events(info["events"])
                if self.event_counter is not None:
                    frames.append(frame)
                gained = int(world.state()[field]) - base
                if gained > 0:
                    base += gained
                    att["gained"] += gained
                    mem.add_progress(gained)
                    last_gain = att["steps"]
                    if self.memory_path:
                        mem.save()
                moving = ACTIONS[a] in ("up", "down", "left", "right")
                if not recover and (
                    (moving and stuck.update(frame))
                    or att["steps"] - last_gain >= NO_PROGRESS
                ):
                    recover = list(RECOVERY)
                    att["recoveries"] += 1
                    rep.intervention()
                    stuck.reset()
                    last_gain = att["steps"]
                if mem.progress >= spec.target:
                    end = "done"
                    break
                if done:
                    end = "fell"
                    break
            claimed = (
                self.event_counter(frames)
                if self.event_counter is not None
                else att["gained"]
            )
            rep.verify(claimed=claimed, truth=att["gained"])
            att["end"] = end
            mem.data["seconds_used"] = time.perf_counter() - t_start
            if self.memory_path:
                mem.save()
            rep.attempt(att)
            if end in ("action_budget", "time_budget"):
                mem.finish(end)
                break
        if mem.progress >= spec.target:
            mem.finish("done")
        rep.finish(mem, spec)
        return rep
