"""Our fighter in whole team matches, and the simple players in the same seat (docs/xonotic-team-fighter-task.md).

  python devtools/xonotic_fighter/play.py practice --cnn spatial.pt --memory temporal.pt --out <folder>
  python devtools/xonotic_fighter/play.py final    --memory temporal.pt --out <folder>        once, with the frozen player

The fighter sees the picture only. The game's labels are read for the score, never given to it. Finished matches are kept:
the same command goes on after a stop."""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "windows_pc")]
import fight_env as fe  # noqa: E402
import fighter as fr  # noqa: E402
import gentle  # noqa: E402

FINAL_MAPS = ("dance", "implosion", "silentsiege", "vorix")
SIMPLE = ("spin", "walker")
QUICK_WORK = 0.035  # like fighter.Sharp.WORK, for quick answers (measured in the game, 2026-12-27)
OURS = ("old", "cnn", "memory")  # the first eyes; the new ones without and with memory


class Old:
    """The first eyes with the fixed rule."""

    def __init__(self, path: Path, seed: int):
        from eyes import Eyes

        self.eyes, self.rule = Eyes(path), fr.Fighter(seed)

    def act(self, pic, stamp: float, change: float):
        seen = self.eyes(pic)
        return self.rule.act(seen, stamp, change), any(not s.ally for s in seen)


class New:
    """The new eyes; `memory`: with what they saw just before. Nothing but the picture and our own keys goes in."""

    def __init__(self, path: Path, seed: int, memory: bool, marks: dict, quick: bool = False):  # fmt: skip
        import torch

        sys.path[:0] = [str(HERE.parents[1])]
        from devtools.xonotic_fighter.temporal.motor import Motor
        from devtools.xonotic_fighter.temporal.vision import load_eyes

        self.t, self.dev = torch, "cuda" if torch.cuda.is_available() else "cpu"
        net = load_eyes(torch.load(path, map_location=self.dev, weights_only=True))
        net = net.to(self.dev).eval()
        self.net = lambda x, m, s: self.on_cpu(net(x, m, s, temporal=memory))
        self.motor = Motor(seed, **marks)
        if quick:
            if memory or self.dev != "cuda":
                raise ValueError("quick: only on the graphics card and without memory")
            self.net = self.one_call(net)
            self.motor.walk.WORK = QUICK_WORK

    def one_call(self, net):
        """The same network, its steps recorded once on the card and then started with one call. The processor handed them
        over one by one before, which took longer than the work itself. The answers are the same to the last digit."""
        t = self.t
        room, still = t.zeros(1, 3, fe.H, fe.W, device="cuda"), t.zeros(1, 3, device="cuda")  # fmt: skip
        with t.inference_mode():
            for _ in range(5):
                net(room, still, None, temporal=False)
            plan = t.cuda.CUDAGraph()
            with t.cuda.graph(plan):
                out = net(room, still, None, temporal=False)

        def answer(x, motion, state):
            room.copy_(x)
            plan.replay()
            return self.on_cpu(out)._replace(memory=out.memory.cpu())

        answer.keep = (
            net  # the plan reads the weights where they are: they must stay alive
        )
        return answer

    @staticmethod
    def on_cpu(
        out,
    ):  # the decisions look at many single numbers: much faster there; the memory stays
        return out._replace(screen=out.screen.cpu(), team=out.team.cpu(), local=out.local.cpu(), fused=out.fused.cpu())  # fmt: skip

    def act(self, pic, stamp: float, change: float):
        x = self.t.from_numpy(pic.copy()).to(self.dev).permute(2, 0, 1)[None].float() / 127.5 - 1  # fmt: skip
        a = self.motor.step(self.net, x, stamp, change)
        return a, self.motor.target is not None


class Simple:
    def __init__(self, act):
        self.f = act

    def act(self, pic, stamp: float, change: float):
        return self.f([], stamp, change), False


def make(player: str, models: dict, seed: int, marks: Optional[dict] = None, quick: bool = False):  # fmt: skip
    if player == "old":
        return Old(models["old"], seed)
    if player in OURS:
        return New(
            models[player],
            seed,
            player == "memory",
            marks or {},
            quick and player == "cnn",
        )
    return Simple(fr.spin if player == "spin" else fr.Walker().act)


