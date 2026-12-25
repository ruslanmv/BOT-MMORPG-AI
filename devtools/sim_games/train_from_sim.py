"""Train an AutoTeach scene model from a recorded test-world run (development only).

Turns frames recorded by ``metadrive_run.py`` or ``flare_run.py`` into an AutoTeach
dataset (labels = simulator truth, provenance ``simulator_state``), then trains it
with the product's own AutoTeach runner: the same plan check, held-out test split,
evaluation gate and offline export a player gets. Nothing is invented here.

    .venv/bin/python devtools/sim_games/train_from_sim.py metadrive .dev-data/sims/runs/md-drive \
        --effort balanced

``metadrive_steer`` learns the rule-based driver's steering (left, straight or right,
from the steering over the next few steps) for ``metadrive_run.py drive``.

MetaDrive labels use a gap so the test is fair: ``car_close`` (a car within 12 m
ahead, our lane or the next), ``road_clear`` (nothing within 40 m); in-between
frames are left out. Episodes are blocks of consecutive frames, so test frames
never sit right next to training frames.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from bot_mmorpg.plugins.ai_training import dataset as ds  # noqa: E402
from bot_mmorpg.plugins.ai_training import export as ex  # noqa: E402
from bot_mmorpg.plugins.ai_training import runner as rn  # noqa: E402
from bot_mmorpg.plugins.ai_training.advisor import propose_plan  # noqa: E402

SIZE = {
    "metadrive": (160, 90),
    "metadrive_steer": (160, 90),
    "flare": (160, 120),
    "highway": (320, 80),
    "carracing": (96, 84),
    "crafter": (128, 128),
    "vizdoom": (160, 120),
    "lunar": (192, 128),
    "nethack": (189, 182),
    "miniworld": (160, 120),
    "kaz": (320, 180),
    "stk": (224, 126),
    "gfootball": (224, 126),
    "gfootball_own": (224, 126),
    "mujoco": (192, 108),
    "armagetron": (192, 108),
    "openarena": (192, 108),
    "xonotic": (192, 108),
    "veloren": (224, 98),
    "veloren3": (224, 98),
    "highway_drive": (240, 60),
    "flightgear": (224, 126),
    "luanti": (224, 126),
    "supertux": (192, 144),
    "wesnoth": (256, 224),
    "openttd": (224, 160),
    "endless_sky": (240, 128),
    "widelands": (224, 162),
    "stk_drive": (224, 126),
    "carracing_drive": (96, 84),
    "carracing_fine": (96, 84),
    "flare_quest": (160, 120),
    "lunar_pilot": (150, 100),
    "stk_steer": (224, 126),
    "stk_karts": (224, 126),
}
BLOCK = {
    "metadrive": 40,
    "metadrive_steer": 50,
    "flare": 24,
    "highway": 25,
    "carracing": 30,
    "crafter": 30,
    "vizdoom": 30,
    "lunar": 30,
    "nethack": 30,
    "miniworld": 30,
    "kaz": 30,
    "stk": 30,
    "gfootball": 30,
    "gfootball_own": 30,
    "mujoco": 25,
    "armagetron": 20,
    "openarena": 20,
    "xonotic": 20,
    "veloren": 12,
    "veloren3": 12,
    "highway_drive": 20,
    "flightgear": 30,
    "luanti": 30,
    "supertux": 24,
    "wesnoth": 20,
    "openttd": 20,
    "endless_sky": 5,
    "widelands": 24,
    "stk_drive": 40,
    "carracing_drive": 40,
    "carracing_fine": 40,
    "flare_quest": 20,
    "lunar_pilot": 40,
    "stk_steer": 30,
    "stk_karts": 30,
}  # frames per episode (consecutive)


# Games whose recorder writes the label as `scene` (None = left out on purpose).
SCENE_CLASSES = {
    "flare": ["walking", "inventory", "character", "powers", "log", "game_menu"],
    "highway": ["lane_1", "lane_2", "lane_3", "lane_4"],
    "carracing": ["left_turn", "straight", "right_turn"],
    "crafter": ["grass", "tree", "water", "stone", "sand"],
    "vizdoom": ["left", "center", "right", "none"],
    "lunar": ["pad_left", "pad_below", "pad_right"],
    "nethack": ["creature", "doorway", "open"],
    "miniworld": ["left", "ahead", "right", "not_visible"],
    "kaz": ["danger", "safe"],
    "stk": ["left_turn", "straight", "right_turn"],
    "gfootball": ["defence", "midfield", "attack"],
    "gfootball_own": ["ours", "theirs", "loose"],
    "mujoco": ["standing", "falling", "down"],
    "armagetron": ["early", "mid", "late"],
    "openarena": ["oa_dm1", "oa_dm4", "oa_dm7", "islanddm", "am_lavaarena"],
    "xonotic": ["stormkeep", "solarium", "glowplant", "afterslime", "catharsis"],
    "veloren": ["dawn", "noon", "dusk", "night"],
    "veloren3": ["day", "twilight", "night"],  # dawn + dusk merged
    "highway_drive": ["lane_left", "keep", "lane_right", "faster", "slower"],
    "flightgear": ["bank_left", "level", "bank_right"],
    "wesnoth": ["loyalists", "rebels", "northerners", "undead", "knalgans", "drakes"],
    "openttd": ["temperate", "arctic", "tropic", "toyland"],
    "endless_sky": ["landed", "flying", "map", "info"],
    "widelands": ["summer", "winter", "desert", "wasteland"],
    # G02 driving student: steering bins labelled by the pursuit teacher (stk_drive.py)
    "stk_drive": ["hard_left", "left", "straight", "right", "hard_right"],
    "carracing_drive": ["hard_left", "left", "straight", "right", "hard_right"],
    "lunar_pilot": ["noop", "left", "main", "right"],
    # the published model's three answers; night is weak (only 6 Halloween levels exist)
    "supertux": ["ice", "forest", "night"],
    "luanti": [
        "sky",
        "ground",
        "tree",
        "leaves",
        "stone",
        "water",
        "sand",
    ],  # snow: too rare in our seeds
}
UNBALANCED = (
    "flare",
    "highway",
)  # already even; the rest are thinned to 2-3x


def metadrive_label(row: dict) -> str | None:
    ahead = [a for a, x in row.get("nearby", []) if a > 0 and abs(x) <= 5.5]
    m = min(ahead) if ahead else 99.0
    return "car_close" if m <= 12 else ("road_clear" if m > 40 else None)


def load_rows(sim: str, runs: list[Path], balanced: bool = True):
    rows = []
    for run in runs:
        for line in open(run / "truth.jsonl"):
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue  # a recording still in progress may end mid-line
            if (run / row["frame"]).exists():
                row["path"] = run / row["frame"]
                rows.append(row)
    if sim == "metadrive":
        classes = ["car_close", "road_clear"]
        for r in rows:
            r["label"] = metadrive_label(r)
    elif (
        sim == "metadrive_steer"
    ):  # copy the rule-based driver's steering from the picture
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from metadrive_run import STEER_BINS, smoothed_steering, steer_bin

        classes = list(STEER_BINS)
        for r, s in zip(rows, smoothed_steering(rows)):
            r["label"] = steer_bin(s)
    elif (
        sim == "flare_quest"
    ):  # the Flare quest teacher's actions (devtools/flare_quest/lesson.py); only those used
        from collections import Counter

        n = Counter(r.get("scene") for r in rows)
        classes = sorted(
            c for c in n if c and n[c] >= 30
        )  # actions with < 30 pictures are left out
        for r in rows:
            r["label"] = r.get("scene")
    elif (
        sim == "carracing_fine"
    ):  # v2 smooth steering: 9 finer steering positions from the teacher's exact value
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from cr_drive import FINE_BINS, fine_bin

        classes = list(FINE_BINS)
        for r in rows:
            r["label"] = fine_bin(r["teacher_steer"]) if "teacher_steer" in r else None
    elif sim == "stk_karts":  # another kart close ahead, from the karts' positions
        classes = ["kart_close", "clear"]
        for r in rows:
            r["label"] = r.get("karts_scene")
    elif sim == "stk_steer":  # copy the SuperTuxKart AI's steering from the picture
        classes = ["steer_left", "straight", "steer_right"]
        for i, r in enumerate(rows):
            nxt = rows[i + 1] if i + 1 < len(rows) else r
            same = nxt.get("track") == r.get("track") and nxt.get("episode") == r.get(
                "episode"
            )
            s = (r["steer"] + (nxt["steer"] if same else r["steer"])) / 2
            r["label"] = (
                "steer_left"
                if s < -0.3
                else "steer_right"
                if s > 0.3
                else "straight"
                if abs(s) < 0.1
                else None
            )
    elif (
        sim == "veloren3"
    ):  # same recordings as "veloren"; dawn and dusk look alike, so one "twilight" class
        classes = SCENE_CLASSES[sim]
        merge = {
            "noon": "day",
            "dawn": "twilight",
            "dusk": "twilight",
            "night": "night",
        }
        for r in rows:
            r["label"] = merge.get(r.get("scene"))
    else:
        classes = SCENE_CLASSES[sim]
        for r in rows:
            r["label"] = r.get("scene")
    rows = [r for r in rows if r["label"] in classes]
    if not balanced or sim in UNBALANCED:
        return classes, rows
    # "car close" is lopsided (heavy traffic): at most 2x. Steering keeps every turn
    # and thins out "straight" to 3x the rarest turn.
    return classes, balance(
        rows,
        classes,
        ratio={
            "metadrive_steer": 3.0,
            "luanti": 6.0,
            "supertux": 6.0,
            "endless_sky": 4.0,
            "flare_quest": 6.0,
        }.get(sim, 2.0),
    )


def balance(rows: list, classes: list, ratio: float = 2.0) -> list:
    """Keep at most `ratio` x the rarest class of each label, taking every Nth frame
    so the kept frames stay in time order. A model that always answers the common
    label must not look good."""
    counts = {c: sum(1 for r in rows if r["label"] == c) for c in classes}
    cap = int(max(1, min(v for v in counts.values() if v)) * ratio)
    out, seen = [], {c: 0 for c in classes}
    for r in rows:
        c = r["label"]
        stride = max(1.0, counts[c] / cap)
        if seen[c] % stride < 1.0:
            out.append(r)
        seen[c] += 1
    return out


def dedup_rows(rows: list, threshold: float) -> list:
    """Lab-2 (optional, off by default): drop near-duplicate frames. A frame is dropped when its 32x18 grey
    thumbnail differs from the previous KEPT frame of the same episode by less than `threshold` (mean absolute
    difference, 0-255). Standing still, menus and slow pans then count once instead of many times."""
    if threshold <= 0:
        return rows
    out, last = [], {}
    for r in rows:
        ep = r.get("episode") or r.get("track") or ""
        g = np.asarray(Image.open(r["path"]).convert("L").resize((32, 18)), np.float32)
        prev = last.get(ep)
        if prev is not None and float(np.abs(g - prev).mean()) < threshold:
            continue
        last[ep] = g
        out.append(r)
    return out


def build_dataset(
    sim: str, runs: list[Path], root: Path, dataset_id: str, dedup: float = 0.0
) -> dict:
    classes, rows = load_rows(sim, runs)
    rows = dedup_rows(rows, dedup)
    w = ds.DatasetWriter(
        root,
        dataset_id,
        purpose=f"Scene recognition in the {sim} test world (development only)",
        game_id="custom",
        platform_id="steam_pc",
        label_classes=classes,
        source=f"devtools/sim_games {sim} runs " + ", ".join(r.name for r in runs),
    )
    if w.episode_ids:
        raise SystemExit(f"dataset {dataset_id} already exists in {root}")
    block, size = BLOCK[sim], SIZE[sim]
    for e, start in enumerate(range(0, len(rows), block)):
        chunk = rows[start : start + block]
        if len(chunk) < 4:
            break
        frames = np.stack(
            [
                np.asarray(Image.open(r["path"]).convert("RGB").resize(size), np.uint8)
                for r in chunk
            ]
        )
        labels = np.array([classes.index(r["label"]) for r in chunk], np.int64)
        w.add_episode(f"ep-{e:04d}", frames, labels, provenance="simulator_state")
    w.save()
    counts = {c: sum(1 for r in rows if r["label"] == c) for c in classes}
    return {"dataset_id": dataset_id, "frames": len(rows), "per_class": counts}


def train(
    root: Path,
    dataset_id: str,
    effort: str,
    seed: int | None = None,
    compact_batches: bool = False,
) -> dict:
    sel = {
        "game_id": "custom",
        "platform_id": "steam_pc",
        "connector_id": "steam_pc_window",
        "mode": "visual_only",
        "task_id": "scene_recognition",
        "effort": effort,
        "teacher_route": "none",
        "dataset_id": dataset_id,
    }
    plan = propose_plan(sel, hardware={"cuda": False})
    if seed is not None:  # Lab experiments only; default keeps the plan's own seed
        plan.seed = seed
    plan = plan.validate()
    mgr = rn.AutoTeachManager(
        root, compact_batches=compact_batches
    )  # PR #194: opt-in, default eager
    with ex.deny_network():  # training and evaluation are fully offline
        rec = mgr.start(plan.to_dict(), plan.plan_hash, run_async=False)
    return {
        "state": rec.state,
        "reason": rec.reason,
        "test": rec.metrics.get("test"),
        "gate": rec.metrics.get("gate"),
        "model_id": rec.artifacts.get("model_id"),
        "bundle_dir": rec.artifacts.get("bundle_dir"),
        "job_id": rec.job_id,
    }


def _peak_rss_mib():
    """Peak memory of this process in MiB, measured on every system: `resource` is Unix-only (gpu_train on the Windows
    PC failed on it) and psutil is not one of our dependencies, so Windows asks its own API (psapi) directly."""
    try:
        import resource

        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    except ImportError:
        return _windows_peak_mib()


def _windows_peak_mib():
    """PeakWorkingSetSize from GetProcessMemoryInfo; None only where that API does not exist."""
    import ctypes

    windll = getattr(ctypes, "windll", None)
    if windll is None:
        return None

    class Counters(ctypes.Structure):  # PROCESS_MEMORY_COUNTERS
        _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong)] + [
            (n, ctypes.c_size_t)
            for n in (
                "PeakWorkingSetSize",
                "WorkingSetSize",
                "QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage",
                "QuotaPeakNonPagedPoolUsage",
                "QuotaNonPagedPoolUsage",
                "PagefileUsage",
                "PeakPagefileUsage",
            )
        ]

    c = Counters()
    c.cb = ctypes.sizeof(Counters)
    k32, psapi = windll.kernel32, windll.psapi
    k32.GetCurrentProcess.restype = (
        ctypes.c_void_p
    )  # a pseudo handle (-1): must not be cut to 32 bits
    psapi.GetProcessMemoryInfo.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(Counters),
        ctypes.c_ulong,
    ]
    if not psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb):
        return None
    return round(c.PeakWorkingSetSize / 2**20, 1)


def provenance_record(
    sim: str, runs, dataset_id: str, built: dict, result: dict, args, wall_s: float
) -> dict:
    """Training provenance and resources for one run (written next to the dataset; nothing here is guessed)."""
    import hashlib
    import os
    import platform
    import subprocess as sp

    def git(*a):
        try:
            return (
                sp.run(
                    ["git", *a],
                    capture_output=True,
                    text=True,
                    cwd=Path(__file__).resolve().parents[2],
                ).stdout.strip()
                or None
            )
        except OSError:
            return None

    try:
        import torch

        torch_v, threads = torch.__version__, torch.get_num_threads()
    except Exception:  # noqa: BLE001
        torch_v, threads = None, None
    fp = hashlib.sha256()
    for r in sorted(str(x) for x in runs):
        t = Path(r) / "truth.jsonl"
        fp.update(t.read_bytes() if t.is_file() else r.encode())
    mem = None
    try:
        mem = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30, 1)
    except (ValueError, OSError, AttributeError):
        pass
    return {
        "schema": "training-provenance.v1", "game": sim, "runs": [str(r) for r in runs], "dataset_id": dataset_id,
        "frames": built.get("frames"), "per_class": built.get("per_class"),
        "recordings_fingerprint_sha256": fp.hexdigest(), "seed": args.seed, "effort": args.effort,
        "compact_batches": bool(getattr(args, "compact_batches", False)), "dedup": args.dedup,
        "model_id": result.get("model_id"), "state": result.get("state"), "test": result.get("test"),
        "code_revision": git("rev-parse", "HEAD"), "code_dirty": bool(git("status", "--porcelain")),
        "environment": {"python": platform.python_version(), "torch": torch_v, "threads": threads,
                        "machine": platform.machine(), "cpu_count": os.cpu_count(), "ram_gib": mem},
        "resources": {"wall_s": round(wall_s, 1), "peak_rss_mib": _peak_rss_mib(),
                      "gpu": False, "cost_usd": 0},
        "command": "devtools/sim_games/train_from_sim.py " + " ".join(sys.argv[1:]),
    }  # fmt: skip


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("sim", choices=sorted(SIZE))
    p.add_argument("runs", nargs="+", help="one or more recorded run folders")
    p.add_argument(
        "--data-root",
        help="default: .dev-data/sims/autoteach-<sim> (one model history per game)",
    )
    p.add_argument("--dataset-id")
    p.add_argument(
        "--effort", default="balanced", choices=["quick", "balanced", "advanced"]
    )
    p.add_argument("--seed", type=int, help="training seed (default: the plan's own)")
    p.add_argument(
        "--dedup",
        type=float,
        default=0.0,
        help="Lab-2: drop near-duplicate frames (thumbnail difference below this, 0-255); 0 = off (default)",
    )
    p.add_argument(
        "--compact-batches",
        action="store_true",
        help="Lab (PR #194): keep frames uint8 and normalise per batch; default off (eager, unchanged)",
    )
    args = p.parse_args(argv)
    runs = [Path(r) for r in args.runs]
    root = Path(args.data_root or f".dev-data/sims/autoteach-{args.sim}")
    dataset_id = args.dataset_id or f"{args.sim}-{runs[0].name}"
    t0 = time.perf_counter()
    built = build_dataset(
        args.sim, runs, root / "premium" / "datasets", dataset_id, dedup=args.dedup
    )
    result = train(
        root,
        dataset_id,
        args.effort,
        seed=args.seed,
        compact_batches=args.compact_batches,
    )
    prov = provenance_record(
        args.sim, runs, dataset_id, built, result, args, time.perf_counter() - t0
    )
    pdir = root / "premium" / "provenance"
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / f"{result.get('model_id') or dataset_id}.json").write_text(
        json.dumps(prov, indent=1, default=str)
    )
    print(
        json.dumps(
            {"dataset": built, "training": result, "provenance": str(pdir)},
            indent=2,
            default=str,
        )
    )
    return 0 if result["state"] == "review_ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
