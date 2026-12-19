"""0 A.D. RL-interface probe: start pyrogenesis headless, load a scenario, count units, time 50 steps
(docs/0ad-feasibility.md). Needs the 0 A.D. source checkout for its zero_ad client and sample config:
    ZAD_SRC=/path/to/0ad-source/source/tools/rlclient/python python devtools/sim_games/batch/zad_rl_probe.py
Run it as a normal user whose HOME is writable (0 A.D. refuses root).
"""

import sys
import time
import subprocess
import os

ZAD_SRC = os.environ.get("ZAD_SRC", "zad-src")
sys.path.insert(0, ZAD_SRC)
import zero_ad  # noqa: E402  (found through ZAD_SRC)

env = dict(os.environ)

p = subprocess.Popen(
    [
        "/usr/games/pyrogenesis",
        "-mod=public",
        "--rl-interface=127.0.0.1:6012",
        "-nonvisual",
    ],
    env=env,
    stdout=open(os.path.join(os.environ.get("HOME", "."), "zad.log"), "w"),
    stderr=subprocess.STDOUT,
)
game = zero_ad.ZeroAD("http://127.0.0.1:6012")
t = time.time()
cfg = open(os.path.join(ZAD_SRC, "samples", "arcadia.json")).read()
while True:
    try:
        st = game.reset(cfg)
        break
    except Exception as e:
        if time.time() - t > 120 or p.poll() is not None:
            print("FAIL", repr(e)[:200], p.poll())
            raise SystemExit
        time.sleep(2)
print("reset ok after %.1fs" % (time.time() - t))
mine, enemy = st.units(owner=1), st.units(owner=2)
print("units: mine", len(mine), "enemy", len(enemy))
print("sample types", sorted({u.type() for u in mine})[:8])
t = time.time()
for _ in range(50):
    st = game.step()
print("50 steps in %.2fs" % (time.time() - t))
p.terminate()
p.wait(10)
