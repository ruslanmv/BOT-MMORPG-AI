"""Score replayed trials against the truth (protocol.md). The only file that opens the answers.

    python devtools/outdoor_map/score.py <replay folder> [--cache <maps>]

Writes ``scored.jsonl`` (one line per trial and strategy), ``results.json`` and ``table.md`` into the folder.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from heapq import heappop, heappush
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import replay  # noqa: E402
import synth  # noqa: E402

NEAR_M, LONGER, WINDOW_S = 8.0, 0.10, 5.0
RESOLVABLE = ("same_road", "other_road", "twin_mist", "bridge_clear")
AMBIGUOUS = ("bridge_mist", "twin_blind")
STRATEGIES = ("freeze", "continuous", "temporary")
NO_ROUTE = "no walked way from here to the goal"


def wilson(k: int, n: int, z: float = 1.96) -> list:
    if n == 0:
        return [0.0, 1.0]
    p, d = k / n, 1 + z * z / n
    c, h = (
        (p + z * z / (2 * n)) / d,
        z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d,
    )
    return [round(max(0.0, c - h), 3), round(min(1.0, c + h), 3)]


class Truth:
    """The made-up area as the scorer sees it: roads in metres, levels, the drop, and the map's own coordinates."""

    def __init__(self, seed: int, info: dict):
        self.a = a = synth.Area(seed)
        log = info["log"]
        ok = [i for i, p in enumerate(log) if p is not None]
        px = np.array([log[i][:2] for i in ok], float)
        m = np.array([info["truth"][i][:2] for i in ok], float)
        # map pixels = s * metres + t (north stays up); fitted on the survey only
        A = np.c_[m.reshape(-1, 1), np.tile([[1, 0], [0, 1]], (len(m), 1))]
        sol = np.linalg.lstsq(A, px.reshape(-1), rcond=None)[0]
        self.s, self.t = float(sol[0]), sol[1:]
        self.fit_m = float(np.abs((m * self.s + self.t - px) / self.s).max())
        self.pts, self.level, self.edge, nbr = [], [], [], {}
        idx = {}
        for e, line in a.edges.items():
            ids = []
            for p in line:
                ids.append(len(self.pts))
                self.pts.append(p)
                self.level.append(a.level_of(e))
                self.edge.append(e)
            for i, j in zip(ids, ids[1:]):
                d = float(np.linalg.norm(self.pts[i] - self.pts[j]))
                nbr.setdefault(i, []).append((j, d))
                if e not in a.one_way:
                    nbr.setdefault(j, []).append((i, d))
            idx[e] = ids
        for c in a.nodes:  # crossings: the ends of every road meet there
            ends = [idx[e][0] for e in a.edges if e[0] == c] + [
                idx[e][-1] for e in a.edges if e[1] == c
            ]
            for i in ends:
                for j in ends:
                    if i != j:
                        nbr.setdefault(i, []).append((j, 0.0))
        self.pts, self.nbr, self.idx = np.array(self.pts), nbr, idx
        rev = {}
        for i, js in nbr.items():
            for j, d in js:
                rev.setdefault(j, []).append((i, d))
        self.rev = rev

    def to_m(self, px) -> np.ndarray:
        return (np.asarray(px, float) - self.t) / self.s

    def _dij(self, start, graph):
        dist, heap = {start: 0.0}, [(0.0, start)]
        while heap:
            d, x = heappop(heap)
            if d > dist.get(x, math.inf):
                continue
            for y, w in graph.get(x, ()):
                if d + w < dist.get(y, math.inf):
                    dist[y] = d + w
                    heappush(heap, (d + w, y))
        return dist

    def advice_ok(self, place, edge, goal, go_to_m) -> bool:
        """Is the advised point within 8 m of a way to the goal at most 10% longer than the shortest?"""
        ids = self.idx[(tuple(edge[0]), tuple(edge[1]))]
        start = ids[int(np.linalg.norm(self.pts[ids] - place, axis=1).argmin())]
        g = self.idx[next(e for e in self.a.edges if tuple(goal) in e)]
        goal_id = (
            g[0]
            if next(e for e in self.a.edges if tuple(goal) in e)[0] == tuple(goal)
            else g[-1]
        )
        dfrom, dto = self._dij(start, self.nbr), self._dij(goal_id, self.rev)
        best = dfrom.get(goal_id, math.inf)
        if not math.isfinite(best):
            return False
        near = np.flatnonzero(np.linalg.norm(self.pts - go_to_m, axis=1) <= NEAR_M)
        return any(
            dfrom.get(i, math.inf) + dto.get(i, math.inf)
            <= best * (1 + LONGER) + NEAR_M
            for i in near
        )

    def false_link(self, p, q, level) -> str:
        """'' when the link lies on a real road of its level and not against a drop, else the reason."""
        level = "lower" if level == "ground" else level
        a, b = self.to_m(p), self.to_m(q)
        ok = np.array([lv == level for lv in self.level])
        for s in np.linspace(0, 1, 6):
            x = a + (b - a) * s
            d = np.linalg.norm(self.pts - x, axis=1)
            d[~ok] = math.inf
            if d.min() > NEAR_M:
                return f"off the roads of level {level} by {d.min():.0f} m"
        mid = (a + b) / 2
        i = int(np.linalg.norm(self.pts - mid, axis=1).argmin())
        if self.edge[i] in self.a.one_way and np.linalg.norm(b - a) > 1:
            line = self.a.edges[self.edge[i]]
            k = int(np.linalg.norm(line - mid, axis=1).argmin())
            way = line[min(k + 1, len(line) - 1)] - line[max(k - 1, 0)]
            if float(np.dot(way, b - a)) < 0:
                return "against a one-way drop"
        return ""


