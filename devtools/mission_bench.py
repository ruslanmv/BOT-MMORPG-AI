"""Benchmark the AI Mission Manager's three picture networks on IDENTICAL missions (dev only).

  record   the teacher plays training worlds; pictures + the teacher's action + world events are saved
  train    one network (--arch mnv3 | mnv3_tcn | effnet_lstm) learns from exactly the same recordings
  dagger   the student plays, the teacher says what it should have pressed (lessons from its own mistakes)
  eval     every player runs the same missions (same seeds, same limits) through the MissionManager
  events   Train EventNet or replay --model on the selected --test split without training

Seeds never mix: training 100-899, test 900-959 (v1) and 1900-1959 (v2, improved versions) (rule in docs/ai-mission-manager.md, written before any result).

  python devtools/mission_bench.py record --out .dev-data/mission/rec
  python devtools/mission_bench.py train --arch mnv3_tcn --data .dev-data/mission/rec --out .dev-data/mission/mnv3_tcn
  python devtools/mission_bench.py eval --models .dev-data/mission --out docs/mission-results/bench.json
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bot_mmorpg.plugins.mission import manager as M  # noqa: E402
from bot_mmorpg.plugins.mission import policies as P  # noqa: E402
from bot_mmorpg.plugins.mission import report as R  # noqa: E402
from bot_mmorpg.plugins.mission import spec as S  # noqa: E402
from bot_mmorpg.plugins.mission.world import EVENTS, MissionWorld  # noqa: E402

KINDS = S.KINDS
TEST_SET = "v1"
TRAIN, TEST = range(100, 900), range(900, 960)
TESTS = {
    "v1": range(900, 960),
    "v2": range(1900, 1960),
}  # v2: new worlds for improved versions (docs/ai-mission-manager.md)
TARGET = {"farm": 8, "fight": 10, "travel": 3}
LIMITS = S.Limits(max_attempts=2, max_steps=150, max_seconds=600, max_actions=400)
STEPS, CLIP = 90, 16


def play_episode(seed, kind, teacher, student=None, beta=1.0, rnd=None, trace=None):
    """Return frames, teacher labels and events. Optionally save the driving decisions in trace."""
    w = MissionWorld()
    f = w.reset(seed)
    teacher.reset(kind)
    if student is not None:
        student.reset(kind)
    frames, acts, evs = [], [], []
    proposals, executed, drivers = [], [], []
    goal_step = None
    for _ in range(STEPS):
        a_t = teacher.act(f, w)
        teacher_drives = student is None or rnd.random() < beta
        # A teacher takeover still contributes one frame to the student's memory.
        if isinstance(student, P.ModelPlayer):
            proposal = student.propose(f)
        elif not teacher_drives:
            proposal = student.act(f, None)
        else:
            proposal = None
        a = a_t if teacher_drives else proposal
        frames.append(f)
        acts.append(a_t)
        f, _, done, info = w.step(a)
        if isinstance(student, P.ModelPlayer):
            student.commit(a)
        if trace is not None:
            # Count the action that actually reached the target, even on a
            # student takeover or a skill that defeats two monsters at once.
            if goal_step is None and w.state()[S.GOAL_FIELD[kind]] >= TARGET[kind]:
                goal_step = len(acts)
            proposals.append(-1 if proposal is None else proposal)
            executed.append(a)
            drivers.append("teacher" if teacher_drives else "student")
        evs.append([int(e in info["events"]) for e in EVENTS])
        if done:
            break
    if trace is not None:
        trace.update(
            proposal=proposals,
            executed=executed,
            driver=drivers,
            active_steps=goal_step if goal_step is not None else len(acts),
        )
    return np.stack(frames), np.array(acts, np.int64), np.array(evs, np.uint8)


def cmd_record(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    seeds = list(TRAIN)[: a.episodes]
    for i, seed in enumerate(seeds):
        kind = KINDS[i % 3]
        fr, ac, ev = play_episode(seed, kind, P.Teacher())
        np.savez_compressed(
            out / f"{kind}-{seed}.npz",
            frames=fr,
            acts=ac,
            events=ev,
            kind=KINDS.index(kind),
        )
    print(json.dumps({"episodes": len(seeds), "out": str(out)}))


def load(dirs):
    eps = []
    for d in dirs:
        for p in sorted(Path(d).glob("*.npz")):
            z = np.load(p, allow_pickle=False)
            eps.append((z["frames"], z["acts"], z["events"], int(z["kind"])))
    return eps


def train(net, eps, epochs, target="acts", lr=1e-3, seed=0):
    import torch
    import torch.nn.functional as F

    from bot_mmorpg.plugins.mission.temporal import to_input

    torch.manual_seed(seed)
    rnd = random.Random(seed)
    opt = torch.optim.AdamW(net.parameters(), lr=lr, weight_decay=1e-4)
    if target == "events":  # rare events: weigh "yes" answers up
        rate = np.concatenate([e[2] for e in eps]).mean(0).clip(1e-3, 1)
        pos_w = torch.tensor((1 - rate) / rate, dtype=torch.float32).clamp(max=30)
    net.train()
    for ep in range(epochs):
        clips = [(i, s) for i, e in enumerate(eps) for s in range(rnd.randrange(CLIP), max(1, len(e[0]) - CLIP + 1), CLIP)]  # fmt: skip
        rnd.shuffle(clips)
        tot = 0.0
        for b in range(0, len(clips), 8):
            batch = clips[b : b + 8]
            x = torch.stack(
                [to_input(eps[i][0][s : s + CLIP], net.size) for i, s in batch]
            )
            k = torch.tensor([eps[i][3] for i, s in batch])
            if target == "acts":
                y = torch.stack(
                    [torch.as_tensor(eps[i][1][s : s + CLIP]) for i, s in batch]
                )
                out = net(x, k)
                loss = F.cross_entropy(out.flatten(0, 1), y.flatten())
            else:
                y = torch.stack(
                    [torch.as_tensor(eps[i][2][s : s + CLIP]).float() for i, s in batch]
                )
                # an event of step t shows in the picture AFTER that step: picture t+1 answers for event t
                out = net(x)[:, 1:]
                loss = F.binary_cross_entropy_with_logits(
                    out, y[:, :-1], pos_weight=pos_w
                )
            opt.zero_grad()
            loss.backward()
            opt.step()
            tot += float(loss) * len(batch)
        print(
            json.dumps({"epoch": ep + 1, "loss": round(tot / len(clips), 4)}),
            flush=True,
        )
    return net.eval()


def cmd_train(a):
    import torch

    from bot_mmorpg.plugins.mission.temporal import PlayNet

    torch.set_num_threads(a.threads)
    eps = load(a.data.split(","))
    t0 = time.time()
    net = PlayNet(a.arch, size=tuple(a.size), grid=a.grid)
    if a.init:
        net.load_state_dict(torch.load(a.init, weights_only=True))
    train(net, eps, a.epochs, seed=a.seed)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    torch.save(net.state_dict(), out / "model.pt")
    info = {"arch": a.arch, "size": list(net.size), "grid": net.grid, "episodes": len(eps), "frames": int(sum(len(e[0]) for e in eps)), "epochs": a.epochs,
            "seconds": round(time.time() - t0), "params": sum(p.numel() for p in net.parameters())}  # fmt: skip
    (out / "train.json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info))


def student(arch, path):
    import torch

    from bot_mmorpg.plugins.mission.temporal import PlayNet

    info = Path(path).with_name("train.json")
    meta = json.loads(info.read_text()) if info.exists() else {}
    net = PlayNet(
        arch, size=tuple(meta.get("size", (96, 96))), grid=int(meta.get("grid", 1))
    )
    net.load_state_dict(torch.load(path, weights_only=True))
    return P.ModelPlayer(net, arch)


def cmd_dagger(a):
    """The student plays (half the time), the teacher labels every picture: lessons where the student goes wrong."""
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    st, rnd = student(a.arch, a.model), random.Random(a.seed)
    seeds = list(TRAIN)[200 + a.first : 200 + a.first + a.episodes]
    for i, seed in enumerate(seeds):
        kind = KINDS[i % 3]
        trace = {}
        fr, ac, ev = play_episode(
            seed, kind, P.Teacher(), st, beta=a.beta, rnd=rnd, trace=trace
        )
        np.savez_compressed(
            out / f"{kind}-{seed}.npz",
            frames=fr,
            acts=ac,
            events=ev,
            kind=KINDS.index(kind),
            seed=seed,
            **trace,
        )
    print(json.dumps({"episodes": len(seeds), "out": str(out)}))


def run_missions(player):
    rows = []
    for kind in KINDS:
        for s in TESTS[TEST_SET]:
            rows.append(
                M.MissionManager()
                .run(S.MissionSpec(kind, TARGET[kind], LIMITS, seed=s), player)
                .to_dict()
            )
    return rows


def cmd_eval(a):
    import torch

    torch.set_num_threads(a.threads)
    players = [P.Teacher(), P.RandomPlayer(0)] + [student(arch, Path(a.models) / arch / "model.pt") for arch in a.archs.split(",")]  # fmt: skip
    for p, arch in zip(players[2:], a.archs.split(",")):
        p.name = f"{arch}{a.tag}"
    res = {}
    for pl in players:
        rows = run_missions(pl)
        res[pl.name] = {
            "all": R.summary(rows),
            **{k: R.summary([r for r in rows if r["mission"] == k]) for k in KINDS},
        }
        print(json.dumps({pl.name: res[pl.name]["all"]}), flush=True)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    t = TESTS[TEST_SET]
    out.write_text(json.dumps({"test_seeds": [t.start, t.stop - 1], "targets": TARGET, "limits": LIMITS.__dict__, "results": res}, indent=1))  # fmt: skip


def f1(pred, true):
    tp, fp, fn = (
        int((pred & true).sum()),
        int((pred & ~true).sum()),
        int((~pred & true).sum()),
    )
    return round(2 * tp / max(1, 2 * tp + fp + fn), 3)


def cmd_events(a):
    import torch

    from bot_mmorpg.plugins.mission.temporal import EventNet, to_input

    torch.set_num_threads(a.threads)
    net = EventNet("mnv3_tcn", size=tuple(a.size), grid=a.grid)
    if a.model:
        if Path(a.out).resolve() == Path(a.model).resolve():
            raise ValueError("Choose a separate output for the event report")
        net.load_state_dict(torch.load(a.model, map_location="cpu", weights_only=True))
        net.eval()
    else:
        eps = load(a.data.split(","))
        net = train(net, eps, a.epochs, target="events", seed=a.seed)
    seeds = TESTS[a.test]
    test = [
        play_episode(s, KINDS[i % 3], P.Teacher()) + (i % 3,)
        for i, s in enumerate(seeds)
    ]
    P_, T_ = [], []
    with torch.no_grad():
        for fr, _, ev, _ in test:
            # the event of step t shows in the picture AFTER the step: picture t+1 (the last one has no next picture)
            logits = net(to_input(fr[None], net.size))[0]
            P_.append((torch.sigmoid(logits[1:]) > 0.5).numpy())
            T_.append(ev[:-1].astype(bool))
    p, t = np.concatenate(P_), np.concatenate(T_)
    res = {
        e: {"f1": f1(p[:, i], t[:, i]), "true_count": int(t[:, i].sum())}
        for i, e in enumerate(EVENTS)
    }
    res["macro_f1"] = round(
        float(np.mean([res[e]["f1"] for e in EVENTS if res[e]["true_count"]])), 3
    )
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not a.model:
        torch.save(net.state_dict(), out.with_suffix(".pt"))
    out.write_text(
        json.dumps(
            {"test_seeds": [seeds.start, seeds.stop - 1], "events": res}, indent=1
        )
    )
    print(json.dumps(res))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["record", "train", "dagger", "eval", "events"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--data", default=".dev-data/mission/rec")
    ap.add_argument("--arch", default="mnv3")
    ap.add_argument("--archs", default="mnv3,mnv3_tcn,effnet_lstm")
    ap.add_argument("--model")
    ap.add_argument("--models", default=".dev-data/mission")
    ap.add_argument("--init")
    ap.add_argument("--episodes", type=int, default=180)
    ap.add_argument("--epochs", type=int, default=6)
    ap.add_argument("--beta", type=float, default=0.5)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--threads", type=int, default=3)
    ap.add_argument(
        "--size",
        type=int,
        nargs=2,
        default=[96, 96],
        help="picture size the network sees",
    )
    ap.add_argument("--test", default="v1", choices=sorted(TESTS))
    ap.add_argument(
        "--first",
        type=int,
        default=0,
        help="dagger: first training world (keep rounds apart)",
    )
    ap.add_argument(
        "--grid",
        type=int,
        default=1,
        help="1 = average the whole picture, 3 = keep a 3 x 3 map",
    )
    ap.add_argument(
        "--tag", default="", help="eval: added to the network names, e.g. -v2"
    )
    argv = list(sys.argv[1:] if argv is None else argv)
    # Accept a value starting with a dash, such as --tag -v2.
    if "--tag" in argv and argv.index("--tag") + 1 < len(argv):
        i = argv.index("--tag")
        argv[i : i + 2] = [f"--tag={argv[i + 1]}"]
    a = ap.parse_args(argv)
    global TEST_SET
    TEST_SET = a.test
    {
        "record": cmd_record,
        "train": cmd_train,
        "dagger": cmd_dagger,
        "eval": cmd_eval,
        "events": cmd_events,
    }[a.what](a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
