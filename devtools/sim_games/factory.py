"""Model factory for the free test worlds: one command from recording to a checked model.

``make``     record training + test pictures (new seeds), train with AutoTeach (plan
             hash, held-out test, evaluation gate, offline export), then score the
             model on the fresh test recording and say if it is ready to publish.
``optimize`` try to beat the game's current model: record more pictures and a new
             test, retrain on all factory recordings (then again with more effort),
             and keep the result only if the gate accepts it AND it beats the current
             model on the same fresh pictures.
``status``   every game: installed?, recordings, current model, published model.

Progress goes to ``.dev-data/sims/factory/<job>/status.json`` so a long job can run
in the background (the Claude Code connector's factory_start / factory_job).
Development only: free, open-source games; nothing is published from here
(publishing stays with devtools/model_store/admin.py, admin only).

    .venv/bin/python devtools/sim_games/factory.py make crafter --pictures 4000
    .venv/bin/python devtools/sim_games/factory.py optimize carracing
    .venv/bin/python devtools/sim_games/factory.py status
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Optional

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SIMS = REPO / ".dev-data" / "sims"
RUNS = SIMS / "runs"
JOBS = SIMS / "factory"
sys.path.insert(0, str(HERE))  # sibling recorders (stk_run track list)

# game -> how to record N labelled pictures with a seed
RECORDERS: dict[str, dict[str, Any]] = {
    "carracing": {"runner": "carracing_run.py", "venv": "metadrive", "screen": False},
    "crafter": {"runner": "crafter_run.py", "venv": "metadrive", "screen": False},
    "highway": {"runner": "highway_run.py", "venv": "metadrive", "screen": True},
    "metadrive": {"runner": "metadrive_run.py", "venv": "metadrive", "screen": True},
    "flare": {"runner": "flare_run.py", "venv": None, "screen": False},
    "vizdoom": {"runner": "vizdoom_run.py", "venv": "metadrive", "screen": False},
    "lunar": {"runner": "lunar_run.py", "venv": "metadrive", "screen": False},
    "nethack": {"runner": "nethack_run.py", "venv": "metadrive", "screen": False},
    "miniworld": {"runner": "miniworld_run.py", "venv": "metadrive", "screen": True},
    "kaz": {"runner": "kaz_run.py", "venv": "metadrive", "screen": False},
    "stk": {"runner": "stk_run.py", "venv": "stk", "screen": True},
    "flightgear": {"runner": "fg_run.py", "venv": None, "screen": True},
    "luanti": {"runner": "mt_run.py", "venv": None, "screen": False},
    "openttd": {"runner": "ottd_run.py", "venv": None, "screen": False},
}
EFFORTS = ["quick", "balanced", "advanced"]
# FlightGear: Bay Area airports for training; KHAF, KPAO and KCCR are kept for tests
FG_TRAIN_AIRPORTS = ("KSFO", "KOAK", "KSJC", "KLVK", "KHWD", "KSQL", "KNUQ")
FG_TEST_AIRPORTS = ("KHAF", "KPAO", "KCCR")
# SuperTuxKart tracks kept for fresh tests only (the model never trains on them)
STK_TEST_TRACKS = (
    "candela_city",
    "cocoa_temple",
    "snowmountain",
    "xr591",
    "ravenbridge_mansion",
    "sandtrack",
)
MIN_MARGIN = 0.10  # fresh macro-F1 must beat "always the most common label" by this


def recorder_args(sim: str, pictures: int, seed: int) -> list[str]:
    n = max(20, int(pictures))
    if sim == "carracing":  # about 280 pictures per track
        return [f"--tracks={math.ceil(n / 280)}", "--every=3", f"--seed={seed}"]
    if sim in ("crafter", "vizdoom", "lunar", "nethack", "miniworld", "kaz"):
        return [f"--steps={n * 2}", "--every=2", f"--seed={seed}"]
    if sim == "highway":
        return [f"--steps={n}", "--every=1", f"--seed={seed}"]
    if sim == "metadrive":
        return [
            f"--steps={n * 5}",
            "--every=5",
            f"--scenarios={max(10, n // 40)}",
            "--traffic=0.35",
            f"--seed={seed}",
        ]
    if (
        sim == "stk"
    ):  # ~360 pictures per track; tracks picked by seed, never the test six
        import random as _r

        from stk_run import RACE_TRACKS

        pool = [t for t in RACE_TRACKS if t not in STK_TEST_TRACKS]
        k = max(1, min(len(pool), math.ceil(n / 360)))
        return [
            f"--tracks={','.join(_r.Random(seed).sample(pool, k))}",
            "--steps=1500",
            "--every=4",
            f"--seed={seed}",
        ]
    if sim == "flightgear":  # Bay Area airports; the test three are never used here
        import random as _r

        pool = [a for a in FG_TRAIN_AIRPORTS]
        k = max(1, min(len(pool), math.ceil(n / 300)))
        return [
            f"--airports={','.join(_r.Random(seed).sample(pool, k))}",
            f"--samples={math.ceil(n / k)}",
            "--interval=0.3",
            f"--seed={seed}",
        ]
    if sim == "openttd":  # 20 pictures per new random map; map seeds = seed*1000+game
        return [f"--games={math.ceil(n / 20)}", f"--seed={seed}"]
    if sim == "luanti":  # new world seeds each time; mt_run starts its own display
        k = max(1, min(6, math.ceil(n / 350)))
        return [
            f"--worlds={k}",
            f"--samples={math.ceil(n / k)}",
            f"--seed={seed}",
            f"--display=:{90 + seed % 9}",
            f"--port={30010 + seed % 50}",
        ]
    if sim == "flare":  # six labelled screens per round
        return [f"--rounds={math.ceil(n / 6)}", f"--seed={seed}"]
    raise ValueError(f"no recorder for {sim!r}")


def sim_python(sim: str) -> Path:
    venv = RECORDERS[sim]["venv"]
    if venv is None:
        return Path(sys.executable)
    rel = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    return SIMS / f"venv-{venv}" / rel


def installed(sim: str) -> bool:
    if sim == "flightgear":
        return bool(shutil.which("fgfs") or Path("/usr/games/fgfs").exists())
    if sim == "openttd":
        return bool(shutil.which("openttd") or Path("/usr/games/openttd").exists())
    if sim == "luanti":
        return bool(shutil.which("minetest") or Path("/usr/games/minetest").exists())
    if sim == "flare":
        return bool(shutil.which("flare") or Path("/usr/games/flare").exists())
    return sim_python(sim).exists()


class Job:
    """Writes progress to status.json after every step."""

    def __init__(self, job_id: str, sim: str, mode: str):
        self.dir = JOBS / job_id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.status: dict[str, Any] = {
            "job": job_id,
            "sim": sim,
            "mode": mode,
            "state": "running",
            "stage": "starting",
            "steps": [],
            "started": time.time(),
            "pid": os.getpid(),
        }
        self.save()

    def save(self) -> None:
        tmp = self.dir / "status.json.tmp"
        tmp.write_text(json.dumps(self.status, indent=2, default=str))
        tmp.replace(self.dir / "status.json")

    def step(self, stage: str, **info: Any) -> None:
        self.status["stage"] = stage
        self.status["steps"].append(
            {
                "t": round(time.time() - self.status["started"], 1),
                "stage": stage,
                **info,
            }
        )
        self.save()

    def finish(self, state: str, result: dict[str, Any]) -> dict[str, Any]:
        self.status.update(state=state, stage="done", result=result, ended=time.time())
        self.save()
        return self.status


def record(job: Job, sim: str, name: str, pictures: int, seed: int) -> Path:
    if not installed(sim):
        raise RuntimeError(
            f"{sim} is not installed: bash devtools/sim_games/setup.sh {sim}"
        )
    out = RUNS / name
    if (out / "summary.json").exists():
        return out  # already recorded (a resumed job)
    cmd = [str(sim_python(sim)), str(HERE / RECORDERS[sim]["runner"]), "frames"]
    cmd += recorder_args(sim, pictures, seed) + [f"--out={out}"]
    if RECORDERS[sim]["screen"] and os.name != "nt" and not os.environ.get("DISPLAY"):
        if not shutil.which("xvfb-run"):
            raise RuntimeError("this game needs a screen: apt-get install -y xvfb")
        cmd = [
            "xvfb-run",
            "-a",
            "-s",
            "-screen 0 1024x768x24",
            *cmd,
        ]  # 24-bit for OpenGL
    job.step("recording", run=name, seed=seed, pictures=pictures)
    with open(job.dir / "log.txt", "a") as log:
        p = subprocess.run(cmd, cwd=REPO, stdout=subprocess.PIPE, stderr=log, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"recording {name} failed (see log.txt)")
    summary = json.loads((out / "summary.json").read_text())
    job.step(
        "recorded", run=name, frames=summary.get("frames"), scenes=summary.get("scenes")
    )
    return out


def lineage_current(sim: str) -> Optional[dict[str, Any]]:
    """The game's current accepted model (AutoTeach's own model history)."""
    sys.path.insert(0, str(REPO / "src"))
    from bot_mmorpg.plugins.ai_training import runner as rn

    root = SIMS / f"autoteach-{sim}" / "premium"
    if not (root / "lineage").exists():
        return None
    return rn.Lineage(root, "custom", "scene_recognition").current()


def training_runs_of(sim: str, model: dict[str, Any]) -> list[Path]:
    """The recordings a model was trained on, from its job's plan and dataset source."""
    prem = SIMS / f"autoteach-{sim}" / "premium"
    try:
        plan = json.loads((prem / "jobs" / f"{model['job_id']}.json").read_text())[
            "plan"
        ]
        man = prem / "datasets" / plan["dataset_id"] / "manifest.json"
        source = json.loads(man.read_text()).get("source", "")
    except (OSError, KeyError, ValueError):
        return []
    names = source.split(" runs ", 1)[1].split(", ") if " runs " in source else []
    return [RUNS / n for n in names if (RUNS / n / "truth.jsonl").exists()]