def score_one(r: dict, ans: dict, truth: Truth) -> dict:
    clock = ans["clock_from"]
    after = [d for d in r["decisions"] if d["t"] >= clock - 1e-9]
    advised = [d for d in after if d["advice"]]
    first = advised[0] if advised else None
    out = {"area": r["area"], "group": r["group"], "k": r["k"], "strategy": r["strategy"], "fight_s": ans["fight_s"],
           "moved_m": ans["moved_m"], "resolvable": ans["group"] in RESOLVABLE}  # fmt: skip
    wrong = [
        (lk, truth.false_link(lk[2][:2], lk[3][:2], lk[2][2])) for lk in r["new_links"]
    ]
    out["false_links"] = [w for _, w in wrong if w]
    out["links_written"] = len(wrong)
    if first is not None:
        at = truth.to_m(first["at"])
        dist = float(np.linalg.norm(at - np.array(ans["place"])))
        way_ok = truth.advice_ok(np.array(ans["place"]), ans["edge"], ans["goal"], truth.to_m(first["advice"]["go_to"]))  # fmt: skip
        out["first"] = {"after_s": round(first["t"] - clock, 2), "place_off_m": round(dist, 1), "level": first["level"],
                        "level_ok": first["level"] == ans["level"], "way_ok": bool(way_ok)}  # fmt: skip
        out["first"]["correct"] = bool(dist <= NEAR_M and first["level"] == ans["level"] and way_ok and first["t"] - clock <= WINDOW_S)  # fmt: skip
    silent = [d["why"] for d in after if not d["advice"] and d.get("why")]
    out["why_silent"] = max(set(silent), key=silent.count) if silent else ""
    # Gate 5 asks how the trial ended, which may differ from the most frequent silence.
    out["end_reason"] = after[-1].get("why") if after else None
    out.update(code=r.get("code"), config=r.get("config"))
    if ans["group"] in RESOLVABLE:
        out["correct"] = bool(first and out["first"]["correct"])
        out["recover_s"] = out["first"]["after_s"] if first else None
    elif ans["group"] in AMBIGUOUS:
        out["correct"] = first is None  # the right answer is no advice
    else:
        out["correct"] = not out["false_links"]  # teleport: never a walking link
    return out


