"""Score a trained bundle on a fresh recording and record it in the factory scoreboard.

The step done by hand after every training run: read the bundle from the training
log (or pass it), evaluate on a recording the model never trained on, print the
honest numbers (correct/pictures, macro-F1 vs guessing, per-answer F1, mistakes)
and append them to .dev-data/sims/factory/scoreboard.jsonl so `factory_scores`
and `factory_advise` see them.

    .venv/bin/python devtools/sim_games/batch/fresh_eval.py luanti mt-test --log /path/train.log --label luanti-look-v1
    .venv/bin/python devtools/sim_games/batch/fresh_eval.py openttd ottd-test --bundle .dev-data/sims/autoteach-openttd/premium/runs/job_x/bundle

Passing rule for publishing: the gate accepted it AND fresh macro-F1 >= guessing + 0.10.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
RUNS = HERE.parents[1] / ".dev-data" / "sims" / "runs"


def bundle_from_log(log: Path) -> str:
    found = re.findall(r'"bundle_dir": "([^"]+)"', log.read_text())
    if not found:
        raise SystemExit(f"no bundle_dir in {log} (was the run rejected by the gate?)")
    return found[-1]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("sim")
    p.add_argument("run", help="fresh recording name in .dev-data/sims/runs")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--bundle")
    g.add_argument("--log", help="train_from_sim output to read the bundle from")
    p.add_argument(
        "--label", default="", help="name for the scoreboard (default: bundle job)"
    )
    a = p.parse_args(argv)
    import factory
    from eval_model import evaluate

    bundle = a.bundle or bundle_from_log(Path(a.log))
    s = evaluate(a.sim, Path(bundle), [RUNS / a.run])
    factory.remember(
        a.sim, a.label or Path(bundle).parent.name, bundle, RUNS / a.run, s
    )
    base = s["baseline_always_most_common"]["macro_f1"]
    out = {
        k: s[k]
        for k in (
            "correct",
            "pictures",
            "accuracy",
            "macro_f1",
            "per_class_f1",
            "mistakes",
        )
    }
    out["guessing_macro_f1"] = base
    out["passes_fresh_rule"] = s["macro_f1"] >= base + 0.10
    out["bundle"] = bundle
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
