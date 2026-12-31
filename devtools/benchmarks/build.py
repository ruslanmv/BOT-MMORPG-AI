"""Build the public AI benchmark list (docs/benchmarks/results.json) from evidence that already exists (dev only).

Nothing here is typed by hand: every number is read from a result file, the Game Library catalog or the bot-arena
registry, and every entry points back to its evidence. Results that our publishing rules do not allow are left out of
the public file (devtools/next_games/rights.py: only games that are free to publish for, unless the result is already
in the public Game Library). Rebuilding from the same files gives the same output (no dates, sorted).

  python devtools/benchmarks/build.py            # writes docs/benchmarks/results.json, prints what was left out
  python devtools/benchmarks/build.py --check    # fails if the file is not up to date (CI-friendly)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "benchmarks" / "results.json"
sys.path.insert(0, str(ROOT / "devtools" / "next_games"))

VERDICTS = ("passed", "failed", "improving", "blocked")
ALIASES = {
    "wesnoth": "wesnoth-picker",
    "luxai-s3": "lux-ai-s3-bot",
}  # bot-arena id -> Game Library id
RIGHTS_TITLE = {
    "Luanti": "Luanti (Minetest)",
    # Block Assault (CS:MT) runs on Luanti; game LGPL-2.1, guns CC BY-SA 4.0 (docs/luanti-shooter-task.md): open like Luanti
    "Luanti (Block Assault)": "Luanti (Minetest)",
}  # our game name -> the Game Scout registry title
FRIENDLY = {  # network names -> words a player understands (the technical name stays in the details)
    "mnv3": "Picture player",
    "mnv3_tcn": "Picture player with memory",
    "effnet_lstm": "Big picture player with memory",
}
GOOD = "distribution_eligible"


def _rights():
    """Game title -> rights category, from the Game Scout registry (built by registry.py from rights.py)."""
    reg = json.loads(
        (ROOT / "devtools/next_games/registry.json").read_text(encoding="utf-8")
    )
    games = reg["games"] if isinstance(reg, dict) else reg
    return {
        g["title"]: (g.get("rights") or {}).get("category", "research_only")
        for g in games
    }


def _arena_title(task_id: str) -> str | None:
    import registry

    for title, tid in registry.TASK.items():
        if tid == task_id:
            return title
    return None


def _verdict_of(status: str) -> str:
    s = status.lower()
    if s.startswith("pass"):
        return "passed"
    if s.startswith("fail"):
        return "failed"
    if s.startswith("blocked"):
        return "blocked"
    return "improving"  # design, paused, tuning: not finished yet


def from_catalog(cat=None):
    """Use the public Game Library snapshot, including its standalone packages."""
    if cat is None:
        cat = json.loads(
            (ROOT / "docs/games/catalog.json").read_text(encoding="utf-8")
        )["games"]
    out = []
    for g in cat:
        if (
            g.get("kind") == "experiment"
        ):  # a failed test with a video: its result comes from its own files (finals)
            continue
        if g.get("standalone") and not g.get("listed"):
            continue
        v = g.get("verdict") or {}
        media = [
            m
            for m in g.get("media", [])
            if m.get("kind") in ("evidence", "tutorial", "play")
        ]
        out.append({
            "id": g["id"], "game": g["title"].split(" (")[0], "agent": g["title"], "source": "game-library",
            "method": "hybrid" if "Hybrid" in g.get("tags", []) else ("bot (rules)" if "Bot" in g.get("tags", []) else "learned AI"),
            "verdict": "passed", "headline": v.get("headline") or g.get("score_line", ""),
            "detail": v.get("detail") or g.get("score_line", ""), "note": v.get("note", ""),
            "what_it_does": g.get("card_line", ""), "maturity": {"public": "ready", "dev": "test world"}.get(g.get("audience"), "research"),
            "playable": "Runnable" in (g.get("badge") or "") or bool(g.get("standalone") and g.get("kind") == "runnable"),
            "download": (g.get("links") or {}).get("ai"), "game_link": (g.get("links") or {}).get("game"),
            "cover": g.get("cover"), "video": None if g.get("needs_review") else (media[0]["src"] if media else None),
            "evidence": {"library": f"games.html#game={g['id']}"},
        })  # fmt: skip
    return out


def from_arena(covered: set, rights: dict, left_out: list):
    """Bot-arena tasks that are not in the Game Library yet (failures and unfinished work included)."""
    tasks = json.loads(
        (ROOT / "devtools/bot_arena/tasks.json").read_text(encoding="utf-8")
    )["tasks"]
    out = []
    for t in tasks:
        if f"{t['id']}-bot" in covered or ALIASES.get(t["id"]) in covered:
            continue
        title = _arena_title(t["id"]) or t.get("game") or t.get("title", t["id"])
        cat = rights.get(title, "research_only")
        if cat != GOOD:
            left_out.append((t["id"], f"rights: {cat}"))
            continue
        out.append({
            "id": t["id"], "game": t.get("game") or t.get("title", t["id"]), "agent": "our bot", "source": "bot-arena",
            "method": "bot (rules)", "verdict": _verdict_of(t["status"]), "headline": t["status"].split(";")[0][:120],
            "detail": t["status"], "note": "", "what_it_does": t.get("kind", ""), "maturity": "research",
            "playable": False, "download": None, "game_link": None, "cover": None, "video": None,
            "evidence": {"rule_and_log": t.get("doc"), "data": t.get("data")},
        })  # fmt: skip
    return out


def _count(path: Path, key: str) -> tuple:
    """(how many rows have `key` true, how many rows). Summary lines without a seed are not games."""
    rows = [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    rows = [r for r in rows if r.get("seed") is not None]
    return sum(1 for r in rows if r.get(key) is True), len(rows)


def from_finals():
    """One-time final tests that live in their own result files (read here, never copied by hand)."""
    out = []
    # TORCS racing driver v2
    t = json.loads(
        (ROOT / "docs/torcs-results/v2/final.json").read_text(encoding="utf-8")
    )
    out.append({"id": "torcs-driver-v2", "game": "TORCS", "agent": "racing driver v2", "method": "hybrid (code + evolved network)",
                "verdict": "passed" if t["verdict"] == "PASS" else "failed",
                "headline": f"{t['faster_than_untrained']} of {t['tracks']} tracks faster than before practice",
                "detail": f"finished {t['finished']} of {t['tracks']}; beat 3 of 4 built-in drivers on {t['game_tracks_beating_3_of_4']} of 7 game tracks and {t['new_tracks_beating_3_of_4']} of 20 new ones; the rule needed all {t['tracks']} faster",
                "evidence": {"rule_and_log": "docs/torcs-task.md", "data": "docs/torcs-results/v2/final.json"}})  # fmt: skip
    # Luanti wood player
    w = json.loads(
        (ROOT / "docs/luanti-wood-results/verdict.json").read_text(encoding="utf-8")
    )
    n = len(
        (ROOT / "docs/luanti-wood-results/results-ai.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    )
    out.append({"id": "luanti-wood", "game": "Luanti", "agent": "wood player", "method": "hybrid (learned eyes + rules)",
                "verdict": "passed" if w["verdict"] == "PASS" else "failed",
                "headline": f"{w['ai']['success']} of {n} new worlds: 4 logs in 2 minutes",
                "detail": f"simple players: walk-and-punch {w['punch']['success']}, random {w['random']['success']}",
                "evidence": {"rule_and_log": "docs/luanti-wood-task.md", "data": "docs/luanti-wood-results/verdict.json"}})  # fmt: skip
    # Beyond All Reason Tank Commander (the Studio's bot)
    bar = ROOT / "devtools/bar_commander/final"
    if (bar / "ours.jsonl").exists():
        won, n = _count(bar / "ours.jsonl", "won")
        base, _ = _count(bar / "comparison.jsonl", "won")
        out.append({"id": "bar-tank-commander", "game": "Beyond All Reason", "agent": "Tank Commander", "method": "bot (rules + numbers learned from practice)",
                    "verdict": "passed" if won >= 12 and won > base else "failed",
                    "headline": f"won {won} of {n} new wars against the game's medium AI",
                    "detail": f"the same bot with its first hand-chosen numbers won {base} of {n}; one map, one opponent level",
                    "evidence": {"rule_and_log": "docs/bar-commander-task.md", "data": "devtools/bar_commander/final/"}})  # fmt: skip
    # Veloren picture walk (the PC worker's final, written in its task page)
    doc = (ROOT / "docs/veloren-picture-walk-task.md").read_text(encoding="utf-8")
    m = re.search(r"FINAL, played once: (PASS|FAIL)\.\*\* Network (\d+) of (\d+).*?hold W (\d+) of \d+,\s*fixed turn (\d+) of \d+", doc, re.S)  # fmt: skip
    if m:
        out.append({"id": "veloren-picture-walk", "game": "Veloren", "agent": "picture walker", "method": "learned AI (picture only)",
                    "verdict": "passed" if m.group(1) == "PASS" else "failed",
                    "headline": f"{m.group(2)} of {m.group(3)} walks reached the goal on one route",
                    "detail": f"one 350 m route it learned; hold-W {m.group(4)}, fixed turn {m.group(5)}. Not tested on new routes yet",
                    "evidence": {"rule_and_log": "docs/veloren-picture-walk-task.md"}})  # fmt: skip
    # Veloren picture walk, lesson 5 (the longer route that only goes forward)
    m5 = re.search(r"Final of lesson 5: (PASSED|FAILED)[^*]*\*\*.*?Of (\d+) starts: our network (\d+), hold W (\d+), fixed turn (\d+)", doc, re.S)  # fmt: skip
    if m5:
        out.append({"id": "veloren-picture-walk-long", "game": "Veloren", "agent": "picture walker (longer route)", "method": "learned AI (picture only)",
                    "verdict": "passed" if m5.group(1) == "PASSED" else "failed",
                    "headline": f"{m5.group(3)} of {m5.group(2)} walks reached the goal on a 73-second route",
                    "detail": f"learned from 8 teacher walks; hold-W {m5.group(4)}, fixed turn {m5.group(5)}. One route; nothing fights back",
                    "evidence": {"rule_and_log": "docs/veloren-picture-walk-task.md"}})  # fmt: skip
    # Luanti shooter (the Studio's team shooter): rule in docs/luanti-shooter-task.md
    ls = ROOT / "docs/luanti-shooter-results"
    if (ls / "results-ai.jsonl").exists():

        def rows(name):
            return [
                json.loads(x)
                for x in (ls / name).read_text(encoding="utf-8").splitlines()
                if x.strip()
            ]

        ai, blind, rnd = (
            rows("results-ai.jsonl"),
            rows("results-colour-blind.jsonl"),
            rows("results-random.jsonl"),
        )
        games = sum(r["enemies_down"] >= 1 for r in ai)
        he, hf = sum(r["hits_enemy"] for r in ai), sum(r["hits_friend"] for r in ai)
        bhe, bhf = (
            sum(r["hits_enemy"] for r in blind),
            sum(r["hits_friend"] for r in blind),
        )
        ok = (games >= 14 and he >= 0.9 * max(he + hf, 1) and sum(r["enemies_down"] for r in ai) > sum(r["enemies_down"] for r in rnd)
              and hf / max(he + hf, 1) < bhf / max(bhe + bhf, 1))  # fmt: skip
        out.append({"id": "luanti-shooter", "game": "Luanti (Block Assault)", "agent": "team shooter", "method": "hybrid (learned eyes + rules)",
                    "verdict": "passed" if ok else "failed",
                    "headline": f"an enemy down in {games} of {len(ai)} new games (14 needed)",
                    "detail": f"friends down: {sum(r['friends_down'] for r in ai)}; colour-blind twin: {sum(r['enemies_down'] >= 1 for r in blind)} games but {sum(r['friends_down'] for r in blind)} friends down",
                    "video": "https://huggingface.co/datasets/ruslanmv/bot-mmorpg-ai-videos/resolve/main/tutorials/autoteach-luanti-shooter/tutorial-16x9.mp4",
                    "evidence": {"rule_and_log": "docs/luanti-shooter-task.md", "data": "docs/luanti-shooter-results/"}})  # fmt: skip
    # Flare quest, step 1 (accept the quest)
    fq = ROOT / "docs/flare-quest-results"
    if (fq / "m1-v2-student.jsonl").exists():
        ok, n = _count(fq / "m1-v2-student.jsonl", "accepted")
        rep, _ = _count(fq / "m1-v2-replay.jsonl", "accepted")
        out.append({"id": "flare-quest-m1", "game": "Flare", "agent": "quest student (step 1)", "method": "learned AI (picture only)",
                    "verdict": "passed" if ok >= 6 and ok > rep else "failed",
                    "headline": f"accepted the quest in {ok} of {n} runs",
                    "detail": f"blind replay of a lesson: {rep}; the rule needed at least 6 and more than replay. It has no memory yet",
                    "evidence": {"rule_and_log": "docs/flare-quest-v2.md", "data": "docs/flare-quest-results/"}})  # fmt: skip
    crafter = ROOT / "docs/crafter-results/summary.json"
    if crafter.is_file():
        report = json.loads(crafter.read_text(encoding="utf-8"))
        scores = report["scores"]
        hybrid = scores["hybrid"]
        out.append(
            {
                "id": "crafter-play",
                "game": "Crafter",
                "agent": "First wooden pickaxe",
                "method": "hybrid (learned tiles, inventory and fixed planner)",
                "verdict": "passed" if report["verdict"] == "PASS" else "failed",
                "headline": f"crafted a pickaxe in {hybrid['successes']} of {len(report['seeds'])} worlds",
                "detail": f"Blind gatherer {scores['blind']['successes']}, random {scores['random']['successes']}. Up to 300 actions per world.",
                "note": "One crafting task. No claim about long-term survival.",
                "evidence": {
                    "rule_and_log": "docs/crafter-play.md",
                    "data": "docs/crafter-results/summary.json",
                },
            }
        )
    # Mission Manager (our own test world)
    for name in ("bench-v2-early.json", "bench.json"):
        p = ROOT / "docs/mission-results" / name
        if not p.exists():
            continue
        res = json.loads(p.read_text(encoding="utf-8"))["results"]
        rnd = res.get("random", {})
        for player, r in res.items():
            if player in ("teacher", "random"):
                continue
            kinds = {k: r[k]["completion_rate"] for k in ("farm", "fight", "travel")}
            ok = [
                k
                for k, v in kinds.items()
                if v >= 0.6 and v - rnd.get(k, {}).get("completion_rate", 0) >= 0.3
            ]
            base = player.replace("-v2", "")
            ver = "v2" if "v2" in player else "v1"
            out.append({"id": f"mission-{player}", "game": "Mission world (ours)", "agent": f"{FRIENDLY.get(base, base)} {ver}",
                        "what_it_does": "Farms herbs, fights monsters and walks to flags in our own little MMORPG world, from the picture only.",
                        "note": f"network: {base}",
                        "method": "learned AI (picture only)", "verdict": "passed" if ok else "failed",
                        "headline": "passes " + ", ".join(ok) if ok else f"{r['all']['completion_rate']:.0%} of 180 missions",
                        "detail": "farm {farm:.0%}, fight {fight:.0%}, travel {travel:.0%}; the rule: at least 60 % and 30 points above random, per kind".format(**kinds),
                        "evidence": {"rule_and_log": "docs/ai-mission-manager.md", "data": f"docs/mission-results/{name}"}})  # fmt: skip
    for e in out:
        e.setdefault("source", "final-test")
        e.update(
            {
                k: e.get(k)
                for k in (
                    "note",
                    "what_it_does",
                    "maturity",
                    "playable",
                    "download",
                    "game_link",
                    "cover",
                    "video",
                )
            }
        )
        e["note"] = e["note"] or ""
        e["what_it_does"] = e["what_it_does"] or ""
        e["maturity"] = e["maturity"] or "research"
        e["playable"] = bool(e["playable"])
    return out


def build():
    rights, left_out = _rights(), []
    catalog = json.loads(
        (ROOT / "docs/games/catalog.json").read_text(encoding="utf-8")
    )["games"]
    lib = from_catalog(catalog)
    by_id = {e["id"]: e for e in lib}
    standalone = {g["id"] for g in catalog if g.get("standalone")}
    covered = set(by_id)
    finals = []
    for e in from_finals():
        if e["id"] in covered:
            # Preserve the measured result when a standalone player is released.
            card = by_id[e["id"]]
            if e["id"] in standalone:
                card["evidence"].update(e["evidence"])
                for key in (
                    "game",
                    "agent",
                    "method",
                    "verdict",
                    "headline",
                    "detail",
                    "note",
                ):
                    if e.get(key):
                        card[key] = e[key]
            continue
        title = RIGHTS_TITLE.get(e["game"], e["game"])
        cat = rights.get(
            title, GOOD if e["game"] == "Mission world (ours)" else "research_only"
        )
        if cat != GOOD:
            left_out.append((e["id"], f"rights: {cat}"))
        else:
            finals.append(e)
    entries = lib + from_arena(covered, rights, left_out) + finals
    order = {v: i for i, v in enumerate(VERDICTS)}
    entries.sort(key=lambda e: (order[e["verdict"]], e["game"].lower(), e["id"]))
    data = {
        "schema": "benchmark-results.v1",
        "about": "Every AI result we may publish, read from existing evidence by devtools/benchmarks/build.py. "
        "Each result belongs to its own game and test; results of different games are never added up into one score.",
        "counts": {v: sum(e["verdict"] == v for e in entries) for v in VERDICTS},
        "entries": entries,
    }
    return data, left_out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    data, left_out = build()
    text = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
    if a.check:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("up to date" if same else "OUT OF DATE: run devtools/benchmarks/build.py")
        return 0 if same else 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(
        json.dumps(
            {"entries": len(data["entries"]), **data["counts"], "left_out": left_out}
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
