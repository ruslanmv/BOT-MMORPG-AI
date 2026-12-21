import sys
import time
import subprocess

sys.path.insert(0, "/home/gameplay/zad-src")
import zero_ad as za

proc = subprocess.Popen(
    ["/usr/games/pyrogenesis", "-mod=public", "--rl-interface=127.0.0.1:6031"],
    stdout=open("/tmp/zadp.log", "w"),
    stderr=subprocess.STDOUT,
)
g = za.ZeroAD("http://127.0.0.1:6031")
cfg = open("/home/gameplay/zad-src/samples/arcadia.json").read()
t0 = time.time()
while True:
    try:
        st = g.reset(cfg)
        break
    except Exception:
        if time.time() - t0 > 180:
            raise SystemExit("no start")
        time.sleep(2)
u = st.units(owner=2)[0]
for code in [
    f"Engine.QueryInterface({u.id()}, IID_UnitAI).IsIdle()",
    f"Engine.QueryInterface({u.id()}, IID_UnitAI).GetCurrentState()",
]:
    try:
        print(code, "->", g.evaluate(code))
    except Exception as e:
        print(code, "ERR", str(e)[:200])
proc.terminate()