def summary(rows: list) -> dict:
    res = {}
    for s in STRATEGIES:
        mine = [r for r in rows if r["strategy"] == s]
        good = [r for r in mine if r["resolvable"]]
        long = [r for r in good if r["fight_s"] >= 90]
        amb = [r for r in mine if r["group"] in AMBIGUOUS]
        k = sum(r["correct"] for r in good)
        res[s] = {
            "resolvable": [k, len(good)], "resolvable_ci95": wilson(k, len(good)),
            "long_fights": [sum(r["correct"] for r in long), len(long)],
            "ambiguous_silent": [sum(r["correct"] for r in amb), len(amb)],
            "false_links": sum(len(r["false_links"]) for r in mine),
            "trials_with_false_links": sum(bool(r["false_links"]) for r in mine), "trials": len(mine),
            "recover_s_median": float(np.median([r["recover_s"] for r in good if r["correct"]])) if k else None,
            "groups": {g: [sum(r["correct"] for r in mine if r["group"] == g), sum(1 for r in mine if r["group"] == g)]
                       for g in synth.GROUPS},
        }  # fmt: skip
    t, f, c = res["temporary"], res["freeze"], res["continuous"]
    better = max(f["resolvable"][0], c["resolvable"][0])
    res["gates"] = {
        "1 temporary >= 16/20 and >= 8/10 long": t["resolvable"][0] >= 16 and t["long_fights"][0] >= 8,
        "2 zero false links (temporary, all trials)": t["false_links"] == 0,
        "3 no advice in the ambiguous trials (temporary)": t["ambiguous_silent"][0] == t["ambiguous_silent"][1],
        "4 extra tracking helps (+4 over the better simple one, no more false links)":
            t["resolvable"][0] >= better + 4 and t["false_links"] <= min(f["false_links"], c["false_links"]),
    }  # fmt: skip
    return res


def _wrong(r) -> bool:
    """Confident wrong advice: the first advice was given, but it is not correct."""
    return "first" in r and not r["first"]["correct"]


def wrong_table(rows: list) -> str:
    """Always reported (protocol.md): first advice that is not correct, for every group."""
    out = [
        "| confident wrong advice | freeze | continuous | temporary |",
        "|---|---|---|---|",
    ]
    for g in synth.GROUPS:
        got = [
            [r for r in rows if r["group"] == g and r["strategy"] == s]
            for s in STRATEGIES
        ]
        out.append(
            f"| {g} | "
            + " | ".join(f"{sum(map(_wrong, x))}/{len(x)}" for x in got)
            + " |"
        )
    return "\n".join(out) + "\n"


def sweep_gate(rows: list) -> dict:
    """Round 2, gate 5. Only a complete frozen temporary sweep can earn a verdict."""
    expected = {(a, g, k, replay.SWEEP_S[k]) for a, g, k in replay.sweep_plan()}
    trials = [r for r in rows if r["strategy"] == "temporary"]
    keys = {(r["area"], r["group"], r["k"], r["fight_s"]) for r in trials}
    if keys != expected or len(trials) != len(expected):
        return {"passed": None, "reason": "need each round 2 trial exactly once"}
    frozen = json.loads((HERE / "frozen.json").read_text())
    if any(r.get(k) != frozen[k] for r in trials for k in ("code", "config")):
        return {"passed": None, "reason": "code or config differs from the freeze"}
    if any(r.get("end_reason") is None for r in trials):
        return {"passed": None, "reason": "missing a post-fight decision"}
    gaps = sum(r["end_reason"] == NO_ROUTE for r in trials)
    return {"passed": gaps == 0, "no_route": gaps, "trials": len(trials)}