def recordings(sim: str) -> list[str]:
    names = {"highway": "highway_env"}
    out = []
    for f in RUNS.glob("*/summary.json"):
        try:
            if json.loads(f.read_text()).get("simulator") == names.get(sim, sim):
                out.append(f.parent.name)
        except (OSError, ValueError):
            continue
    return sorted(out)


def train(job: Job, sim: str, runs: list[Path], effort: str) -> dict[str, Any]:
    sys.path.insert(0, str(HERE))
    import train_from_sim as tfs

    root = SIMS / f"autoteach-{sim}"
    dataset_id = f"fac-{sim}-{job.status['job']}-{effort}"
    job.step("training", effort=effort, runs=[r.name for r in runs])
    built = tfs.build_dataset(sim, runs, root / "premium" / "datasets", dataset_id)
    result = tfs.train(root, dataset_id, effort)
    test = result.get("test") or {}
    job.step(
        "gate",
        state=result["state"],
        reason=result["reason"],
        job_id=result["job_id"],
        held_out=(test.get("candidate") or {}).get("macro_f1"),
        frames=built["frames"],
    )
    return result


def fresh_score(
    job: Job, sim: str, bundle: str, test_run: Path, label: str
) -> dict[str, Any]:
    sys.path.insert(0, str(HERE))
    from eval_model import evaluate

    s = evaluate(sim, Path(bundle), [test_run])
    job.step(
        "fresh_test",
        model=label,
        correct=s["correct"],
        pictures=s["pictures"],
        macro_f1=s["macro_f1"],
        baseline=s["baseline_always_most_common"]["macro_f1"],
        per_class_f1=s.get("per_class_f1"),
    )
    remember(sim, label, bundle, test_run, s)
    return s


