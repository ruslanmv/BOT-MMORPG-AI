"""Start our offline Veloren worlds one after another and keep them running (development only).

python devtools/veloren/serve_worlds.py --seeds 1101,1102 --base-port 14100 --root H:/botmmo/vel-worlds --hours 8
World `seed` listens on 127.0.0.1:<base-port + index>. Prints one JSON line per world when it is ready.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "windows_pc"))
import gentle  # noqa: E402
import quest_env as q  # noqa: E402


def running_worlds() -> int:
    """Worlds already running on this PC (Windows), so several launchers together stay under the limit."""
    if os.name != "nt":
        return 0
    out = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq veloren-server-cli.exe", "/NH"],
        capture_output=True,
        text=True,
    )
    return out.stdout.lower().count("veloren-server-cli")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--base-port", type=int, default=14100)
    ap.add_argument("--root", required=True)
    ap.add_argument("--hours", type=float, default=3)
    ap.add_argument("--parallel", type=int, default=1)
    a = ap.parse_args(argv)
    seeds = [int(s) for s in a.seeds.split(",")]
    gentle.check_size(worlds=len(seeds) + running_worlds())
    gentle.begin("game worlds", servers=True)

    def one(i_seed):
        i, seed = i_seed
        s = q.Server(seed, a.base_port + i, Path(a.root) / f"w{seed}")
        print(
            json.dumps({"seed": seed, "port": s.port, "ready_s": s.start_s}), flush=True
        )
        return s

    with ThreadPoolExecutor(a.parallel) as pool:
        servers = list(pool.map(one, enumerate(seeds)))
    try:
        time.sleep(a.hours * 3600)
    finally:
        for s in servers:
            s.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
