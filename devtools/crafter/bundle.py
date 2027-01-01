"""Make a local development player from frozen, passing evidence. No network access."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from bot_mmorpg.plugins.gameplay.crafter_policy import CLASSES, LIMIT, Policy
from devtools.crafter.evaluate import (
    FREEZE,
    PLAYERS,
    ROOT,
    RULE,
    hashes,
    load_evidence,
    sha,
    write,
)
from devtools.play.install_game import APPROVED
from devtools.play.package import build_package


def copy_runtime(out: Path):
    shutil.copyfile(Path(__file__).with_name("play_local.py"), out / "play.py")
    # Include the exact tested runtime modules. No copied simulator or game media.
    for rel in [
        "__init__.py",
        "plugins/__init__.py",
        # Ship this as a namespace package. The app's ai_training/__init__.py
        # initializes the entire platform catalog, which the player never uses.
        "plugins/ai_training/export.py",
        "plugins/gameplay/__init__.py",
        "plugins/gameplay/adapter.py",
        "plugins/gameplay/crafter_policy.py",
        "plugins/gameplay/games/__init__.py",
        "plugins/gameplay/games/crafter.py",
    ]:
        dst = out / "bot_mmorpg" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "src/bot_mmorpg" / rel, dst)


def build(root: Path, out: Path):
    model = root / "model"
    stamp = hashes(model)
    if json.loads(FREEZE.read_text()) != stamp:
        raise ValueError("Frozen weights or code changed")
    for stage in ("validation", "final"):
        rows, summary = load_evidence(root / stage, stage, stamp)
        if summary["verdict"] != "PASS" or json.loads(
            (root / stage / "summary.json").read_text()
        ) != {**summary, "hashes": stamp}:
            raise ValueError("Require complete passing evidence")
    Policy(json.loads((model / "model.pth").read_text()))
    out.mkdir(parents=True, exist_ok=False)
    metrics = {}
    scores = summary["scores"]
    for name in PLAYERS:
        k = "candidate" if name == "hybrid" else "baseline_" + name
        metrics[k] = {
            "episodes": len(rows),
            "success_rate": scores[name]["successes"] / len(rows),
        }
    write(
        out / "student_manifest.json",
        dict(
            bundle_version=1,
            game_id="crafter",
            architecture="crafter_policy",
            model_id="autoteach-crafter-play",
            weights_file="model.pth",
            weights_format="json",
            weights_sha256=stamp["weights"],
            preprocessing={"input_shape": [64, 64, 3]},
            label_schema={"classes": list(CLASSES)},
            metrics=metrics,
        ),
    )
    shutil.copyfile(model / "model.pth", out / "model.pth")
    results = {
        p: {str(row[p]["seed"]): int(row[p]["success"]) for row in rows}
        for p in PLAYERS
    }
    req = APPROVED["crafter"]["pip"]
    build_package(
        out,
        bundle=None,
        game_id="crafter",
        game="Crafter",
        controller_kind="hybrid",
        controller_note="Learned terrain classifier, shortest visible route and fixed crafting rules.",
        metric="fraction of worlds with a wooden pickaxe while alive",
        pass_rule=RULE,
        verdict=summary["verdict"],
        results=results,
        seeds=summary["seeds"],
        logs_dir=None,
        observation={"rgb": [64, 64, 3], "inventory": ["wood"]},
        action_space=[{"name": "move", "low": 0, "high": 16}],
        safety={"offline_only": True, "max_steps": LIMIT, "stop": "close window"},
        rerun="python play.py --seed 15501",
        requirements={"python": "3.11 or 3.12", "pip": req},
        extra_evidence={
            "scores": scores,
            "hashes": stamp,
            "evaluation_sha256": sha(root / "final/summary.json"),
        },
        doc="docs/crafter-play.md",
    )
    for seed in summary["seeds"]:
        name = f"play-events-{seed}.jsonl"
        shutil.copyfile(root / "final" / name, out / "play-events" / name)
    write(
        out / "evaluation.json", {"summary": summary, "trials": rows, "hashes": stamp}
    )
    shutil.copyfile(root / "final/summary.json", out / "summary.json")
    (out / "requirements.txt").write_text("\n".join(req) + "\n")
    shutil.copyfile(ROOT / "LICENSE", out / "LICENSE")
    copy_runtime(out)
    (out / "README.md").write_text(
        f"""# Crafter · watch the AI make its first pickaxe

Extract the ZIP first. Use a fresh Python 3.12 environment. The first install downloads
the free [Crafter simulator](https://github.com/danijar/crafter) and dependencies.
This standalone player runs locally without a GPU, account, game files in the download,
or a Hugging Face login. It does not install into the desktop app.

## Windows PowerShell

Open PowerShell inside the extracted player folder. Run these commands in order.

```powershell
py -3.12 -m venv .venv
.\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt
.\\.venv\\Scripts\\python.exe play.py
```

## Linux or macOS

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python play.py
```

Close the window to stop. The terminal prints the outcome. The demonstration uses
seed 15501 and can finish quickly. Add `--seed 15502` for another world or
`--headless` to print the result without a window. Avoid installing these pins
into an existing BOT application environment.

## What was measured

The hybrid controller fits three terrain classes from 64 × 64 RGB observations
and uses the inventory’s wood count. A fixed planner locates trees and crafts.
The simulator map supplies training labels only. The 63 learned coefficients in
`model.pth` are plain JSON. This format is declared in `student_manifest.json`.

On 40 reserved worlds the hybrid succeeded in **{scores["hybrid"]["successes"]}/40**,
the blind gatherer in **{scores["blind"]["successes"]}/40** and random actions in
**{scores["random"]["successes"]}/40**. The hybrid died in {scores["hybrid"]["deaths"]}
worlds. Each trial allowed 300 actions. See `evaluation.json` for all trials.
This tests a single recipe in Crafter 1.8.3. It says nothing about long-term
survival or a different game. Local research candidate only. No public release
or video rights are granted by the score.

Runtime source from [BOT-MMORPG-AI](https://github.com/ruslanmv/BOT-MMORPG-AI),
Apache-2.0. Crafter is independently installed under its own terms.
""",
        encoding="utf-8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build(args.root, args.out)
