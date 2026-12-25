"""Run many worlds side by side, each in its own process (dev only). See docs/luanti-wood-task.md.

    python devtools/luanti_wood/batch.py --players ai,punch,random --weights EYES.pt --starts STARTS.json \
        --out OUT --workers 3 [-- extra play.py options, e.g. --film]

A world whose game did not start or crashed gives no result. It is noted in OUT/technical.jsonl and run again (at most
twice). A world with a result, good or bad, is never run again.
"""

from __future__ import annotations

import argparse
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def finished(out: Path, player: str) -> set:
    f = out / f"results-{player}.jsonl"
    return (
        {json.loads(x)["seed"] for x in f.read_text().splitlines()}
        if f.exists()
        else set()
    )


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--players", default="ai")
    p.add_argument("--weights")
    p.add_argument("--starts", required=True)
    p.add_argument("--only", help="only these seeds, comma-separated")
    p.add_argument("--out", required=True)
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--display", type=int, default=160)
    p.add_argument("--port", type=int, default=30370)
    p.add_argument("extra", nargs="*")
    a = p.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    seeds = [s["seed"] for s in json.loads(Path(a.starts).read_text())]
    if a.only:
        seeds = [s for s in seeds if s in {int(v) for v in a.only.split(",")}]
    todo, lock = queue.Queue(), threading.Lock()
    for player in a.players.split(","):
        for s in seeds:
            if s not in finished(out, player):
                todo.put((player, s, 1))
    env = {**os.environ, "OMP_NUM_THREADS": "1"}

    def work(k):
        while True:
            try:
                player, seed, n = todo.get_nowait()
            except queue.Empty:
                return
            cmd = [sys.executable, str(HERE / "play.py"), "run", "--player", player, "--starts", a.starts,
                   "--only", f"{seed}-{seed}", "--out", a.out, "--display", f":{a.display + k}",
                   "--port", str(a.port + k), *a.extra]  # fmt: skip
            if a.weights:
                cmd += ["--weights", a.weights]
            r = subprocess.run(
                cmd, capture_output=True, text=True, env=env, check=False
            )
            with lock:
                if seed in finished(out, player):
                    print(r.stdout.splitlines()[0][:110], flush=True)
                    continue
                note = {"player": player, "seed": seed, "try": n, "time": time.strftime("%FT%TZ", time.gmtime()),
                        "why": (r.stdout + r.stderr).strip()[-300:]}  # fmt: skip
                with (out / "technical.jsonl").open("a") as f:
                    f.write(json.dumps(note) + "\n")
                print("technical", player, seed, note["why"][:150], flush=True)
                if n < 3:
                    todo.put((player, seed, n + 1))

    ts = [threading.Thread(target=work, args=(k,)) for k in range(a.workers)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    print("all done", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
