"""Train an MMORPG player model from the owner's recorded play: many actions at once plus the mouse.

    python -m bot_mmorpg.plugins.ai_training.mmorpg_trainer --data-root .dev-data --dataset mygame-play \
        --game my_game --epochs 15

Input: a dataset made by ``devtools/pc_control/recording_to_dataset.py --space extended|combat`` (or ``--keymap``):
frames in ``episodes/<ep>.npz``, the MMORPG actions held in each frame in ``<ep>.actions.npz`` (multi-hot) and the
mouse block in ``<ep>.mouse.npz`` (already in [0, 1], ``action_mapping.normalize_mouse_vector``). Frames outside play
(``label_mask`` False) are left out.

Model: one of the app's existing architectures (``models_pytorch.get_model``, default ``mobilenet_v3``) with
``len(actions) + 10`` outputs: the action block, then the mouse block, the same layout the legacy pipeline uses
(mouse slots after the discrete actions) and the same loss (``BCEWithLogitsLoss``) on both. The mouse block's loss can
be weighted (``mouse_weight``).

Honest test (written before any run, like the evaluation gate): episodes are split train/val/test with
``dataset.split_episodes`` (an episode never crosses splits); the test split is used once, at the end. Baselines come
from the TRAIN split only: for actions, "always do what is usual" (an action is predicted on when it is on in more than
half of the training frames); for the mouse, the training mean. The model is accepted only if it beats that baseline
on the test split in both micro-F1 and macro-F1 over the actions that occur in the test split. Accepted models are
exported as a bundle and registered in ModelHub as ``testing`` candidates; ``active_model.json`` is never written.
"""

from __future__ import annotations

import argparse
import copy
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from . import dataset as ds

MOUSE_FIELDS = ["x", "y", "dx", "dy", "vx", "vy", "lmb", "rmb", "mmb", "scroll"]
DEFAULT_SPLIT = {"train": 0.7, "val": 0.15, "test": 0.15}


class TrainerError(ValueError):
    pass


@dataclass
class MmorpgArrays:
    frames: np.ndarray  # (N, H, W, 3) uint8
    actions: np.ndarray  # (N, A) uint8 multi-hot
    mouse: np.ndarray  # (N, 10) float32 in [0, 1]
    episodes: List[str]


def mmorpg_schema(root: Path, dataset_id: str) -> Dict[str, Any]:
    m = ds.load_manifest(root, dataset_id)
    schema = m.get("mmorpg_actions")
    if not schema or not schema.get("actions"):
        raise TrainerError(
            f"{dataset_id} has no MMORPG action labels: convert with recording_to_dataset.py --space or --keymap"
        )
    return schema


def load_split(root: Path, dataset_id: str, episode_ids: Sequence[str]) -> MmorpgArrays:
    """Frames, MMORPG actions and mouse of the given episodes, frames out of play left out. Never unpickles."""
    m = ds.load_manifest(root, dataset_id)
    n_actions = len(mmorpg_schema(root, dataset_id)["actions"])
    by_id = {e["episode_id"]: e for e in m["episodes"]}
    d = ds.contained(Path(root), ds.safe_id(dataset_id, "dataset_id"))
    fr, ac, mo = [], [], []
    for eid in episode_ids:
        entry = by_id[eid]
        frames, _labels, mask = ds.load_episode(root, dataset_id, entry)
        meta = entry.get("meta", {})
        for key in ("actions_file", "mouse_file"):
            rel = str(meta.get(key, ""))
            if not rel.startswith("episodes/") or not rel.endswith(".npz"):
                raise TrainerError(
                    f"episode {eid}: no {key} (convert with --space/--keymap)"
                )
        with np.load(
            ds.contained(d, *meta["actions_file"].split("/")), allow_pickle=False
        ) as z:
            actions = z["actions"]
        with np.load(
            ds.contained(d, *meta["mouse_file"].split("/")), allow_pickle=False
        ) as z:
            mouse = z["mouse"]
        if actions.shape != (len(frames), n_actions) or mouse.shape != (
            len(frames),
            len(MOUSE_FIELDS),
        ):
            raise TrainerError(f"episode {eid}: label files do not match its frames")
        fr.append(frames[mask])
        ac.append(actions[mask].astype(np.uint8))
        mo.append(np.clip(mouse[mask], 0.0, 1.0).astype(np.float32))
    if not fr or sum(len(f) for f in fr) == 0:
        raise TrainerError("empty split")
    return MmorpgArrays(
        np.concatenate(fr), np.concatenate(ac), np.concatenate(mo), list(episode_ids)
    )


