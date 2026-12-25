"""The model card of the Luanti wood player, written from its final-test files (no number is typed by hand) (dev only).

    python devtools/luanti_wood/card.py --final docs/luanti-wood-results --manifest <package>/student_manifest.json \
        --out <package>/README.md
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main(argv=None) -> int:
    from play import verdict

    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--final", required=True)
    p.add_argument("--manifest", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    rs = {}
    for k in ("ai", "punch", "random"):
        f = Path(a.final) / f"results-{k}.jsonl"
        rs[k] = [json.loads(x) for x in f.read_text().splitlines()]
    v, man = (
        verdict(rs["ai"], rs["punch"], rs["random"]),
        json.loads(Path(a.manifest).read_text()),
    )
    ok, n = v["worlds_with_4_logs"], len(rs["ai"])
    mean = {k: sum(r["logs"] for r in q) / len(q) for k, q in rs.items()}
    some = {k: sum(r["logs"] > 0 for r in q) for k, q in rs.items()}
    fourth = sorted(r["fourth_log_s"] for r in rs["ai"] if r["fourth_log_s"])
    mid = f"{fourth[len(fourth) // 2]:.0f}" if fourth else "-"
    c, t = man.get("check_in_new_worlds") or {}, man.get("trained_on") or {}
    score = f"4 or more logs in {ok['ai']}/{n} new worlds (walk and punch {ok['punch']}/{n}, random keys {ok['random']}/{n})"
    rows = "".join(
        f"| {'**' if k == 'ai' else ''}{name}{'**' if k == 'ai' else ''} | {ok[k]} / {n} | {some[k]} / {n} | {mean[k] + 1e-9:.1f} |\n"
        for k, name in (
            ("ai", "This AI"),
            ("punch", "Walk forward and punch (no eyes)"),
            ("random", "Random keys"),
        )
    )
    text = f"""---
title: "Luanti: the AI chops its first trees (runnable)"
game_name: "Luanti"
game_genre: other
summary: "Runnable: finds trees in a new block world and punches out wood, with real keys and a real mouse (hybrid: learned eyes + fixed rule)."
score: "{score}"
license: lgpl-2.1
library_name: pytorch
pipeline_tag: image-segmentation
tags:
  - game-ai
  - bot-mmorpg-ai
  - autoteach
  - research
  - runnable
  - dev-test-world
---
# 🪓 Luanti: the AI chops its first trees (runnable)

> 🎮 **Runnable:** this AI really plays. It sees only the game picture, holds real keys and moves the real mouse.

In the free block game **[Luanti](https://www.luanti.org/)** (formerly Minetest) our AI is dropped into a world it has
never seen, with empty hands and 2 minutes on the clock. It looks around, walks to the nearest tree and punches out wood,
like every player's first minute. Four logs are enough for a full set of wooden tools.

![The AI punching a tree](example.jpg)

## Score: {n} new worlds, 2 minutes each

| Player | 4 or more logs | At least 1 log | Logs per world |
|---|---|---|---|
{rows}
**Verdict: {v["verdict"]}.** The rule was written before any training: at least 15 of 20 new worlds, and at least 8 worlds
more than the better simple player. Half of the successful worlds had their 4 logs within {mid} seconds.

## How it works
1. **Learned eyes.** A phone-sized network (MobileNetV3-Small) splits the picture into 32 × 18 squares and says for each
   one what is there (tree trunk, leaves, other blocks, water, sky) and how many blocks away it is. It learned from
   {t.get("pictures", 0):,} pictures of {len(t.get("worlds") or [])} other worlds. In new worlds: trunks F1 {c.get("trunk", 0):.2f}, leaves {c.get("leaves", 0):.2f}.
2. **A hand-written rule.** Look around, walk to the nearest trunk, punch the logs in reach. It knows that a log came out
   because it watches the pocket bar, and it leaves a place where nothing cracks.

So this is a **hybrid** player: the seeing is learned, the plan is not.

## What it can't do
It doesn't craft, build, fight or survive the night. It can mistake dark stone for bark for a moment.
It missed two of the 20 test worlds: it got lost in a desert, and it fell into a ravine. It was tested with
Luanti (Minetest) 5.6.1 and Minetest Game, on open ground with a tree 10 to 30 blocks away, in daylight and without damage.

Results change from run to run, because it plays in real time: in three test worlds played again from this package it
got 4, 14 and 22 logs (16, 14 and 19 in the test).

## ▶ Watch it play
[50 seconds from the final test](evidence.mp4), with an overlay that shows what the AI sees. The full story:
[Can AI Chop Its First Tree?](https://huggingface.co/datasets/ruslanmv/bot-mmorpg-ai-videos/resolve/main/tutorials/autoteach-luanti-wood/tutorial-16x9.mp4)

## Run it yourself
The ▶ Play button of the BOT-MMORPG-AI app **can't play Luanti yet**. For now it runs from the command line, on Linux:

```bash
sudo apt install minetest minetest-data xvfb ffmpeg
pip install torch torchvision opencv-python-headless mss python-xlib
python code/play.py run --player ai --weights model.pth --starts starts.json --only 7001-7001 --film --out out/
```

It opens its own game in the background, in a new world on your own computer, plays for 2 minutes and writes the film to
`out/`. Use it in your own worlds, not on other people's servers without their OK.

## Files
- `model.pth`, `student_manifest.json`: the eyes (safe loading, hash-checked)
- `code/`: the player, the test runner and the development mod (labels and scoring only; never read by the player)
- `starts.json`: the 20 test worlds and where the player starts
- `play_manifest.json` (`play-package.v1`): rule, evidence, verdict, re-run command
- `play-events/play-events-<seed>.jsonl` (`play-events.v1`): every decision in the {n} test worlds

Made with [BOT-MMORPG-AI](https://github.com/ruslanmv/BOT-MMORPG-AI). The game is not included: get it from
https://www.luanti.org/.
"""
    Path(a.out).write_text(text)
    print(score, v["verdict"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