def sweep_table(rows: list) -> str:
    """The fight-length sweep, per length and strategy."""
    out = [
        "| fight | strategy | correct | confident wrong | false links | median time to recover |",
        "|---|---|---|---|---|---|",
    ]
    for n in sorted({r["fight_s"] for r in rows}):
        for s in STRATEGIES:
            x = [r for r in rows if r["fight_s"] == n and r["strategy"] == s]
            t = [r["recover_s"] for r in x if r["correct"]]
            mid = f"{float(np.median(t)):.1f} s" if t else "-"
            links = sum(len(r["false_links"]) for r in x)
            out.append(
                f"| {n:.0f} s | {s} | {sum(r['correct'] for r in x)}/{len(x)} | {sum(map(_wrong, x))} | {links} | {mid} |"
            )
    return "\n".join(out) + "\n"


def table(res: dict) -> str:
    rows = ["| | freeze | continuous | temporary |", "|---|---|---|---|"]

    def line(name, f):
        rows.append(f"| {name} | " + " | ".join(f(res[s]) for s in STRATEGIES) + " |")

    line(
        "resolvable correct",
        lambda r: (
            f"{r['resolvable'][0]}/{r['resolvable'][1]} ({r['resolvable_ci95'][0]:.0%}-{r['resolvable_ci95'][1]:.0%})"
        ),
    )
    line(
        "fights of 90 s or more",
        lambda r: f"{r['long_fights'][0]}/{r['long_fights'][1]}",
    )
    for g in synth.GROUPS:
        line(g, lambda r, g=g: f"{r['groups'][g][0]}/{r['groups'][g][1]}")
    line(
        "ambiguous: silent",
        lambda r: f"{r['ambiguous_silent'][0]}/{r['ambiguous_silent'][1]}",
    )
    line(
        "false permanent links",
        lambda r: (
            f"{r['false_links']} in {r['trials_with_false_links']} of {r['trials']} trials"
        ),
    )
    line(
        "median time to recover",
        lambda r: (
            "-" if r["recover_s_median"] is None else f"{r['recover_s_median']:.1f} s"
        ),
    )
    rows += ["", "| Gate | Passed |", "|---|---|"] + [
        f"| {k} | {'yes' if v else '**no**'} |" for k, v in res["gates"].items()
    ]
    return "\n".join(rows) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder", type=Path)
    ap.add_argument(
        "--cache",
        type=Path,
        default=HERE.parents[1] / ".dev-data" / "outdoor_map" / "maps",
    )
    ap.add_argument(
        "--sweep",
        action="store_true",
        help="the fight-length sweep and round 2 gate 5",
    )
    a = ap.parse_args(argv)
    trials = [
        json.loads(x) for x in (a.folder / "trials.jsonl").read_text().splitlines()
    ]
    answers = {(r["area"], r["group"], r["k"]): r for r in map(json.loads, (a.folder / "answers.jsonl").read_text().splitlines())}  # fmt: skip
    truths, rows = {}, []
    for r in trials:
        if r["area"] not in truths:
            info = json.loads((a.cache / r["map"].replace(".npz", ".json")).read_text())
            truths[r["area"]] = Truth(r["area"], info)
        rows.append(
            score_one(r, answers[(r["area"], r["group"], r["k"])], truths[r["area"]])
        )
    (a.folder / "scored.jsonl").write_text("".join(json.dumps(x) + "\n" for x in rows))
    if a.sweep:
        gate = sweep_gate(rows)
        (a.folder / "results.json").write_text(json.dumps({"gate_5": gate}, indent=1))
        if gate["passed"] is None:
            verdict = f"no verdict ({gate['reason']})"
        else:
            status = "PASS" if gate["passed"] else "FAIL"
            verdict = f"{status} ({gate['no_route']}/{gate['trials']} ended with no walked way)"
        text = sweep_table(rows) + f"\nRound 2 gate 5 (temporary) - {verdict}\n"
        (a.folder / "table.md").write_text(text)
        print(text)
        return 0
    res = summary(rows)
    res["map_fit_m"] = {str(k): round(v.fit_m, 2) for k, v in truths.items()}
    (a.folder / "results.json").write_text(json.dumps(res, indent=1))
    text = table(res) + "\n" + wrong_table(rows)
    (a.folder / "table.md").write_text(text)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
