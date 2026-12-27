import json, sys, time

sys.path.insert(0, "tests")
from test_claude_connector import Conn

c = Conn()
c.send("initialize", {"protocolVersion": "2025-06-18"})


def call(name, args):
    t = time.time()
    err, text = c.call(name, args)
    d = json.loads(text) if text.strip().startswith(("{", "[")) else text
    print(f"\n== {name} ({time.time() - t:.0f}s) error={err}")
    return err, d


# err, d = call("sim_frames", {"sim": "highway", "name": "fac-hw-train", "steps": 500, "seed": 7})
# print(d.get("summary") if isinstance(d, dict) else d)
# err, d = call("sim_frames", {"sim": "highway", "name": "fac-hw-test", "steps": 200, "seed": 907})
# print(d.get("summary") if isinstance(d, dict) else d)
err, d = call(
    "sim_train",
    {
        "sim": "highway",
        "runs": ["fac-hw-train"],
        "dataset_id": "fac-hw",
        "effort": "quick",
    },
)
r = d.get("result", {}) if isinstance(d, dict) else {}
tr = r.get("training", {})
print(
    {k: tr.get(k) for k in ("state", "reason", "job_id")},
    "| test:",
    (tr.get("test") or {}).get("candidate", {}).get("macro_f1"),
    "vs",
    (tr.get("test") or {}).get("baseline_majority", {}).get("macro_f1"),
)
if tr.get("job_id"):
    err, d = call(
        "sim_eval", {"sim": "highway", "bundle": tr["job_id"], "runs": ["fac-hw-test"]}
    )
    e = d.get("result", {}) if isinstance(d, dict) else d
    print(
        {
            k: e.get(k)
            for k in (
                "pictures",
                "correct",
                "accuracy",
                "macro_f1",
                "ms_per_picture_cpu",
            )
        }
        if isinstance(e, dict)
        else e
    )
err, d = call("store_search", {"query": "highway"})
print([(m["repo_id"], m["approved"]) for m in d] if isinstance(d, list) else d)
c.close()