# --------------------------------------------------------------------------- scoring


def f1_scores(
    truth: np.ndarray, pred: np.ndarray, names: Sequence[str]
) -> Dict[str, Any]:
    """Micro-F1 over all action decisions and macro-F1 over the actions that occur in `truth`."""
    t, p = truth.astype(bool), pred.astype(bool)
    tp, fp, fn = (t & p).sum(0), (~t & p).sum(0), (t & ~p).sum(0)
    present = t.sum(0) > 0
    per = {}
    for i, name in enumerate(names):
        if present[i]:
            denom = 2 * tp[i] + fp[i] + fn[i]
            per[name] = round(float(2 * tp[i] / denom) if denom else 0.0, 4)
    denom = 2 * tp.sum() + fp.sum() + fn.sum()
    return {
        "micro_f1": round(float(2 * tp.sum() / denom) if denom else 0.0, 4),
        "macro_f1": round(float(np.mean(list(per.values()))) if per else 0.0, 4),
        "exact_match": round(float((t == p).all(1).mean()), 4),
        "per_action_f1": per,
        "actions_present": int(present.sum()),
        "frames": int(len(t)),
    }


def mouse_scores(truth: np.ndarray, pred: np.ndarray) -> Dict[str, Any]:
    mae = np.abs(truth - pred).mean(0)
    buttons = ((pred[:, 6:9] > 0.5) == (truth[:, 6:9] > 0.5)).mean(0)
    return {
        "mae": {f: round(float(v), 4) for f, v in zip(MOUSE_FIELDS, mae)},
        "mae_xy": round(float(mae[:2].mean()), 4),
        "button_accuracy": {
            f: round(float(v), 4) for f, v in zip(MOUSE_FIELDS[6:9], buttons)
        },
    }


def baseline(train: MmorpgArrays):
    """'Always do what is usual', from the train split only."""
    act_on = (train.actions.mean(0) > 0.5).astype(np.uint8)
    mouse_mean = train.mouse.mean(0).astype(np.float32)
    return act_on, mouse_mean


def mmorpg_gate(
    model_test: Dict[str, Any], base_test: Dict[str, Any]
) -> Dict[str, Any]:
    reasons = []
    for k in ("micro_f1", "macro_f1"):
        if not model_test[k] > base_test[k]:
            reasons.append(
                f"test {k} {model_test[k]} does not beat the baseline {base_test[k]}"
            )
    return {"accepted": not reasons, "reasons": reasons}


# --------------------------------------------------------------------------- training


def _tensors(arr: MmorpgArrays):
    import torch

    x = torch.from_numpy(arr.frames).permute(0, 3, 1, 2)  # uint8, normalized per batch
    y = torch.from_numpy(
        np.concatenate([arr.actions.astype(np.float32), arr.mouse], axis=1)
    )
    return x, y


def predict(model, frames: np.ndarray, n_actions: int, device=None, batch: int = 64):
    import torch

    device = device or next(model.parameters()).device
    outs = []
    model.eval()
    with torch.no_grad():
        for i in range(0, len(frames), batch):
            x = (
                torch.from_numpy(frames[i : i + batch])
                .permute(0, 3, 1, 2)
                .float()
                .div_(255.0)
                .to(device)
            )
            outs.append(torch.sigmoid(model(x)).cpu().numpy())
    probs = np.concatenate(outs)
    return (probs[:, :n_actions] > 0.5).astype(np.uint8), probs[:, n_actions:]


