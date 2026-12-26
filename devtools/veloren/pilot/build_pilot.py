"""Build our Veloren client on the PC, gently (one job at a time, 8 threads): python devtools/veloren/pilot/build_pilot.py
Log: E:/botmmo-results/pilot-build.log. The source and the compiler live on H: (see build.sh)."""

import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "windows_pc"))
import gentle  # noqa: E402

gentle.begin("building the Veloren pilot client")
env = dict(os.environ, RUSTUP_HOME="H:\\botmmo\\rustup", CARGO_HOME="H:\\botmmo\\cargo", PY=sys.executable)  # fmt: skip
t = time.time()
with open("E:/botmmo-results/pilot-build.log", "w") as log:
    r = subprocess.run(["C:/Program Files/Git/bin/bash.exe", str(HERE / "build.sh"), "/h/botmmo/veloren-src",
                        "H:/botmmo/veloren-target"], env=env, stdout=log, stderr=subprocess.STDOUT)  # fmt: skip
print("build exit", r.returncode, round(time.time() - t), "s")
sys.exit(r.returncode)
