"""SuperTuxKart Kart Pilot (G02c): record teacher data, train the pilot, drive it (dev only; docs/stk-runnable-design.md).

    xvfb-run -a .dev-data/sims/venv-stk/bin/python devtools/sim_games/stk_pilot.py record --tracks T1,T2 \
        --laps 2 --seed 1 --out RUN [--bundle PILOT --beta 0.5]   # DAgger when --bundle is given
    .dev-data/sims/venv-stk/bin/python devtools/sim_games/stk_pilot.py train --runs RUN1,RUN2 --out PILOT
    xvfb-run -a ... stk_pilot.py drive --tracks T --seed 77 --controller pilot|straight|random|teacher \
        --bundle PILOT --out OUT [--video first.mp4]

Recording keeps, for every step: the frozen encoder's 576 features of the 3D picture (float16), the 64x64 minimap
and the teacher's steering. Mistakes are injected (DART) so recovery is in the data from the first round, and the
countdown is included. Driving uses the shared speed rule, no rescue; a run with no new in-order progress for
150 steps ends as "stuck" (same honest measurement as G02/G02b).
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))

from stk_drive import MAX_NODE_JUMP, lookahead_point, pursuit_steer  # noqa: E402

from bot_mmorpg.plugins.gameplay import kart_pilot as kp  # noqa: E402


def episode(track, controller, *, seed, max_steps, pilot=None, encoder=None, rng=None, beta=1.0, dart=0.0,
            record=None, stuck_steps=150, frames_out=None):  # fmt: skip
    """One lap. controller: teacher | pilot | straight | random. record: list to append steps to (or None)."""
    import numpy as np
    import pystk2
    import torch

    rc = pystk2.RaceConfig(track=track, num_kart=1, laps=1, seed=seed)
    rc.players[0].controller = pystk2.PlayerConfig.Controller.PLAYER_CONTROL
    race = pystk2.Race(rc)
    race.start()
    tr = pystk2.Track()
    tr.update()
    nodes, dists, widths, length = (
        tr.path_nodes,
        tr.path_distance,
        tr.path_width,
        float(tr.length),
    )
    st, a = pystk2.WorldState(), pystk2.Action()
    rnd = rng or random.Random(seed)
    feats, best, confirmed, last_gain, push, push_dir = [], 0.0, 0, 0, 0, 0.0
    finished, stuck, lap_time, steps, off, lat, slow, rescues = (
        False,
        False,
        None,
        0,
        0,
        [],
        0,
        0,
    )
    h = None  # pilot GRU input window of features
    for step in range(max_steps):
        st.update()
        k = st.karts[0]
        node = int(k.node)
        if 0 < node - confirmed <= MAX_NODE_JUMP:
            confirmed, last_gain = node, step
        best = max(best, float(dists[confirmed][1]) / length if confirmed else 0.0)
        d = float(k.distance_down_track)
        teacher = pursuit_steer(
            k.location, k.front, lookahead_point(nodes, dists, length, d, 12.0)
        )
        img = np.asarray(race.render_data[0].image)
        need_obs = controller == "pilot" or record is not None
        if need_obs:
            mmap = kp.minimap(nodes, widths, k.location, k.front)
            views, maps = kp.to_tensors([img], mmap)
            with torch.no_grad():
                f = encoder.features(views)[
                    0, 0
                ]  # the new frame only; older ones are cached
            feats.append(f)
            window = feats[-kp.FRAMES :]
            window = [window[0]] * (kp.FRAMES - len(window)) + window
        t0 = time.perf_counter()
        if controller == "teacher":
            steer = teacher
        elif controller == "straight":
            steer = 0.0
        elif controller == "random":
            steer = rnd.choice(kp.STEER_BINS)
        else:
            with torch.no_grad():
                logits = pilot.forward_features(torch.stack(window)[None], maps)
            steer = kp.STEER_BINS[int(logits.argmax(1))]
        lat.append((time.perf_counter() - t0) * 1000)
        source = controller
        if (
            record is not None
            and pilot is not None
            and controller == "teacher"
            and rnd.random() >= beta
        ):
            with torch.no_grad():  # DAgger: the pilot drives part of the time; the label stays the teacher's
                steer = kp.STEER_BINS[
                    int(
                        pilot.forward_features(torch.stack(window)[None], maps).argmax(
                            1
                        )
                    )
                ]
            source = "pilot"
        if (
            record is not None and dart > 0
        ):  # DART: injected mistakes, labelled with the teacher's correction
            if push > 0:
                steer, push, source = push_dir, push - 1, "mistake"
            elif rnd.random() < dart:
                push, push_dir = rnd.randint(3, 8), rnd.choice([-0.6, -0.25, 0.25, 0.6])
        if record is not None:
            record.append({"feat": f.to(torch.float16).numpy(), "map": mmap, "label": kp.steer_bin(teacher),
                           "episode": f"{track}-{seed}", "step": step, "source": source})  # fmt: skip
        if frames_out is not None:
            frames_out.append(img.copy())
        speed = float(np.linalg.norm(k.velocity))
        acc, brake = kp.speed_rule(speed)
        a.acceleration, a.steer, a.brake, a.drift, a.nitro, a.rescue = (
            acc,
            float(steer),
            brake,
            False,
            False,
            False,
        )
        slow = slow + 1 if (step > 60 and speed < 1.0) else 0
        if (
            record is not None and slow > 30
        ):  # recording only: the game's rescue puts the kart back (never in tests)
            a.rescue, slow, rescues = True, 0, rescues + 1
        off += 0 if k.is_on_road else 1
        race.step(a)
        steps = step + 1
        if int(k.finished_laps) >= 1 or k.has_finished_race:
            finished, lap_time = True, round(float(st.time), 1)
            break
        if record is None and step - last_gain > stuck_steps and step > 60:
            stuck = True
            break
    race.stop()
    del race
    return {"track": track, "controller": controller, "seed": seed, "finished_lap": finished, "lap_time_s": lap_time,
            "best_progress": round(1.0 if finished else best, 3), "off_road_share": round(off / max(1, steps), 3),
            "steps": steps, "stuck": stuck, "rescues": rescues, "ms_per_decision": round(sum(lat) / max(1, len(lat)), 2)}  # fmt: skip


def init_game(width: int = kp.VIEW_W, height: int = kp.VIEW_H):
    import pystk2

    cfg = pystk2.GraphicsConfig.hd()
    cfg.screen_width, cfg.screen_height = (
        width,
        height,
    )  # bigger windows are scaled down for the model
    pystk2.init(cfg)


def cmd_record(a) -> dict:
    import numpy as np

    init_game()
    enc = kp.build_model(pretrained=True).eval()
    pilot = None
    if a.bundle:
        pilot, _ = kp.load(Path(a.bundle))
        enc = pilot
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rng, results, n = random.Random(a.seed), [], 0
    for ti, track in enumerate([t for t in a.tracks.split(",") if t]):
        for lap in range(a.laps):
            seed = a.seed * 1000 + ti * 10 + lap
            rows: list = []
            try:
                res = episode(track, "teacher", seed=seed, max_steps=a.max_steps, pilot=pilot, encoder=enc, rng=rng,
                              beta=a.beta, dart=a.dart, record=rows)  # fmt: skip
            except Exception as e:  # noqa: BLE001 -- some tracks crash the game
                res = {"track": track, "seed": seed, "error": str(e)[:200]}
            if rows:
                np.savez_compressed(out / f"{track}-{seed}.npz", feat=np.stack([r["feat"] for r in rows]),
                                    map=np.stack([r["map"] for r in rows]), label=np.array([r["label"] for r in rows], np.int8),
                                    mistake=np.array([r["source"] == "mistake" for r in rows]))  # fmt: skip
                n += len(rows)
            results.append(res)
            print(json.dumps(res), flush=True)
    summ = {"mode": "record", "steps": n, "dart": a.dart, "beta": a.beta if a.bundle else None,
            "bundle": a.bundle, "results": results}  # fmt: skip
    (out / "summary.json").write_text(json.dumps(summ, indent=1))
    return summ


def load_runs(runs):
    """Every recorded episode -> (feature windows, minimaps, labels), keeping episode order for the 4-frame window."""
    import numpy as np

    W, M, Y = [], [], []
    for r in runs:
        for f in sorted(Path(r).glob("*.npz")):
            z = np.load(f, allow_pickle=False)
            feat, mp, lab = z["feat"].astype(np.float32), z["map"], z["label"]
            idx = np.arange(len(lab))[:, None] + np.arange(-kp.FRAMES + 1, 1)[None]
            W.append(feat[np.clip(idx, 0, None)])
            M.append(mp)
            Y.append(lab.astype(np.int64))
    return np.concatenate(W), np.concatenate(M), np.concatenate(Y)


def cmd_train(a) -> dict:
    import numpy as np
    import torch
    from torch import nn

    torch.manual_seed(a.seed)
    W, M, Y = load_runs([r for r in a.runs.split(",") if r])
    model = kp.build_model(pretrained=True)
    if a.init:
        prev, _ = kp.load(Path(a.init))
        model.load_state_dict(prev.state_dict())
    counts = np.bincount(Y, minlength=len(kp.STEER_BINS)).astype(np.float32)
    weight = torch.tensor((counts.sum() / np.maximum(counts, 1) / len(counts)) ** 0.5)
    lossf = nn.CrossEntropyLoss(weight=weight)
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=1e-4)
    n = len(Y)
    perm = np.random.default_rng(a.seed).permutation(n)
    hold = perm[
        : n // 10
    ]  # a 10% check split (steps), only to report fit; drive checks choose the pilot
    train_i = perm[n // 10 :]
    Wt, Mt, Yt = (
        torch.from_numpy(W),
        torch.from_numpy(M).permute(0, 3, 1, 2),
        torch.from_numpy(Y),
    )
    model.train()
    model.encoder.eval()
    best_acc, best_state, best_ep = (
        -1.0,
        None,
        0,
    )  # keep the best epoch on the held-out check (lesson 2026-12-23)
    for ep in range(a.epochs):
        np.random.default_rng(a.seed + ep).shuffle(train_i)
        tot = 0.0
        for s in range(0, len(train_i), 256):
            b = torch.from_numpy(train_i[s : s + 256])
            maps = Mt[b].float().div(255)
            if a.augment:  # small brightness change on the minimap only (the 3D features are fixed)
                maps = (maps * (0.85 + 0.3 * torch.rand(len(b), 1, 1, 1))).clamp(0, 1)
            loss = lossf(model.forward_features(Wt[b], maps), Yt[b])
            opt.zero_grad()
            loss.backward()
            opt.step()
            tot += float(loss) * len(b)
        model.eval()
        with torch.no_grad():
            hb = torch.from_numpy(hold)
            acc = float(
                (
                    model.forward_features(Wt[hb], Mt[hb].float().div(255)).argmax(1)
                    == Yt[hb]
                )
                .float()
                .mean()
            )
        model.train()
        model.encoder.eval()
        print(
            json.dumps(
                {
                    "epoch": ep + 1,
                    "loss": round(tot / len(train_i), 4),
                    "check_acc": round(acc, 4),
                }
            ),
            flush=True,
        )
        if acc > best_acc:
            best_acc, best_ep = acc, ep + 1
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
    if best_state is not None:
        model.load_state_dict(best_state)
        acc = best_acc
    model.eval()
    man = kp.save(model, Path(a.out), {"trained_on": a.runs, "steps": int(n), "epochs": a.epochs,
                                       "check_acc": round(acc, 4), "best_epoch": best_ep, "class_counts": counts.astype(int).tolist()})  # fmt: skip
    return man


def cmd_drive(a) -> dict:
    init_game(a.width, a.height)
    pilot, enc = None, None
    if a.controller == "pilot":
        pilot, _ = kp.load(Path(a.bundle))
        enc = pilot
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    results = []
    for ti, track in enumerate([t for t in a.tracks.split(",") if t]):
        frames = [] if (a.video and ti == 0) else None
        try:
            res = episode(track, a.controller, seed=a.seed, max_steps=a.max_steps, pilot=pilot, encoder=enc,
                          rng=random.Random(a.seed), frames_out=frames)  # fmt: skip
        except Exception as e:  # noqa: BLE001
            res = {"track": track, "seed": a.seed, "error": str(e)[:200]}
        results.append(res)
        print(json.dumps(res), flush=True)
        if frames:
            _video(frames, a.video)
    ok = [r for r in results if "error" not in r]
    summ = {"mode": "drive", "controller": a.controller, "bundle": a.bundle, "seed": a.seed,
            "laps_finished": sum(r["finished_lap"] for r in ok),
            "mean_best_progress": round(sum(r["best_progress"] for r in ok) / max(1, len(ok)), 3),
            "results": results}  # fmt: skip
    (out / f"summary-{a.controller}.json").write_text(json.dumps(summ, indent=1))
    print(json.dumps({k: v for k, v in summ.items() if k != "results"}))
    return summ


def _video(frames, path):
    import subprocess

    import numpy as np

    h, w = frames[0].shape[:2]
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", "10",
                            "-i", "-", "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", path], stdin=subprocess.PIPE)  # fmt: skip
    for f in frames:
        enc.stdin.write(np.ascontiguousarray(f).tobytes())
    enc.stdin.close()
    enc.wait()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("--tracks", required=True)
    r.add_argument("--laps", type=int, default=2)
    r.add_argument("--seed", type=int, default=1)
    r.add_argument("--max-steps", type=int, default=3000)
    r.add_argument(
        "--dart",
        type=float,
        default=0.03,
        help="chance per step to start an injected mistake",
    )
    r.add_argument("--bundle", help="DAgger: the pilot drives part of the time")
    r.add_argument(
        "--beta",
        type=float,
        default=0.5,
        help="DAgger: share of steps the teacher drives",
    )
    r.add_argument("--out", required=True)
    t = sub.add_parser("train")
    t.add_argument("--runs", required=True)
    t.add_argument("--epochs", type=int, default=12)
    t.add_argument("--lr", type=float, default=1e-3)
    t.add_argument("--seed", type=int, default=0)
    t.add_argument("--init", help="start from this pilot")
    t.add_argument("--augment", action="store_true")
    t.add_argument("--out", required=True)
    d = sub.add_parser("drive")
    d.add_argument("--tracks", required=True)
    d.add_argument("--seed", type=int, default=77)
    d.add_argument("--max-steps", type=int, default=3000)
    d.add_argument(
        "--controller",
        choices=["pilot", "straight", "random", "teacher"],
        required=True,
    )
    d.add_argument("--bundle")
    d.add_argument("--video")
    d.add_argument(
        "--width",
        type=int,
        default=kp.VIEW_W,
        help="game window (the model always sees 224x126)",
    )
    d.add_argument("--height", type=int, default=kp.VIEW_H)
    d.add_argument("--out", required=True)
    a = p.parse_args(argv)
    {"record": cmd_record, "train": cmd_train, "drive": cmd_drive}[a.cmd](a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