def train(
    root: Path,
    dataset_id: str,
    *,
    architecture: str = "mobilenet_v3",
    epochs: int = 15,
    batch_size: int = 32,
    learning_rate: float = 1e-3,
    seed: int = 0,
    mouse_weight: float = 1.0,
    pretrained: bool = False,
    device: Optional[str] = None,
    split: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    import torch
    from torch.utils.data import DataLoader, TensorDataset

    from bot_mmorpg.scripts.models_pytorch import get_model

    from .runner import recalibrate_batchnorm

    schema = mmorpg_schema(root, dataset_id)
    names = list(schema["actions"])
    n_act = len(names)
    m = ds.load_manifest(root, dataset_id)
    if len(m["episodes"]) < 3:
        raise TrainerError(
            "need at least 3 episodes (recordings) for separate train, val and test splits"
        )
    parts = ds.split_episodes(
        [e["episode_id"] for e in m["episodes"]], split or DEFAULT_SPLIT, seed
    )
    if any(not parts[k] for k in ("train", "val", "test")):
        raise TrainerError(
            "need at least 3 episodes (recordings) for separate train, val and test splits"
        )
    tr, va = (
        load_split(root, dataset_id, parts["train"]),
        load_split(root, dataset_id, parts["val"]),
    )
    dev = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
    torch.manual_seed(seed)
    model = get_model(
        architecture, num_actions=n_act + len(MOUSE_FIELDS), pretrained=pretrained
    ).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=learning_rate, weight_decay=0.01)
    bce = torch.nn.BCEWithLogitsLoss()

    def loss_of(out, y):
        return bce(out[:, :n_act], y[:, :n_act]) + mouse_weight * bce(
            out[:, n_act:], y[:, n_act:]
        )

    g = torch.Generator().manual_seed(seed)
    train_dl = DataLoader(
        TensorDataset(*_tensors(tr)), batch_size=batch_size, shuffle=True, generator=g
    )
    val_dl = DataLoader(
        TensorDataset(*_tensors(va)), batch_size=batch_size, shuffle=False
    )
    calib_dl = DataLoader(train_dl.dataset, batch_size=batch_size, shuffle=False)
    best, best_state, history, t0 = float("inf"), None, [], time.monotonic()
    for epoch in range(epochs):
        model.train()
        total = n = 0
        for x, y in train_dl:
            x, y = x.to(dev).float().div_(255.0), y.to(dev)
            opt.zero_grad()
            loss = loss_of(model(x), y)
            loss.backward()
            opt.step()
            total, n = total + float(loss.detach()) * len(x), n + len(x)
        # MobileNetV3's BatchNorm momentum is 0.01: re-estimate its statistics, or eval-mode output collapses to one
        # answer (the AutoTeach runner's M1 finding; seen here too as predictions equal to the baseline)
        recalibrate_batchnorm(
            model, ((x.to(dev).float().div_(255.0), y) for x, y in calib_dl)
        )
        vt = vn = 0
        with torch.no_grad():
            for x, y in val_dl:
                x, y = x.to(dev).float().div_(255.0), y.to(dev)
                vt, vn = vt + float(loss_of(model(x), y)) * len(x), vn + len(x)
        history.append({"epoch": epoch + 1, "train_loss": round(total / max(n, 1), 5),
                        "val_loss": round(vt / max(vn, 1), 5)})  # fmt: skip
        if history[-1]["val_loss"] < best:
            best, best_state = (
                history[-1]["val_loss"],
                copy.deepcopy(model.state_dict()),
            )
    model.load_state_dict(best_state)
    model.eval()
    # the test split, once, at the end
    te = load_split(root, dataset_id, parts["test"])
    act_pred, mouse_pred = predict(model, te.frames, n_act, dev)
    base_act, base_mouse = baseline(tr)
    model_test = f1_scores(te.actions, act_pred, names)
    base_test = f1_scores(te.actions, np.tile(base_act, (len(te.actions), 1)), names)
    result = {
        "model": model.cpu(),
        "actions": names,
        "split": {k: list(v) for k, v in parts.items()},
        "frame_shape": list(tr.frames.shape[1:]),
        "history": history,
        "train_seconds": round(time.monotonic() - t0, 2),
        "device": str(dev),
        "frames": {
            "train": len(tr.frames),
            "val": len(va.frames),
            "test": len(te.frames),
        },
        "test": {"actions": model_test, "mouse": mouse_scores(te.mouse, mouse_pred)},
        "baseline_test": {
            "actions": base_test,
            "mouse": mouse_scores(te.mouse, np.tile(base_mouse, (len(te.mouse), 1))),
        },
    }
    result["gate"] = mmorpg_gate(model_test, base_test)
    result["config"] = {"architecture": architecture, "epochs": epochs, "batch_size": batch_size,
                        "learning_rate": learning_rate, "seed": seed, "mouse_weight": mouse_weight,
                        "pretrained": pretrained, "space": schema.get("space")}  # fmt: skip
    return result


