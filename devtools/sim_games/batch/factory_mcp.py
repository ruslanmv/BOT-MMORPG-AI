import json, sys

sys.path.insert(0, "tests")
from test_claude_connector import Conn

c = Conn()
c.send("initialize", {"protocolVersion": "2025-06-18"})
r = c.send("tools/list", {})
names = [t["name"] for t in r["result"]["tools"]]
print(
    "factory tools listed:",
    [n for n in names if n.startswith("factory")],
    "| total tools:",
    len(names),
)
err, text = c.call("factory_status", {})
d = json.loads(text)
print(
    "status error:",
    err,
    {k: (v["current_model"], v["published"]) for k, v in d["games"].items()},
)
err, text = c.call("factory_job", {"job": "opt-crafter-1"})
d = json.loads(text)
print("job:", err, d["state"], d["stage"], [s["stage"] for s in d["steps"]])
err, text = c.call("factory_start", {"sim": "crafter", "mode": "make"})
print("second job while one runs ->", err, text[:120])
c.close()
