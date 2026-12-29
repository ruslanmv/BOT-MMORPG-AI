"""Play package for the neural football player (play-package.v1, controller ``learned``).

    python3 devtools/play/gfootball_play_package.py --net stage2-dagger4.pt --video final-net-hard-7005.mp4 --out D
Repackages the frozen network unchanged (sha256 checked against the task doc), checks it loads through
export.load_bundle (hash + weights_only), counts the verdict from the saved final matches and writes the card.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(REPO / "src"),
    str(REPO / "devtools" / "play"),
    str(REPO / "devtools" / "gfootball"),
]

from package import build_package  # noqa: E402

import neural_verdict as nv  # noqa: E402

FROZEN = "2455bbca6bf00df9439831df8e45f0c5cb92422171059aeb54d7eac71985b285"
RES = REPO / "docs" / "gfootball-neural-results"


def sha256(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def card(v: dict, rows: dict) -> str:
    return f"""---
title: "Google Research Football: a neural network that plays (runnable)"
game_name: "Google Research Football"
game_genre: sports
summary: "Runnable learned player: a small neural network reads the game's numbers and picks every action."
score: "won {v["net_easy_wins"]}/20 new matches vs easy; +{v["net_medium_gd"]} goals vs medium; +{v["net_hard_gd"]} vs hard"
license: apache-2.0
tags:
  - game-ai
  - bot-mmorpg-ai
  - autoteach
  - research
  - sports
  - recommended
---
# 🎮 AutoTeach · Google Research Football: a neural network that plays (runnable)

> 🎮 **Runnable:** this AI really plays the game by itself.
> 🧠 It is a **trained neural network** (learned): it picks every action alone, with no hand-written rules.
> ✅ Recommended: a good-looking free game.

Game: **[Google Research Football](https://github.com/google-research/football)** (Apache-2.0), full 11 vs 11 match
against the game's own AI. The game is not included here; get it from its official page.

**How it learned:** it copied our hand-written player v6 on 120 practice matches, then four DAgger rounds: the network
played, v6 said what it would have done, and it learned from its own mistakes. Practice from goals (PPO) was tried
twice and did not help, so it is not in this network. It reads the game's numbers (players, ball, who has it, game
mode, held keys), not the picture. It controls the player nearest the ball; the game moves the other ten.

## Score: the final test (run once, 20 new matches per level, seeds 7001-7020)

| Level | This network | Its teacher v6 (hand-written), same matches |
|---|---|---|
| easy | **{rows["net"]["easy"]}** | {rows["v6"]["easy"]} |
| medium | **{rows["net"]["medium"]}** | {rows["v6"]["medium"]} |
| hard | **{rows["net"]["hard"]}** | {rows["v6"]["hard"]} |

**Verdict: {v["verdict"]}** (rule written before training: at least 14 of 20 wins vs easy and a goal difference above 0
vs medium). **Better than its teacher? No** (rule: at least 10 more goals of difference over medium + hard; it got
{v["net_medium_gd"] + v["net_hard_gd"]:+d} vs {v["v6_medium_gd"] + v["v6_hard_gd"]:+d}). It plays about as well as v6.

## Files

- `model.pth` + `student_manifest.json`: the frozen network (sha256 `{FROZEN[:16]}…`), loads with `weights_only=True`.
- `play_manifest.json`: play-package.v1, the verdict and every final match.
- `final-test/*.jsonl`: the 120 final matches (network and v6). `evidence.mp4`: final match hard 7005 (3:0), replayed
  by the engine and drawn from its positions.