SCOREBOARD = JOBS / "scoreboard.jsonl"


def remember(sim: str, label: str, bundle: str, test_run: Path, s: dict) -> None:
    """Every fresh-test score, kept so later sessions can see what to improve next."""
    SCOREBOARD.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "sim": sim,
        "model": label,
        "bundle": str(bundle),
        "test_run": Path(test_run).name,
        "correct": s.get("correct"),
        "pictures": s.get("pictures"),
        "macro_f1": s.get("macro_f1"),
        "baseline": (s.get("baseline_always_most_common") or {}).get("macro_f1"),
        "per_class_f1": s.get("per_class_f1"),
    }
    with SCOREBOARD.open("a") as f:
        f.write(json.dumps(row) + "\n")


def scores(sim: Optional[str] = None) -> list[dict[str, Any]]:
    """Scoreboard rows plus fresh-test steps of older jobs (before the scoreboard)."""
    rows: list[dict[str, Any]] = []
    if SCOREBOARD.exists():
        for line in SCOREBOARD.read_text().splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    seen = {(r["sim"], r.get("bundle")) for r in rows}
    for f in JOBS.glob("*/status.json"):
        try:
            st = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        for step in st.get("steps", []):
            if step.get("stage") != "fresh_test":
                continue
            key = (st.get("sim"), step.get("bundle"))
            if key in seen:
                continue
            rows.append(
                {
                    "time": step.get("time"),
                    "sim": st.get("sim"),
                    "model": step.get("model"),
                    "job": st.get("job"),
                    "correct": step.get("correct"),
                    "pictures": step.get("pictures"),
                    "macro_f1": step.get("macro_f1"),
                    "baseline": step.get("baseline"),
                    "per_class_f1": step.get("per_class_f1"),
                }
            )
    rows = [r for r in rows if sim is None or r.get("sim") == sim]
    return sorted(rows, key=lambda r: str(r.get("time") or ""))


