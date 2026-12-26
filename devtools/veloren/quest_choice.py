"""Whole quests in the check worlds, to choose the network for the final test (docs/veloren-quest-task.md, dev only).

python devtools/veloren/quest_choice.py --models H:/.../v4/walker.pt H:/.../v2/walker.pt --out E:/.../choice --rounds 2
Plays network A, network B, straight line, again and again, 6 quests at a time, gently: only one batch runs at once.
Never makes or opens the final worlds (1301-1304).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "windows_pc"))
import gentle  # noqa: E402

SEEDS, PORT = "1201,1202", 14220


def totals(folder: Path) -> dict:
    out = {}
    for f in sorted(folder.glob("*.jsonl")):
        rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]
        t = out.setdefault(
            f.stem.rsplit("-", 1)[0], {"won": 0, "quests": 0, "not_offered": 0}
        )
        t["won"] += sum(bool(r["won"]) for r in rows)
        t["quests"] += len(rows)
        t["not_offered"] += sum(
            "no quest offered" in str(r.get("error", "")) for r in rows
        )
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--root", default="H:/botmmo/vel-worlds")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    walkers = [(Path(m).parent.name, ["learned", "--model", m]) for m in a.models]
    walkers.append(("straight", ["straight"]))
    for r in range(1, a.rounds + 1):
        for name, args in walkers:
            res = out / f"{name}-{r}.jsonl"
            if res.exists():
                continue  # finished before an interruption
            why = gentle.unsafe(*gentle.power())
            if why:
                raise SystemExit(f"stopped: {why}")
            log = open(out / f"worlds-{name}-{r}.log", "w", encoding="utf-8")
            # fresh villagers for every batch, so no walker gets a town where the work is already taken
            srv = subprocess.Popen([sys.executable, str(HERE / "serve_worlds.py"), "--seeds", SEEDS, "--base-port",
                                    str(PORT), "--root", a.root, "--hours", "1"], stdout=log, stderr=log)  # fmt: skip
            try:
                time.sleep(60)
                if srv.poll() is not None:
                    raise SystemExit("the worlds did not start: see " + log.name)
                code = subprocess.run([sys.executable, str(HERE / "quest_run.py"), "--ports", f"{PORT},{PORT + 1}",
                                       "--walker", *args, "--per-world", "3", "--tag", f"c{r}{name[:2]}", "--keep-log",
                                       "--out", str(res)]).returncode  # fmt: skip
                if code:
                    raise SystemExit(f"{name} round {r} ended with {code}")
            finally:
                if sys.platform == "win32":  # with its game servers
                    subprocess.run(["taskkill", "/PID", str(srv.pid), "/T", "/F"], capture_output=True)  # fmt: skip
                srv.kill()
                log.close()
            print(time.strftime("%H:%M"), json.dumps(totals(out)), flush=True)
            time.sleep(60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
