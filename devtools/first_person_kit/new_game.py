"""Start a new "AI plays it" project from the Luanti wood player (dev only). Guide: docs/first-person-ai-kit.md

    python devtools/first_person_kit/new_game.py luanti_stone --game "Luanti" --task "mine 5 stone in 3 minutes"

Copies the tested scripts into devtools/<name>/ and writes docs/<name>-task.md with the rule to fill in. It never
overwrites anything and never touches devtools/luanti_wood/, whose files are frozen with their final test.
"""

from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SOURCE = REPO / "devtools" / "luanti_wood"
NOT_COPIED = ("__pycache__", "card.py", "package_player.py")

TASK = """# {game}: {task} (rule written before any training)

**Game:** {game}. Licence: TODO. Rights category (`devtools/next_games/rights.py`): TODO.
Tool: `devtools/{name}/`, started from the Luanti wood player (`docs/first-person-ai-kit.md`).

**The task:** {task}. The AI sees **only the game picture** and presses **real keys and moves the real mouse**.

## The player (say so everywhere if it is a hybrid)
- **Learned eyes:** TODO what each square of the picture can be, and where the labels come from.
- **Hand-written rule:** TODO.

## Simple players to beat (same worlds, same start, same time)
- TODO the best simple strategy without eyes
- random keys

## Worlds (never mixed)
| Use | World seeds |
|---|---|
| Training pictures | TODO |
| Checking the eyes (pictures) | TODO |
| Practice for the whole player (tuning allowed) | TODO |
| **Final test (run once)** | TODO |

**Score:** TODO, counted by the game. **Success in a world:** TODO.

## Pass rule (write it before training, then don't change it)
1. the AI succeeds in at least TODO of 20 worlds, **and**
2. in at least TODO worlds more than the better simple player.

**Technical faults:** a run without a score (crash, full disk) is noted in `technical.jsonl` and run again. A run with a
score is never repeated.

## Progress log
"""


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("name", help="folder name, e.g. luanti_stone")
    p.add_argument("--game", required=True)
    p.add_argument("--task", required=True)
    p.add_argument("--root", default=str(REPO), help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,40}", a.name):
        raise SystemExit("name: small letters, digits and _ only, e.g. luanti_stone")
    root = Path(a.root)
    out = root / "devtools" / a.name
    doc = root / "docs" / f"{a.name.replace('_', '-')}-task.md"
    for f in (out, doc):
        if f.exists():
            raise SystemExit(f"{f} exists already; nothing was changed")
    shutil.copytree(SOURCE, out, ignore=shutil.ignore_patterns(*NOT_COPIED))
    for f in out.rglob("*"):
        if f.is_file():
            t = f.read_text()
            t = t.replace("luanti_wood", a.name)
            f.write_text(t.replace("luanti-wood", a.name.replace("_", "-")))
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_text(TASK.format(game=a.game, task=a.task, name=a.name))
    print(f"made {out}\nmade {doc}\n\nNext (docs/first-person-ai-kit.md):")
    for i, s in enumerate((
        f"fill in every TODO in {doc.name}: the pass rule comes before training",
        "game.py: how the game starts; record.py: where the free labels come from",
        "eyes.py: KINDS, then train; player.py: the rule for this task",
        "tune on practice worlds only, freeze, commit, run the final test once",
    ), 1):  # fmt: skip
        print(f"  {i}. {s}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