def export_candidate(result: Dict[str, Any], root: Path, dataset_id: str, game_id: str, out_dir: Path,
                     register_root: Optional[Path] = None) -> Dict[str, Any]:  # fmt: skip
    """Bundle + ModelHub 'testing' candidate, only for a model that passed its gate. Never activates it."""
    from . import export as ex

    if not result["gate"]["accepted"]:
        raise TrainerError("not exported: " + "; ".join(result["gate"]["reasons"]))
    model_id = f"autoteach-{game_id}-mmorpg-{time.strftime('%Y%m%d-%H%M%S')}"
    names = result["actions"]
    man = {
        "model_id": model_id,
        "game_id": game_id,
        "task_id": "mmorpg_imitation",
        "mode": "human_recorded_imitation",
        "architecture": result["config"]["architecture"],
        "dataset_id": dataset_id,
        "label_schema": {"type": "multi_head", "classes": names + [f"mouse_{f}" for f in MOUSE_FIELDS]},
        "heads": {"actions": [0, len(names)], "mouse": [len(names), len(names) + len(MOUSE_FIELDS)],
                  "mouse_encoding": "action_mapping.normalize_mouse_vector (signed fields as (v + 1) / 2)"},
        "label_provenance": {"human_recorded": sum(result["frames"].values())},
        "preprocessing": {"input_shape": result["frame_shape"], "color": "RGB", "scale": "x/255", "layout": "NCHW"},
        "metrics": result["test"],
        "baseline_metrics": result["baseline_test"],
        "split": result["split"],
        "training": result["config"] | {"history": result["history"]},
        "status": "testing",
        "intended_use": "offline research on the stated game; review before any use",
    }  # fmt: skip
    man = ex.export_bundle(result["model"], Path(out_dir), man)
    if register_root is not None:
        man["modelhub_candidate_dir"] = str(
            ex.register_candidate(Path(out_dir), register_root, game_id, model_id)
        )
    return man


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--data-root", required=True, help="folder that holds datasets/<dataset>"
    )
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--game", required=True)
    ap.add_argument("--architecture", default="mobilenet_v3")
    ap.add_argument("--epochs", type=int, default=15)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--mouse-weight", type=float, default=1.0)
    ap.add_argument(
        "--out",
        default=None,
        help="bundle folder (default <data-root>/mmorpg_runs/<dataset>-<time>)",
    )
    ap.add_argument(
        "--register",
        action="store_true",
        help="also register a passing model in ModelHub (testing)",
    )
    a = ap.parse_args(argv)
    root = Path(a.data_root) / "datasets"
    res = train(root, a.dataset, architecture=a.architecture, epochs=a.epochs, batch_size=a.batch_size,
                learning_rate=a.lr, seed=a.seed, mouse_weight=a.mouse_weight)  # fmt: skip
    report = {k: v for k, v in res.items() if k != "model"}
    if res["gate"]["accepted"]:
        out = (
            Path(a.out)
            if a.out
            else Path(a.data_root)
            / "mmorpg_runs"
            / f"{a.dataset}-{time.strftime('%Y%m%d-%H%M%S')}"
        )
        man = export_candidate(
            res, root, a.dataset, a.game, out, Path(a.data_root) if a.register else None
        )
        report["bundle"] = str(out)
        report["model_id"] = man["model_id"]
    print(json.dumps(report, indent=1, default=str))
    return 0 if res["gate"]["accepted"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
