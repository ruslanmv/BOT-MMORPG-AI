"""Private Warm Up continuous-control experiment. No test stages or live input."""

import argparse
import io
import json
from pathlib import Path
import random
from statistics import mean

import numpy as np

from bot_mmorpg.plugins.gameplay import trigger_rally as runtime

from . import teacher
from .fetch import HERE, PROJECT, ROOT, digest, require_dev, target, verify_runtime
from .smoke import course

WORK = ROOT.parent / "trigger-rally-student"
TRAIN = (0, *range(101, 109))
CHECK = tuple(range(801, 811))
DRIVERS = ("student", "teacher", "straight", "random", "heuristic")


def _bytes(data):
    return json.dumps(
        data, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def _save(path, data):
    if path.is_symlink():
        raise ValueError("Symlink in development output")
    payload = data if isinstance(data, bytes) else _bytes(data)
    if path.exists():
        if path.read_bytes() != payload:
            raise FileExistsError(f"Refusing to overwrite {path}")
    else:
        with path.open("xb") as stream:
            stream.write(payload)


def _sha(path):
    if path.is_symlink():
        raise ValueError("Symlink in development output")
    return digest(path.read_bytes())


def _inputs():
    require_dev()
    verify_runtime()
    engine = _sha(target("drive"))
    if engine != target("drive.sha256").read_text():
        raise ValueError("Modified PSim engine")
    sources = [
        HERE / name
        for name in ("student.py", "teacher.py", "smoke.py", "fetch.py", "drive.cpp")
    ] + [Path(runtime.__file__)]
    protocol = (
        (PROJECT / "docs/trigger-rally-student.md")
        .read_text()
        .split("## Reproduction")[0]
    )
    return dict(
        engine_sha256=engine,
        source_sha256=digest(_bytes([protocol, *map(_sha, sources)])),
    )


def road():
    straight, route, goals, first, *_ = course()
    if first != 1 or len(goals) != 4 or straight[0] != (444, -300):
        raise ValueError("Only the Warm Up development course is supported")
    return route, goals


def disturbances(seed):
    """Fixed in simulated time. Drivers cannot change the schedule."""
    rng = random.Random(seed)
    offsets = [0.0] * teacher.LIMIT
    if seed:
        for i in range(30, teacher.LIMIT, 60):
            offsets[i : i + 6] = [rng.uniform(-0.18, 0.18)] * 6
    return offsets


def rollout(route, goals, seed, driver, model=None, lessons=None, frames=None):
    if driver not in DRIVERS or (
        lessons is not None and (driver != "teacher" or seed not in TRAIN)
    ):
        raise ValueError("Invalid driving lesson or driver")
    offsets = disturbances(seed)
    if driver == "random":
        model = _model(_init(seed))

    def policy(i, obs):
        if driver in ("student", "random"):
            clean = runtime.predict(model, obs)
        elif driver == "heuristic":
            clean = teacher.controls((obs[0], 0, obs[2]))
        else:
            clean = teacher.controls(obs, steer=driver != "straight")
        applied = (
            (teacher.clamp(clean[0] + offsets[i], -1, 1), 1.0, 0.0)
            if offsets[i]
            else clean
        )
        if lessons is not None:
            lessons.append((*obs, *clean, *applied, seed, i))
        return applied

    return teacher.drive(route, goals, policy=policy, frames=frames)


def qualified(run):
    return (
        len(run["times"]) == 4
        and not run["reset"]
        and run["adjusted_s"] <= teacher.TARGET
    )


def teach(work=WORK):
    inputs = _inputs()
    work.mkdir(parents=True, exist_ok=True)
    route, goals = road()
    lessons, outcomes = [], []
    for seed in TRAIN:
        run = rollout(route, goals, seed, "teacher", lessons=lessons)
        outcomes.append(dict(seed=seed, **run))
        if not qualified(run):
            raise ValueError(f"Teacher failed on development seed {seed}: {run}")
    data = io.BytesIO()
    np.savez_compressed(data, lessons=np.asarray(lessons, dtype=np.float64))
    summary = dict(
        **inputs,
        rows=len(lessons),
        episodes=len(TRAIN),
        lessons_sha256=digest(data.getvalue()),
        outcomes=outcomes,
    )
    _save(work / "lessons.npz", data.getvalue())
    _save(work / "lessons.json", summary)
    return summary


def _init(seed):
    rng = np.random.default_rng(seed)
    width = runtime.WIDTH
    return [
        rng.normal(0, 0.4, (3, width)),
        rng.normal(0, 0.15, width),
        rng.normal(0, 0.15, (width, 3)),
        np.zeros(3),
    ]


def _model(params):
    return runtime.validate_model(
        dict(
            format=runtime.FORMAT,
            **{k: v.tolist() for k, v in zip(("w1", "b1", "w2", "b2"), params)},
        )
    )


def fit(lessons):
    """Behavior cloning with Adam. Mirror left/right, keeping both pedals."""
    if (
        lessons.ndim != 2
        or lessons.shape[1] != 11
        or not len(lessons)
        or not np.isfinite(lessons).all()
    ):
        raise ValueError("Expected finite driving lessons")
    examples = lessons[:, :6]
    data = np.vstack((examples, examples * [-1, -1, 1, -1, 1, 1]))
    rng = np.random.default_rng(42)
    params = _init(42)
    m = [np.zeros_like(p) for p in params]
    v = [np.zeros_like(p) for p in params]
    step = 0
    for epoch in range(60):
        rate = 0.004 if epoch < 45 else 0.0006
        rng.shuffle(data)
        for start in range(0, len(data), 128):
            batch = data[start : start + 128]
            x, y = batch[:, :3], batch[:, 3:]
            w1, b1, w2, b2 = params
            hidden = np.maximum(0, x @ w1 + b1)
            error = (hidden @ w2 + b2 - y) / len(x)
            back = (error @ w2.T) * (hidden > 0)
            grads = (x.T @ back, back.sum(0), hidden.T @ error, error.sum(0))
            step += 1
            for j, (p, grad) in enumerate(zip(params, grads)):
                m[j] = 0.9 * m[j] + 0.1 * grad
                v[j] = 0.999 * v[j] + 0.001 * grad**2
                p -= (
                    rate
                    * (m[j] / (1 - 0.9**step))
                    / (np.sqrt(v[j] / (1 - 0.999**step)) + 1e-8)
                )
    return _model(params)


def _evidence(work):
    expected = dict(**_inputs(), lessons_sha256=_sha(work / "lessons.npz"))
    info = json.loads((work / "lessons.json").read_bytes())
    if (
        any(info.get(k) != v for k, v in expected.items())
        or tuple(r["seed"] for r in info["outcomes"]) != TRAIN
        or not all(map(qualified, info["outcomes"]))
    ):
        raise ValueError("Changed inputs or failed teacher gate")
    return dict(**expected, teacher_sha256=_sha(work / "lessons.json"))


def train(work=WORK):
    evidence = _evidence(work)
    with np.load(work / "lessons.npz", allow_pickle=False) as archive:
        rows = archive["lessons"]
    if set(rows[:, 9]) != set(TRAIN):
        raise ValueError("Wrong set of training runs")
    model = fit(rows)
    _save(work / "model.json", model)
    freeze = dict(
        **evidence,
        model_sha256=_sha(work / "model.json"),
        training=list(TRAIN),
        development=list(CHECK),
    )
    _save(work / "freeze.json", freeze)
    return freeze


def verify(work=WORK):
    freeze = json.loads((work / "freeze.json").read_bytes())
    if freeze != dict(
        **_evidence(work),
        model_sha256=_sha(work / "model.json"),
        training=list(TRAIN),
        development=list(CHECK),
    ):
        raise ValueError("Warm Up freeze mismatch")
    runtime.load_model(work / "model.json")
    return freeze


def drive_student(work=WORK):
    verify(work)
    return rollout(*road(), 0, "student", runtime.load_model(work / "model.json"))


def summarize(rows):
    finishes = [r for r in rows if len(r["times"]) == 4 and not r["reset"]]
    return dict(
        attempts=len(rows),
        finishes=len(finishes),
        passes=sum(map(qualified, rows)),
        mean_checkpoints=mean(len(r["times"]) for r in rows),
        resets=sum(r["reset"] for r in rows),
        mean_offroad_s=round(mean(r["offroad_s"] for r in rows), 3),
        mean_adjusted_s=round(mean(r["adjusted_s"] for r in finishes), 3)
        if finishes
        else None,
        mean_finish_s=round(mean(r["seconds"] for r in finishes), 3)
        if finishes
        else None,
        runs=rows,
    )


def passed(stats):
    student = stats["student"]
    return (
        all(stats[k]["attempts"] == 10 for k in DRIVERS)
        and stats["teacher"]["passes"] == 10
        and student["resets"] == 0
        and student["passes"]
        >= max(
            9,
            stats["straight"]["passes"] + 8,
            stats["random"]["passes"] + 8,
            stats["heuristic"]["passes"],
        )
    )


def trace(work=WORK):
    freeze = verify(work)
    report = json.loads((work / "report.json").read_bytes())
    if (
        report["freeze_sha256"] != _sha(work / "freeze.json")
        or report["model_sha256"] != freeze["model_sha256"]
        or report["trace_sha256"] != _sha(work / "trace.json")
        or report["seed"] != CHECK[0]
        or report["passed"] != passed(report)
    ):
        raise ValueError("Changed development report or trace")
    return dict(seed=report["seed"], trace_sha256=report["trace_sha256"])


def benchmark(work=WORK):
    freeze = verify(work)
    if (work / "report.json").exists():
        trace(work)
        return json.loads((work / "report.json").read_bytes())
    route, goals = road()
    model = runtime.load_model(work / "model.json")
    capture = dict(
        hz=teacher.HZ, route=route, goals=goals, seed=CHECK[0], student=[], teacher=[]
    )
    rows = {name: [] for name in DRIVERS}
    with (work / "started.json").open("xb") as stream:
        stream.write(_bytes(freeze))
    for seed in CHECK:
        for driver in DRIVERS:
            frames = capture.get(driver) if seed == CHECK[0] else None
            run = rollout(route, goals, seed, driver, model, frames=frames)
            rows[driver].append(dict(seed=seed, **run))
    if freeze != verify(work):
        raise ValueError("Changed driver during comparison")
    _save(work / "trace.json", capture)
    stats = {k: summarize(v) for k, v in rows.items()}
    report = dict(
        **stats,
        passed=passed(stats),
        scope="Warm Up development only",
        model_sha256=freeze["model_sha256"],
        freeze_sha256=_sha(work / "freeze.json"),
        trace_sha256=_sha(work / "trace.json"),
        seed=CHECK[0],
    )
    _save(work / "report.json", report)
    return report


if __name__ == "__main__":
    functions = dict(teach=teach, train=train, benchmark=benchmark, trace=trace)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=functions)
    result = functions[parser.parse_args().stage]()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result.get("passed", True) else 1)