WEAK_CLASS = 0.7  # per-class F1 under this is worth more pictures


def advise() -> dict[str, Any]:
    """What to improve next, most useful first, with the exact factory_start call."""
    st = status()["games"]
    running = [j for j in status()["recent_jobs"] if j.get("state") == "running"]
    plan = []
    for sim, g in st.items():
        if not g["installed"]:
            plan.append(
                {
                    "sim": sim,
                    "priority": 9,
                    "next": "install",
                    "how": f"bash devtools/sim_games/setup.sh {sim}",
                    "why": "game not installed here",
                }
            )
            continue
        if not g["current_model"]:
            plan.append(
                {
                    "sim": sim,
                    "priority": 1,
                    "next": "make",
                    "how": {"sim": sim, "mode": "make"},
                    "why": "no model yet",
                }
            )
            continue
        hist = scores(sim)
        last = hist[-1] if hist else None
        weak = sorted(
            (
                (c, v)
                for c, v in ((last or {}).get("per_class_f1") or {}).items()
                if v is not None and v < WEAK_CLASS
            ),
            key=lambda cv: cv[1],
        )
        f1 = (last or {}).get("macro_f1")
        if f1 is None:
            why, prio = "no fresh-test score on record yet", 2
        elif weak:
            names = ", ".join(f"{c} ({v:.2f})" for c, v in weak)
            why, prio = f"weak on new recordings: {names}", 3 if f1 < 0.8 else 4
        elif f1 < 0.9:
            why, prio = f"fresh macro-F1 {f1:.2f}: room to grow", 5
        else:
            why, prio = f"fresh macro-F1 {f1:.2f}: already strong", 8
        mode = "measure" if f1 is None else "optimize"
        plan.append(
            {
                "sim": sim,
                "priority": prio,
                "next": mode,
                "how": {"sim": sim, "mode": mode},
                "why": why,
                "last_fresh": last,
                "published": g["published"],
            }
        )
    plan.sort(key=lambda p: (p["priority"], p["sim"]))
    return {
        "busy": bool(running),
        "running": running,
        "plan": plan,
        "rules": "one job at a time; publish only if ready_to_publish; "
        "public audience only on the owner's word",
    }


VIDEOS = REPO / ".dev-data" / "videos"


def evidence_video(job: Job, sim: str, bundle: str, test_run: Path) -> Optional[str]:
    """A 30-60 s video of the new model on its fresh test recording: the reference
    that it worked. Made for every model that passes; publishing requires it."""
    VIDEOS.mkdir(parents=True, exist_ok=True)
    out = VIDEOS / f"{sim}-{job.status['job']}"
    cmd = [
        sys.executable, str(HERE / "demo_video.py"), sim, Path(test_run).name,
        "local/model", str(out), "--bundle", str(bundle),
        "--title", f"{sim}: AutoTeach model on new data", "--fps", "6", "--frames", "300",
    ]  # fmt: skip
    r = subprocess.run(
        cmd,
        cwd=REPO,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=1800,
    )
    mp4 = out.with_suffix(".mp4")
    ok = r.returncode == 0 and mp4.exists()
    job.step(
        "evidence_video",
        video=str(mp4) if ok else None,
        log=(r.stdout + r.stderr)[-300:],
    )
    return str(mp4) if ok else None