- Re-run: see `play_manifest.json` (`rerun`). Doc: `docs/gfootball-neural-task.md` in BOT-MMORPG-AI.
"""


def main(argv=None) -> int:
    import torch

    from bot_mmorpg.plugins.ai_training import export as ex

    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--net", required=True)
    p.add_argument("--video", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    if sha256(Path(a.net)) != FROZEN:
        raise SystemExit(
            "this is not the frozen network of docs/gfootball-neural-task.md"
        )
    net_rows, v6_rows = (
        nv.load(str(RES / "final-network.jsonl")),
        nv.load(str(RES / "final-v6.jsonl")),
    )
    v = nv.verdict(net_rows, v6_rows)
    if v["verdict"] != "PASS":
        raise SystemExit(f"the saved final does not pass its rule: {v}")
    out = Path(a.out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    state = torch.load(a.net, map_location="cpu", weights_only=True)
    torch.save({"model_state_dict": state}, out / "model.pth")
    man = {
        "bundle_version": 1, "architecture": "gfootball_mlp", "weights_file": "model.pth",
        "weights_sha256": sha256(out / "model.pth"), "frozen_network_sha256": FROZEN,
        "game_id": "google-research-football", "task": "play a full match against the game's AI (the active player)",
        "preprocessing": {"input": "simple115v2 (fixed positions) + 10 sticky-action flags", "n_inputs": 125},
        "label_schema": {"type": "single_label", "classes": [str(i) for i in range(19)],
                         "meaning": "Google Research Football default action set (19 actions), argmax"},
        "intended_use": "offline play of Google Research Football (free, Apache-2.0) on your own PC",
        "model_id": "autoteach-gfootball-neural-v1", "dataset_id": "gfb-neural-dagger4", "split_id": "gfb-seeds",
        "task_id": "football-match", "mode": "learned", "parent_model_id": None, "plan_hash": None,
        "label_provenance": {"teacher": "agent_v6 (hand-written), 120 matches + 4 DAgger rounds"},
        "metrics": {"closed_loop_final": {k: v[k] for k in v if k.startswith(("net_", "v6_"))}},
        "exported_at": time.time(),
    }  # fmt: skip
    (out / "student_manifest.json").write_text(json.dumps(man, indent=1))
    back, _ = ex.load_bundle(out)
    if not all(
        torch.equal(x, y) for x, y in zip(back.state_dict().values(), state.values())
    ):
        raise SystemExit("repackaged weights differ from the frozen network")
    (out / "final-test").mkdir()
    for f in ("final-network.jsonl", "final-v6.jsonl"):
        shutil.copyfile(RES / f, out / "final-test" / f)
    shutil.copyfile(a.video, out / "evidence.mp4")

    def wdl(rows, lv):
        r = [x for x in rows if x["level"] == lv]
        w = sum(x["ours"] > x["theirs"] for x in r)
        d = sum(x["ours"] == x["theirs"] for x in r)
        return f"{w}-{d}-{len(r) - w - d} ({sum(x['ours'] for x in r)}:{sum(x['theirs'] for x in r)})"

    lv = ("easy", "medium", "hard")
    summary = {
        "net": {x: wdl(net_rows, x) for x in lv},
        "v6": {x: wdl(v6_rows, x) for x in lv},
    }
    results = {who: {f"{r['level']}-{r['seed']}": float(r["ours"] - r["theirs"]) for r in rows}
               for who, rows in (("network", net_rows), ("teacher_v6", v6_rows))}  # fmt: skip
    build_package(
        out, bundle=None, game_id="google-research-football",
        game="Google Research Football 2.10.2 (Apache-2.0), full match vs the built-in AI",
        controller_kind="learned",
        controller_note="a small neural network picks every action from the game's numbers (no rules at play time); taught by the hand-written v6 (copy + 4 DAgger rounds)",
        metric="goal difference per final match (results: level-seed -> ours minus theirs)",
        pass_rule="network wins >= 14 of 20 vs easy AND total goal difference > 0 over 20 vs medium (pre-declared, docs/gfootball-neural-task.md)",
        verdict=v["verdict"], results=results, seeds=[f"{x} {s}" for x in lv for s in nv.FINAL], logs_dir=None,
        observation={"state": "simple115v2 + 10 held-key flags (125 numbers), no pictures"},
        action_space=[{"name": "action", "values": "19 actions of the default set", "from": "model (argmax)"}],
        safety={"local_only": True, "max_steps": 3001},
        rerun="sh devtools/gfootball/setup.sh && .dev-data/sims/venv-gfootball/bin/python devtools/gfootball/neural.py "
              "final --net <model weights> --sha256 2455bbca6bf00df9439831df8e45f0c5cb92422171059aeb54d7eac71985b285 --out out.jsonl",
        requirements={"python": "3.12", "pip": ["gfootball==2.10.2 (built from source: devtools/gfootball/setup.sh)", "torch"]},
        extra_evidence={"summary": summary, "beats_teacher": v["beats_teacher"], "verdict_counts": v},
        doc="docs/gfootball-neural-task.md",
    )  # fmt: skip
    m = json.loads((out / "play_manifest.json").read_text())
    m["rights"] = "distribution_eligible"
    m["game_site"] = "https://github.com/google-research/football"
    (out / "play_manifest.json").write_text(json.dumps(m, indent=1))
    (out / "README.md").write_text(card(v, summary))
    print(
        json.dumps(
            {
                "out": str(out),
                "verdict": v["verdict"],
                "weights_sha256": man["weights_sha256"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