def schedule(maps, games: int) -> list:
    """(number, arena, our side): the arenas in turn, and each side equally often, also within an arena."""
    n = len(maps)
    return [(i, maps[(i % n + i // n) % n], "red" if i % 2 == 0 else "blue") for i in range(games * n)]  # fmt: skip


def match(arena: str, team: str, player: str, models: dict, work: Path, minutes: float, seed: int, marks: Optional[dict] = None, fps: int = 10, quick: bool = False) -> dict:  # fmt: skip
    who, last, deaths, was_dead, looked, saw, late = make(player, models, seed, marks, quick), None, 0, False, 0, 0, []  # fmt: skip
    with fe.Match(
        arena, work, team=team, minutes=minutes + 2, fps=fps, fresh=quick
    ) as m:
        me = first = m.labels()[0]
        while me.time - first.time < minutes * 60:
            pic = m.picture()
            stamp = m.stamp
            change, last = fr.changed(last, pic), pic
            act, enemy = who.act(pic, stamp, change)
            m.act(**dataclasses.asdict(act))
            late.append(1000 * (time.perf_counter() - stamp))
            looked, saw = looked + 1, saw + enemy
            me = m.labels()[0] or me  # the score, and when the time is over
            deaths, was_dead = deaths + (me.dead and not was_dead), me.dead
        expired = m.expired
    late.sort()
    hurt = me.hurt_enemies - first.hurt_enemies, me.hurt_allies - first.hurt_allies
    kills = me.kills - first.kills
    return {"map": arena, "team": team, "player": player, "kills": kills, "team_kills": me.team_kills - first.team_kills,
            "hurt_enemies": round(hurt[0]), "hurt_allies": round(hurt[1]), "deaths": deaths, "minutes": minutes,
            "kills_a_minute": round(kills / minutes, 2), "pictures": looked, "saw_enemy": saw, "keys_let_go": expired,
            "answer_ms": [round(late[len(late) // 2], 1), round(late[int(len(late) * 0.95)], 1)]}  # fmt: skip


def verdict(rows: list, ours: str = "ai") -> dict:
    """The written rule: more kills in 14 of 20, twice as many in total, at most 10% of the damage on allies."""
    every = (ours, *SIMPLE)
    games = sorted({(r["map"], r["game"]) for r in rows})
    by = {(r["map"], r["game"], r["player"]): r for r in rows}
    missing = [(g, p) for g in games for p in every if (*g, p) not in by]
    if missing:
        return {"passed": False, "missing": len(missing), "matches": len(games)}
    kills = {p: [by[(*g, p)]["kills"] for g in games] for p in every}
    best = max(SIMPLE, key=lambda p: sum(kills[p]))
    ahead = sum(a > b for a, b in zip(kills[ours], kills[best]))
    mine = [r for r in rows if r["player"] == ours]
    enemy, ally = sum(r["hurt_enemies"] for r in mine), sum(r["hurt_allies"] for r in mine)  # fmt: skip
    share = ally / max(1, enemy + ally)
    return {"matches": len(games), "kills": {p: sum(k) for p, k in kills.items()}, "better_simple_player": best, "ahead_in": ahead,
            "damage_on_allies": round(share, 3), "deaths": sum(r["deaths"] for r in mine),
            "passed": len(games) == 20 and ahead >= 14 and sum(kills[ours]) >= max(1, 2 * sum(kills[best])) and share <= 0.10}  # fmt: skip


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("do", choices=("practice", "final"))
    ap.add_argument("--old", type=Path)
    ap.add_argument("--cnn", type=Path)
    ap.add_argument("--memory", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--maps", default="catharsis,glowplant")
    ap.add_argument("--games", type=int, default=2, help="matches on each map (practice)")  # fmt: skip
    ap.add_argument("--minutes", type=float, default=1.5)
    ap.add_argument("--players", default="cnn,memory,spin,walker")
    ap.add_argument("--aim", type=float, default=0.65, help="how sure before turning to somebody")  # fmt: skip
    ap.add_argument("--fire", type=float, default=0.80, help="how sure before shooting")
    ap.add_argument("--fps", type=int, default=15, choices=(10, 15), help="answers a second")  # fmt: skip
    ap.add_argument("--first-answers", action="store_true", help="the slower answers from before 2026-12-27")  # fmt: skip
    a = ap.parse_args()
    quick = not a.first_answers
    marks = {"aim": a.aim, "fire": a.fire}
    models = {p: getattr(a, p) for p in OURS if getattr(a, p)}
    maps, games, minutes, players = a.maps.split(","), a.games, a.minutes, tuple(a.players.split(","))  # fmt: skip
    if a.do == "practice" and set(maps) & set(FINAL_MAPS):
        raise SystemExit("the final arenas are only for the final")
    if a.do == "final":
        if len(models) != 1:
            raise SystemExit("the final needs exactly one player of ours")
        maps, games, minutes, players = FINAL_MAPS, 5, 3.0, (*models, *SIMPLE)
    if missing := [p for p in players if p in OURS and p not in models]:
        raise SystemExit(f"no weights given for {missing}")
    gentle.begin("Xonotic matches")
    a.out.mkdir(parents=True, exist_ok=True)
    if a.do == "final":
        frozen = a.out / "frozen.json"
        code = {str(p.relative_to(HERE)).replace("\\", "/"): hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest() for p in sorted(HERE.rglob("*.py"))}  # fmt: skip
        now = {"weights": {p: hashlib.sha256(f.read_bytes()).hexdigest() for p, f in models.items()}, "code": code, "marks": marks, "fps": a.fps, "quick": quick}  # fmt: skip
        if frozen.exists() and json.loads(frozen.read_text()) != now:
            raise SystemExit("the player changed after the final began: that is not allowed")  # fmt: skip
        frozen.write_text(json.dumps(now, indent=1))
    log = a.out / "matches.jsonl"
    rows = [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []
    if any(
        r.get("marks", marks) != marks
        or r.get("fps", 10) != a.fps
        or r.get("quick", False) != quick
        for r in rows
    ):
        raise SystemExit(
            "this folder holds matches with other settings: take a new one"
        )
    done = {(r["map"], r["game"], r["player"]) for r in rows}
    for g, arena, side in schedule(maps, games):
        for player in players:
            if (arena, g, player) in done:
                continue
            if why := gentle.unsafe(*gentle.power()):
                raise SystemExit(f"stopped: {why}")
            gentle.rest()
            r = {"game": g, "fps": a.fps, "quick": quick, **match(arena, side, player, models, a.out / "match", minutes, g, marks, a.fps, quick), **({"marks": marks} if player in OURS else {})}  # fmt: skip
            rows.append(r)
            with log.open("a") as f:
                f.write(json.dumps(r) + "\n")
            print(json.dumps(r), flush=True)
    for p in players:
        if p in OURS and set(SIMPLE) <= set(players):
            print(json.dumps({"player": p, **verdict(rows, p)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