def verdict(fresh: Optional[dict], before: Optional[dict]) -> dict[str, Any]:
    if not fresh:
        return {
            "ready_to_publish": False,
            "why": "the evaluation gate kept the previous model",
        }
    base = fresh["baseline_always_most_common"]["macro_f1"]
    if fresh["macro_f1"] < base + MIN_MARGIN:
        return {
            "ready_to_publish": False,
            "why": f"fresh macro-F1 {fresh['macro_f1']} is not clearly above guessing ({base})",
        }
    if before and fresh["macro_f1"] <= before["macro_f1"]:
        return {
            "ready_to_publish": False,
            "why": f"not better than the current model on the same fresh pictures "
            f"({fresh['macro_f1']} vs {before['macro_f1']})",
        }
    return {
        "ready_to_publish": True,
        "why": "passed the gate and the fresh-recording test",
        "card_score": f"{fresh['correct']}/{fresh['pictures']} on new recordings",
        "card_score_range95": _range95(fresh["correct"], fresh["pictures"]),
    }


def _range95(correct: int, pictures: int) -> list:
    """95% Wilson range of the fresh accuracy, shown next to the card score (docs/TODO.md: small samples mislead)."""
    sys.path.insert(0, str(REPO / "src"))
    from bot_mmorpg.plugins.ai_training.honest_score import wilson

    lo, hi = wilson(int(correct), int(pictures))
    return [round(lo, 3), round(hi, 3)]


def make(
    job: Job, sim: str, pictures: int, test_pictures: int, effort: str, seed: int
) -> dict:
    tag = job.status["job"]
    train_run = record(job, sim, f"fac-{sim}-{tag}-train", pictures, seed)
    test_run = record(job, sim, f"fac-{sim}-{tag}-test", test_pictures, seed + 5000)
    before = lineage_current(sim)
    before_fresh = None
    if before:
        before_fresh = fresh_score(job, sim, before["bundle_dir"], test_run, "current")
    result = train(job, sim, [train_run], effort)
    fresh = None
    if result["state"] == "review_ready":
        fresh = fresh_score(job, sim, result["bundle_dir"], test_run, "new")
    v = verdict(fresh, before_fresh)
    if v["ready_to_publish"]:
        v["evidence_video"] = evidence_video(job, sim, result["bundle_dir"], test_run)
    return {
        "training": {
            k: result.get(k) for k in ("state", "reason", "job_id", "bundle_dir")
        },
        "held_out": (result.get("test") or {}).get("candidate"),
        "fresh": fresh,
        "current_on_fresh": before_fresh,
        **v,
    }


def optimize(job: Job, sim: str, pictures: int, test_pictures: int, seed: int) -> dict:
    current = lineage_current(sim)
    if current is None:
        job.step("no_model_yet", note="nothing to optimize: making a first model")
        return make(job, sim, pictures, test_pictures, "balanced", seed)
    tag = job.status["job"]
    test_run = record(job, sim, f"fac-{sim}-{tag}-test", test_pictures, seed + 5000)
    extra = record(job, sim, f"fac-{sim}-{tag}-train", pictures, seed)
    # the current model's own recordings plus the new one: strictly more data
    runs = sorted(set(training_runs_of(sim, current)) | {extra})
    before = fresh_score(job, sim, current["bundle_dir"], test_run, "current")
    tries = []
    for effort in ("balanced", "advanced"):  # bounded: at most two trainings
        result = train(job, sim, runs, effort)
        fresh = None
        if result["state"] == "review_ready":
            fresh = fresh_score(
                job, sim, result["bundle_dir"], test_run, f"new ({effort})"
            )
        v = verdict(fresh, before)
        if v["ready_to_publish"]:
            v["evidence_video"] = evidence_video(
                job, sim, result["bundle_dir"], test_run
            )
        tries.append(
            {
                "effort": effort,
                "training": {
                    k: result.get(k)
                    for k in ("state", "reason", "job_id", "bundle_dir")
                },
                "fresh": fresh,
                **v,
            }
        )
        if v["ready_to_publish"]:
            break
    best = next((t for t in tries if t["ready_to_publish"]), tries[-1])
    return {
        "current_model": current["model_id"],
        "current_on_fresh": before,
        "training_runs": [r.name for r in runs],
        "tries": tries,
        "ready_to_publish": best["ready_to_publish"],
        "why": best["why"],
        "best": best,
    }


