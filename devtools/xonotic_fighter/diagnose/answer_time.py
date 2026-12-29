"""Where does an answer spend its time, and does a faster way of calculating see the same? Without the game.

  python devtools/xonotic_fighter/diagnose/answer_time.py <weights> <folder with practice clips>

Each way answers 15 times a second like in a match: a graphics card with pauses in between is slower than a busy one."""

import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(HERE), str(HERE.parent / "windows_pc"), str(HERE.parents[1])]
import gentle  # noqa: E402

from devtools.xonotic_fighter.temporal.motor import decode  # noqa: E402
from devtools.xonotic_fighter.temporal.vision import load_eyes  # noqa: E402


def pictures(folder: Path, n: int) -> np.ndarray:
    out = []
    files = sorted(folder.glob("*.npz"))
    for f in files:
        with np.load(f, allow_pickle=False) as z:
            key = next(k for k in z.files if z[k].ndim == 4 and z[k].shape[-1] == 3)
            p = z[key]
            out.append(p[:: max(1, len(p) // (n // len(files) + 1))])
    return np.concatenate(out)[:n]


def main() -> None:
    gentle.begin("Xonotic answer time")
    pics = pictures(Path(sys.argv[2]), 120)
    state = torch.load(sys.argv[1], map_location="cuda", weights_only=True)
    motion = torch.zeros(1, 3, device="cuda")

    def net():
        return load_eyes(state).cuda().eval()

    plain = net()

    def one_call(inside, kind, order):
        """All steps recorded once on the card, then started with one call."""
        inside = inside.to(dtype=kind, memory_format=order)
        room = torch.zeros(1, 3, *pics.shape[1:3], device="cuda", dtype=kind)
        room, still = room.contiguous(memory_format=order), motion.to(kind)
        with torch.inference_mode():
            for _ in range(5):
                inside(room, still, None, temporal=False)
            plan = torch.cuda.CUDAGraph()
            with torch.cuda.graph(plan):
                result = inside(room, still, None, temporal=False)

        def answer(x):
            room.copy_(x)
            plan.replay()
            return result

        answer.keep = (
            inside  # the plan reads the weights: they must stay where they are
        )
        return answer

    rows = torch.contiguous_format
    ways = {
        "now": lambda x: plain(x, motion, None, temporal=False),
        "one call": one_call(net(), torch.float32, rows),
        "one call, half": one_call(net(), torch.float16, rows),
    }
    truth = None
    for pace in (15,):
        for name, way in ways.items():
            parts, outs = [], []
            with torch.inference_mode():
                for i, p in enumerate(pics):
                    due = time.perf_counter() + (1 / pace if pace else 0)
                    a = time.perf_counter()
                    x = torch.from_numpy(p.copy()).cuda().permute(2, 0, 1)[None].float() / 127.5 - 1  # fmt: skip
                    torch.cuda.synchronize()
                    b = time.perf_counter()
                    o = way(x)
                    torch.cuda.synchronize()
                    c = time.perf_counter()
                    o = o._replace(screen=o.screen.float().cpu(), team=o.team.float().cpu(), local=o.local.float().cpu(), fused=o.fused.float().cpu())  # fmt: skip
                    d = time.perf_counter()
                    decode(o.local[0], 0), decode(o.fused[0], 0)
                    e = time.perf_counter()
                    outs.append(o.local[0, :3])
                    if i >= 15:
                        parts.append([1000 * v for v in (b - a, c - b, d - c, e - d, e - a)])  # fmt: skip
                    if due > time.perf_counter():
                        time.sleep(due - time.perf_counter())
            t = list(zip(*parts))
            outs = torch.stack(outs)
            truth = outs if truth is None else truth
            moved = float((outs[:, 0].sigmoid() - truth[:, 0].sigmoid()).abs().max())
            names = ("to_card", "network", "to_processor", "decode", "all")
            print(json.dumps({"way": name, "a_second": pace or "no pause", **{k: round(statistics.median(v), 1) for k, v in zip(names, t)},
                              "all_19_of_20": round(sorted(t[4])[int(len(t[4]) * 0.95)], 1), "biggest_change_in_sureness": round(moved, 4)}), flush=True)  # fmt: skip


if __name__ == "__main__":
    main()