def measure(job: Job, sim: str, test_pictures: int, seed: int) -> dict:
    """Score the current model on a brand-new recording; no training."""
    current = lineage_current(sim)
    if current is None:
        return {"ready_to_publish": False, "why": "no model yet: use make"}
    tag = job.status["job"]
    test_run = record(job, sim, f"fac-{sim}-{tag}-test", test_pictures, seed + 5000)
    s = fresh_score(job, sim, current["bundle_dir"], test_run, "current")
    return {
        "current_model": current["model_id"],
        "fresh": s,
        "ready_to_publish": False,
        "why": "measurement only; nothing new to publish",
    }


def status() -> dict[str, Any]:
    catalog = json.loads((HERE / "catalog.json").read_text(encoding="utf-8"))
    published = {
        g["id"].replace("highway_env", "highway"): g.get("model")
        for g in catalog["simulators"]
    }
    out = {}
    for sim in RECORDERS:
        cur = lineage_current(sim)
        cand = ((cur or {}).get("metrics") or {}).get("candidate") or {}
        out[sim] = {
            "installed": installed(sim),
            "recordings": len(recordings(sim)),
            "current_model": (cur or {}).get("model_id"),
            "current_job": (cur or {}).get("job_id"),
            "held_out_macro_f1": cand.get("macro_f1"),
            "published": published.get(sim),
        }
    jobs = []
    for f in sorted(JOBS.glob("*/status.json"), key=lambda p: p.stat().st_mtime)[-8:]:
        s = json.loads(f.read_text())
        jobs.append({k: s.get(k) for k in ("job", "sim", "mode", "state", "stage")})
    return {"games": out, "recent_jobs": jobs}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("make", "optimize", "measure"):
        q = sub.add_parser(name)
        q.add_argument("sim", choices=sorted(RECORDERS))
        q.add_argument("--pictures", type=int, default=3000)
        q.add_argument("--test-pictures", type=int, default=1000)
        q.add_argument("--seed", type=int, default=int(time.time()) % 100000)
        q.add_argument("--job", help="job id (default: a new one)")
        if name == "make":
            q.add_argument("--effort", default="balanced", choices=EFFORTS)
    sub.add_parser("status")
    sub.add_parser("advise")
    q = sub.add_parser("scores")
    q.add_argument("sim", nargs="?")
    a = p.parse_args(argv)
    if a.cmd == "status":
        print(json.dumps(status(), indent=2, default=str))
        return 0
    if a.cmd == "advise":
        print(json.dumps(advise(), indent=2, default=str))
        return 0
    if a.cmd == "scores":
        print(json.dumps(scores(a.sim), indent=2, default=str))
        return 0
    job = Job(a.job or time.strftime("%m%d-%H%M%S"), a.sim, a.cmd)
    try:
        if a.cmd == "make":
            res = make(job, a.sim, a.pictures, a.test_pictures, a.effort, a.seed)
        elif a.cmd == "measure":
            res = measure(job, a.sim, a.test_pictures, a.seed)
        else:
            res = optimize(job, a.sim, a.pictures, a.test_pictures, a.seed)
        final = job.finish("done", res)
    except Exception as e:  # report, never hide
        final = job.finish(
            "failed", {"error": str(e), "trace": traceback.format_exc()[-2000:]}
        )
    print(json.dumps(final, indent=2, default=str))
    return 0 if final["state"] == "done" else 1


if __name__ == "__main__":
    raise SystemExit(main())
