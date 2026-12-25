"""Train an MMORPG player model from the owner's recorded play: many keys at once plus the mouse.

    python -m bot_mmorpg.plugins.ai_training.mmorpg_trainer --data-root .dev-data --dataset mygame-play \
        --game my_game --epochs 15

Input: a recording made in the app ("I'm the teacher", space ``keys``: every key the player used), or a dataset made
by ``devtools/pc_control/recording_to_dataset.py --space extended|combat`` (or ``--keymap``): frames in
``episodes/<ep>.npz``, what was held in each frame in ``<ep>.actions.npz`` (multi-hot) and the mouse block in
``<ep>.mouse.npz`` (already in [0, 1], ``action_mapping.normalize_mouse_vector``). Frames outside play
(``label_mask`` False) are left out.

Model: one of the app's existing architectures (``models_pytorch.get_model``, default ``mobilenet_v3``). Outputs: the
actions, the 10-value mouse block, then how far the camera turns left/right and up/down (``key_policy.LOOK_CENTERS``).

How it learns (docs/mmorpg-production-review.md):
* **rare keys count**: a skill pressed once in 15 seconds weighs more in the loss, and that weight is taken out of the
  answer again (``offsets``), so the chances stay true;
* **standing around is not a skill**: long breaks without any input are left out of the training part;
* pictures are varied a little (shifted, lighter/darker, a patch hidden), never mirrored: left must stay left;
* AdamW with warm-up and a falling learning rate, half precision on a GPU, stops early when it no longer improves;
* a key that was used too rarely to learn is never pressed (``too_rare`` lists those).

Honest test (never loosened): the parts are train/val/test. In an app recording the test part is a stretch of play the
model never saw, with a break before it, never moments from the same few seconds; other datasets are split by whole
episodes (an episode never crosses splits). The test part is used once, at the end. The model is accepted only if it
beats the better of two players who don't look at the picture: "always do what is usual" and the best fixed guess,
in both micro-F1 and macro-F1 over the actions that occur in the test part. Accepted models are exported as a bundle
and registered in ModelHub as ``testing`` candidates; ``active_model.json`` is never written.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

from . import aim_net
from . import dataset as ds
from . import key_policy as kp

MOUSE_FIELDS = ["x", "y", "dx", "dy", "vx", "vy", "lmb", "rmb", "mmb", "scroll"]
DEFAULT_SPLIT = {"train": 0.7, "val": 0.15, "test": 0.15}
WINDOW = 60  # blocks: every 5 minutes of play give their own check part
# a key needs at least this many presses / pictures in the training part to be learned
MIN_TAPS, MIN_HELD = 5, 20
MAX_WEIGHT = 8.0
LEAD = 2  # pictures before a tap that also teach it (0.2 s: a quick person's reaction)
MAX_PICTURES = 40_000  # training pictures kept in memory (about 1.7 GB)
MAX_VAL = 8_000
LOOK_WEIGHT = 1.0  # how much the camera turn counts in training (0.1: the AI often turned the wrong way)
COUNTS = (1920.0, 1080.0)  # mouse block dx, dy = counts / these (teach_me.COUNTS)


class TrainerError(ValueError):
    pass


class Cancelled(RuntimeError):
    pass


@dataclass
class MmorpgArrays:
    frames: np.ndarray  # (N, H, W, 3) uint8
    actions: np.ndarray  # (N, A) uint8 multi-hot
    mouse: np.ndarray  # (N, 10) float32 in [0, 1]
    episodes: List[str]
    presses: Optional[np.ndarray] = None  # (N, A) new presses in each moment
    cursor: Optional[np.ndarray] = None  # (N,) was the mouse cursor shown
    runs: List[Tuple[int, int]] = field(
        default_factory=list
    )  # stretches of pictures that follow each other


def mmorpg_schema(root: Path, dataset_id: str) -> Dict[str, Any]:
    m = ds.load_manifest(root, dataset_id)
    schema = m.get("mmorpg_actions")
    if not schema or not schema.get("actions"):
        raise TrainerError(
            f"{dataset_id} has no MMORPG action labels: convert with recording_to_dataset.py --space or --keymap"
        )
    return schema


def split_recording(
    manifest: Dict[str, Any], fractions: Dict[str, float]
) -> Optional[Dict[str, List[str]]]:
    """Train/val/test for an app recording (blocks of a few seconds, in time order), or None for other datasets.

    Every 5 minutes of play: first the training part, then the val part, then the test part, with one block left out
    in between. Neighbouring blocks look almost the same: with a random split the test would be a memory test."""
    eps = manifest["episodes"]
    if not eps or not all(e.get("meta", {}).get("session") for e in eps):
        return None
    out: Dict[str, List[str]] = {"train": [], "val": [], "test": []}
    ids = [e["episode_id"] for e in eps]
    n_windows = max(1, round(len(ids) / WINDOW))
    for part in np.array_split(np.arange(len(ids)), n_windows):
        n, first = len(part), int(part[0]) if len(part) else 0
        if n < 3:
            out["train"] += [ids[i] for i in part]
            continue
        k_test, k_val = (max(1, round(n * fractions[k])) for k in ("test", "val"))
        gap = 1 if n >= 6 else 0
        a_test = n - k_test - (gap if first + n < len(ids) else 0)
        a_val = a_test - gap - k_val
        out["train"] += [ids[first + i] for i in range(0, a_val - gap)]
        out["val"] += [ids[first + i] for i in range(a_val, a_val + k_val)]
        out["test"] += [ids[first + i] for i in range(a_test, a_test + k_test)]
    return out if all(out.values()) else None


Item = Tuple[str, str]  # dataset, episode


def load_many(
    root: Path,
    items: Sequence[Item],
    *,
    frames: bool = True,
    pick: Optional[np.ndarray] = None,
    on_frames: Optional[Callable[[np.ndarray], None]] = None,
) -> MmorpgArrays:
    """Pictures, MMORPG actions and mouse of these episodes in one piece; moments out of play left out. Never unpickles.

    A long session must not fill the PC's memory: ``frames=False`` reads only what was pressed, ``pick`` (True/False
    for every moment in play) loads only some pictures, ``on_frames`` gets each part's pictures instead of keeping them.
    """
    known: Dict[str, Tuple[Path, Dict[str, Tuple[int, Dict[str, Any]]], int]] = {}
    for did in dict.fromkeys(d for d, _ in items):
        m = ds.load_manifest(root, did)
        known[did] = (
            ds.contained(Path(root), ds.safe_id(did, "dataset_id")),
            {e["episode_id"]: (k, e) for k, e in enumerate(m["episodes"])},
            len(mmorpg_schema(root, did)["actions"]),
        )
    room = int(pick.sum()) if pick is not None else sum(int(known[d][1][e][1]["frames"]) for d, e in items)  # fmt: skip
    pictures: Optional[np.ndarray] = None
    ac, pr, mo, cu, runs = [], [], [], [], []
    total = at = 0  # kept so far, seen so far
    before = None
    for did, eid in items:
        d, by_id, n_actions = known[did]
        order, entry = by_id[eid]
        n = int(entry["frames"])
        if frames:
            fr, _labels, mask = ds.load_episode(root, did, entry)
        else:
            with np.load(
                ds.contained(d, *str(entry["file"]).split("/")), allow_pickle=False
            ) as z:
                fr, mask = None, z["label_mask"]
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
            presses = z["presses"] if "presses" in z.files else None
        with np.load(
            ds.contained(d, *meta["mouse_file"].split("/")), allow_pickle=False
        ) as z:
            mouse = z["mouse"]
            cursor = z["cursor"] if "cursor" in z.files else np.ones(len(mouse), np.uint8)  # fmt: skip
        if actions.shape != (n, n_actions) or mouse.shape != (n, len(MOUSE_FIELDS)):
            raise TrainerError(f"episode {eid}: label files do not match its frames")
        if presses is None:  # older recordings: a press is where an action turns on
            on = actions.astype(np.int8)
            presses = np.diff(on, axis=0, prepend=np.zeros((1, n_actions), np.int8)) > 0
        keep = np.flatnonzero(np.asarray(mask, bool))
        if pick is not None:
            here_pick = pick[at : at + len(keep)]
            at += len(keep)
            keep = keep[here_pick]
        k = len(keep)
        if k == 0:
            continue
        here = (did, meta.get("session"), meta.get("segment"), order)
        follows = (
            before is not None
            and here[1]
            and here[:3] == before[:3]
            and order == before[3] + 1
        )
        if follows:
            runs[-1] = (runs[-1][0], total + k)
        else:
            runs.append((total, total + k))
        before = here
        if fr is not None and on_frames is not None:
            on_frames(fr[keep])
        elif fr is not None:
            if pictures is None:
                pictures = np.empty((room, *fr.shape[1:]), np.uint8)
            if fr.shape[1:] != pictures.shape[1:]:
                raise TrainerError("these recordings have pictures of different sizes")
            pictures[total : total + k] = fr[keep]
        total += k
        ac.append(actions[keep].astype(np.uint8))
        pr.append(presses[keep].astype(np.uint8))
        mo.append(np.clip(mouse[keep], 0.0, 1.0).astype(np.float32))
        cu.append(cursor[keep].astype(np.uint8))
    if not total:
        raise TrainerError("empty split")
    if pictures is None:
        pictures = np.empty((0,), np.uint8)
    return MmorpgArrays(pictures[:total], np.concatenate(ac), np.concatenate(mo), [e for _, e in items],
                        np.concatenate(pr), np.concatenate(cu), runs)  # fmt: skip


def load_split(root: Path, dataset_id: str, episode_ids: Sequence[str]) -> MmorpgArrays:
    """One recording's episodes, with their pictures."""
    return load_many(root, [(dataset_id, e) for e in episode_ids])


def spread(items: List[Item], sizes: Dict[Item, int], limit: int) -> List[Item]:
    """At most about ``limit`` pictures, in stretches of 45 seconds from the whole recording."""
    total = sum(sizes[i] for i in items)
    if total <= limit:
        return items
    step = math.ceil(total / limit)
    return [i for k in range(0, len(items), 9 * step) for i in items[k : k + 9]]


def free_memory_mib() -> Optional[int]:
    """Memory this PC has free right now, or None if it can't be known."""
    try:
        if os.name == "nt":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                    (k, ctypes.c_ulonglong) for k in ("total", "free", "a", "b", "c", "d", "e")
                ]  # fmt: skip

            st = Status()
            st.length = ctypes.sizeof(Status)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
            return int(st.free >> 20)
        with open("/proc/meminfo", encoding="ascii") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError, AttributeError):
        pass
    return None


def picture_limit(shape: Sequence[int] = (90, 160, 3)) -> int:
    """How many training pictures fit in memory without slowing the PC down."""
    free = free_memory_mib()
    if free is None:
        return MAX_PICTURES
    fits = int((free - 1500) * (1 << 20) / float(np.prod(shape)))
    return int(np.clip(fits, 4_000, MAX_PICTURES))


def without_breaks(arr: MmorpgArrays, edge: int = 10, longest: int = 30) -> np.ndarray:
    """Which pictures to learn from: of a break without any input only the first and last second stay."""
    dx, dy = look_counts(arr.mouse)
    busy = (arr.actions.sum(1) > 0) | (np.abs(dx) >= 4) | (np.abs(dy) >= 4)
    keep = np.ones(len(busy), bool)
    for a, b in arr.runs:
        i = a
        while i < b:
            if busy[i]:
                i += 1
                continue
            j = i
            while j < b and not busy[j]:
                j += 1
            if j - i > longest:
                keep[i + edge : j - edge] = False
            i = j
    return keep


def look_counts(mouse: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Mouse block -> how far the mouse moved (counts), left/right and up/down."""
    return (mouse[:, 2] * 2 - 1) * COUNTS[0], (mouse[:, 3] * 2 - 1) * COUNTS[1]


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


def blind_guess(
    train_truth: np.ndarray, test_truth: np.ndarray, names: Sequence[str]
) -> Dict[str, float]:
    """The best a player can score who never looks at the picture: a fixed set of keys, chosen on the train part."""
    on = train_truth.mean(0)
    order = np.argsort(-on)
    tp = np.cumsum(train_truth.sum(0)[order])
    micro = 2 * tp / (np.arange(1, len(on) + 1) * len(train_truth) + train_truth.sum())
    usual = np.zeros(len(on), np.uint8)
    usual[order[: int(np.argmax(micro)) + 1]] = 1
    every = (on > 0).astype(np.uint8)
    n = (len(test_truth), 1)
    return {
        "micro_f1": f1_scores(test_truth, np.tile(usual, n), names)["micro_f1"],
        "macro_f1": f1_scores(test_truth, np.tile(every, n), names)["macro_f1"],
    }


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


def outputs(model, frames: np.ndarray, device=None, batch: int = 64) -> np.ndarray:
    """The model's raw answers (logits) for pictures."""
    import torch

    device = device or next(model.parameters()).device
    outs = []
    model.eval()
    with torch.inference_mode():
        for i in range(0, len(frames), batch):
            x = (
                torch.from_numpy(np.ascontiguousarray(frames[i : i + batch]))
                .to(device)
                .permute(0, 3, 1, 2)
                .float()
                .div_(255.0)
            )
            outs.append(model(x).float().cpu().numpy())
    return np.concatenate(outs)


def sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -40, 40)))


def softmax(x: np.ndarray) -> np.ndarray:
    e = np.exp(x - x.max(1, keepdims=True))
    return e / e.sum(1, keepdims=True)


def predict(model, frames: np.ndarray, n_actions: int, device=None, batch: int = 64):
    """Plain answers: actions on (above 0.5) and the mouse block."""
    probs = sigmoid(outputs(model, frames, device, batch))
    return (probs[:, :n_actions] > 0.5).astype(np.uint8), probs[
        :, n_actions : n_actions + len(MOUSE_FIELDS)
    ]


def vary(x, g):
    """Small changes that don't change what to press: a shift of a few pixels, light, contrast, a hidden patch."""
    import torch

    n, _, h, w = x.shape
    pad = max(2, w // 40)
    big = torch.nn.functional.pad(x, (pad, pad, pad, pad), mode="replicate")
    out = torch.empty_like(x)
    for i in range(
        0, n, 4
    ):  # four pictures share a shift: nearly as varied, much faster
        dx, dy = (int(v) for v in torch.randint(0, 2 * pad + 1, (2,), generator=g))
        out[i : i + 4] = big[i : i + 4, :, dy : dy + h, dx : dx + w]
    u = torch.rand((5, n), generator=g).to(x.device)
    gain, plus = 0.8 + 0.4 * u[0], (u[1] - 0.5) * 0.16
    out = (out * gain.view(-1, 1, 1, 1) + plus.view(-1, 1, 1, 1)).clamp_(0, 1)
    ph, pw = h // 5, w // 6
    for i in torch.nonzero(u[2] < 0.25).flatten().tolist():
        y, z = int(u[3, i] * (h - ph)), int(u[4, i] * (w - pw))
        out[i, :, y : y + ph, z : z + pw] = 0.5
    return out


def _device(name: Optional[str]):
    import torch

    if name:
        return torch.device(name)
    if torch.cuda.is_available():
        try:  # a driver that lists a GPU but can't use it must not stop the training
            torch.zeros(1).cuda().add_(1).item()
            return torch.device("cuda")
        except Exception:  # noqa: BLE001
            pass
    return torch.device("cpu")


def train(root: Path, dataset_id: str, *, batch_size: int = 32, device: Optional[str] = None,
          **kw: Any) -> Dict[str, Any]:  # fmt: skip
    """Train, choose the best round, tune the decisions, test once. See ``_train`` for the options.

    A graphics card with too little memory is not a reason to fail: smaller steps first, then the processor."""
    import torch

    tries = [(batch_size, device), (max(8, batch_size // 2), device), (max(4, batch_size // 4), device), (batch_size, "cpu")]  # fmt: skip
    for k, (size, dev) in enumerate(tries):
        try:
            return _train(root, dataset_id, batch_size=size, device=dev, **kw)
        except RuntimeError as err:
            if "out of memory" not in str(err).lower() or k == len(tries) - 1:
                raise
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
    raise AssertionError("unreachable")


def _train(
    root: Path,
    dataset_id: str,
    *,
    architecture: str = "mobilenet_v3",
    epochs: int = 15,
    batch_size: int = 32,
    learning_rate: float = 1e-3,
    seed: int = 0,
    mouse_weight: float = 1.0,
    look_weight: float = LOOK_WEIGHT,
    pretrained: bool = False,
    device: Optional[str] = None,
    split: Optional[Dict[str, float]] = None,
    more_datasets: Sequence[str] = (),
    lead: int = LEAD,
    on_progress: Optional[Callable[[Dict[str, Any]], None]] = None,
    should_stop: Callable[[], bool] = lambda: False,
) -> Dict[str, Any]:
    import torch

    from bot_mmorpg.scripts.models_pytorch import get_model

    from .runner import recalibrate_batchnorm

    tell = on_progress or (lambda info: None)
    t0 = time.monotonic()
    schema = mmorpg_schema(root, dataset_id)
    all_names, space = list(schema["actions"]), schema.get("space")
    ids = [dataset_id] + [d for d in dict.fromkeys(more_datasets) if d != dataset_id]
    parts: Dict[str, List[Item]] = {"train": [], "val": [], "test": []}
    sizes: Dict[Item, int] = {}
    for did in ids:
        if list(mmorpg_schema(root, did)["actions"]) != all_names:
            raise TrainerError(f"{did} was recorded with other actions: train it on its own")  # fmt: skip
        m = ds.load_manifest(root, did)
        if len(m["episodes"]) < 3:
            raise TrainerError(
                "need at least 3 episodes (recordings) for separate train, val and test splits"
            )
        fractions = split or DEFAULT_SPLIT
        p = split_recording(m, fractions) or ds.split_episodes(
            [e["episode_id"] for e in m["episodes"]], fractions, seed
        )
        if any(not p[k] for k in parts):
            raise TrainerError(
                "need at least 3 episodes (recordings) for separate train, val and test splits"
            )
        sizes.update({(did, e["episode_id"]): int(e["frames"]) for e in m["episodes"]})
        for k in parts:
            parts[k] += [(did, e) for e in p[k]]
    parts["val"] = spread(parts["val"], sizes, MAX_VAL)

    tell({"stage": "loading"})
    tr = load_many(root, parts["train"], frames=False)  # first only what was pressed

    # which keys there is something to learn about, and how they are used (a mouse button can be clicked and held)
    index = {n: i for i, n in enumerate(all_names)}

    def moved(a: MmorpgArrays, name: str) -> Optional[np.ndarray]:
        """For a mouse button: how far the mouse went, to tell a click from turning the camera."""
        if name not in ("LMB", "RMB", "MMB"):
            return None
        dx, dy = look_counts(a.mouse)
        return np.abs(np.round(dx)) + np.abs(np.round(dy))

    if space == "keys":
        n_new = (tr.presses > 0).sum(0)
        plan = {n: kp.uses(n, tr.actions[:, i], tr.presses[:, i], tr.runs, MIN_TAPS, MIN_HELD, moved(tr, n))
                for n, i in index.items() if tr.actions[:, i].any()}  # fmt: skip
        too_rare = {n: int(n_new[index[n]]) for n, u in plan.items() if not u}
        kinds = {out: kind for u in plan.values() for out, kind in u}
        names = list(kinds)
        if not names and not (np.abs(look_counts(tr.mouse)[0]) >= 4).any():
            raise TrainerError(
                "there are almost no key presses in this recording: play a few minutes with keyboard and mouse"
            )
        learned: Set[str] = set(names)
    else:
        names, too_rare = all_names, {}
        kinds = {n: kp.kind_of(n, tr.actions[:, i], tr.runs) for n, i in index.items()}
        learned = {n for n, i in index.items() if tr.actions[:, i].any()}
    n_act = len(names)

    def labels(a: MmorpgArrays) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """What to learn per output: (key down, new presses, 1 where it should answer yes)."""
        if space != "keys":
            return a.actions, a.presses, a.actions.copy()
        down = np.zeros((len(a.mouse), n_act), np.uint8)
        new = np.zeros_like(down)
        for j, n in enumerate(names):
            key = n[: -len(kp.HELD)] if n.endswith(kp.HELD) else n
            i = index[key]
            down[:, j], new[:, j] = a.actions[:, i], a.presses[:, i]
            if (
                n.endswith(kp.HELD) or n + kp.HELD in kinds
            ):  # clicked and held: two different things
                long, short, _, _ = kp.split_use(a.actions[:, i], a.presses[:, i], a.runs, moved(a, key))  # fmt: skip
                down[:, j], new[:, j] = (long, 0) if n.endswith(kp.HELD) else (short, short)  # fmt: skip
        tap = np.array([kinds[n] == "tap" for n in names], bool)
        return down, new, np.where(tap, new > 0, down > 0).astype(np.uint8)

    def with_lead(y: np.ndarray, a: MmorpgArrays) -> np.ndarray:
        """Only for learning, never for the check: people press about 0.2 s after they saw the reason, so the pictures
        just before a tap are examples of "press it now" too. A rare key gets three times the examples that way."""
        tap = [j for j, n in enumerate(names) if kinds[n] == "tap"]
        if space != "keys" or lead < 1 or not tap:
            return y
        out = y.copy()
        for b, e in a.runs:
            for k in range(1, min(lead, e - b - 1) + 1):
                out[b : e - k, tap] |= y[b + k : e, tap]
        return out

    keep = without_breaks(tr) if space == "keys" else np.ones(len(tr.mouse), bool)
    ytr = labels(tr)[2]
    base_act = (ytr.mean(0) > 0.5).astype(np.uint8)
    learn = with_lead(ytr, tr)
    base_mouse = tr.mouse.mean(0).astype(np.float32)
    rate = np.clip(learn[keep].mean(0), 1e-6, 1.0) if n_act else np.zeros(0)
    # Very long sessions: every new key press stays, of the moments in between only every so many. Those count that
    # many times more in the loss, so the chances the model learns stay true.
    every = max(1, math.ceil(keep.sum() / picture_limit()))
    count = np.zeros(len(keep), np.float32)
    count[np.flatnonzero(keep)[::every]] = every
    if every > 1 and n_act:
        count[keep & (tr.presses.sum(1) > 0)] = 1
    chosen = count > 0
    tr, ytr_all, learn = (
        load_many(root, parts["train"], pick=chosen),
        ytr,
        learn[chosen],
    )
    count = count[chosen] / count[chosen].mean()
    va = load_many(root, parts["val"])
    down_va, new_va, yva = labels(va)
    weight = np.clip(np.sqrt((1 - rate) / rate), 1.0, MAX_WEIGHT)
    weight[[n not in learned for n in names]] = 1.0
    offsets = np.log(weight)

    n_look = len(kp.LOOK_CENTERS)
    mo_at, lx_at, ly_at, aim_at = n_act, n_act + 10, n_act + 10 + n_look, n_act + 10 + 2 * n_look  # fmt: skip
    aims = architecture == aim_net.ARCHITECTURE

    def pointing(a: MmorpgArrays) -> np.ndarray:
        """The moments that show where the player points: a click or a skill while the cursor is on the screen."""
        return np.flatnonzero((a.presses.sum(1) > 0) & (a.cursor > 0))

    clicks = pointing(tr) if aims else np.zeros(0, int)
    dev = _device(device)
    torch.manual_seed(seed)
    if dev.type == "cpu":
        wish = os.environ.get("OMP_NUM_THREADS", "")  # leave the PC usable
        torch.set_num_threads(int(wish) if wish.isdigit() and int(wish) else max(1, (os.cpu_count() or 2) - 1))  # fmt: skip
    if aims:
        model = aim_net.build_model(aim_at + aim_net.CELLS, pretrained).to(dev)
    else:
        model = get_model(architecture, num_actions=aim_at, pretrained=pretrained).to(dev)  # fmt: skip
    decay = [p for p in model.parameters() if p.ndim > 1]
    plain = [p for p in model.parameters() if p.ndim <= 1]
    opt = torch.optim.AdamW([{"params": decay, "weight_decay": 0.02}, {"params": plain, "weight_decay": 0.0}],
                            lr=learning_rate)  # fmt: skip
    pos_weight = torch.tensor(weight, dtype=torch.float32, device=dev)
    F = torch.nn.functional

    def answers_of(a: MmorpgArrays, y: np.ndarray, weight_of: np.ndarray):
        """What the player did, as tensors: keys, mouse block, camera turn, was the cursor shown, how much it counts."""
        lx, ly = look_counts(a.mouse)
        return (
            torch.from_numpy(y.astype(np.float32)), torch.from_numpy(a.mouse),
            torch.from_numpy(kp.look_bins(lx)), torch.from_numpy(kp.look_bins(ly)),
            torch.from_numpy(a.cursor.astype(np.float32)), torch.from_numpy(weight_of),
        )  # fmt: skip

    def pictures(at):
        """Some training pictures, ready for the model."""
        x = torch.from_numpy(tr.frames[at.numpy()])  # small whole numbers in memory, scaled here  # fmt: skip
        return x.to(dev, non_blocking=True).permute(0, 3, 1, 2).float().div_(255.0)

    def loss_of(out, y, mo, lx, ly, cur, times, w):
        keys = F.binary_cross_entropy_with_logits(out[:, :mo_at], y, pos_weight=w, reduction="none").mean(1) if n_act else 0.0  # fmt: skip
        m_all = F.binary_cross_entropy_with_logits(out[:, mo_at:lx_at], mo, reduction="none")  # fmt: skip
        shown = torch.cat([cur[:, None].expand(-1, 2), torch.ones_like(m_all[:, 2:])], 1)  # fmt: skip
        look = F.cross_entropy(out[:, lx_at:ly_at], lx, reduction="none") + F.cross_entropy(out[:, ly_at:aim_at], ly, reduction="none")  # fmt: skip
        return ((keys + mouse_weight * ((m_all * shown).mean(1) + look_weight * look)) * times).mean()  # fmt: skip

    targets = answers_of(tr, learn, count.astype(np.float32))
    n = len(tr.frames)
    fit = max(2, min(batch_size, n))
    steps = max(1, n // fit) * epochs
    warm = max(1, min(steps // 10, 200))
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda k: min(1.0, (k + 1) / warm) * (0.04 + 0.96 * 0.5 * (1 + math.cos(math.pi * min(1.0, k / steps)))),
    )  # fmt: skip
    amp = dev.type == "cuda"
    scaler = torch.amp.GradScaler("cuda", enabled=amp) if hasattr(torch.amp, "GradScaler") else torch.cuda.amp.GradScaler(enabled=amp)  # fmt: skip
    g = torch.Generator().manual_seed(seed)
    val_targets = answers_of(va, with_lead(yva, va), np.ones(len(va.frames), np.float32))  # fmt: skip
    w_off = torch.tensor(offsets, dtype=torch.float32)

    def val_loss() -> float:
        """How surprised the model is by the validation part (true chances, no weights)."""
        out = torch.from_numpy(outputs(model, va.frames, dev))
        out[:, :mo_at] -= w_off
        return float(loss_of(out, *val_targets, None))

    def aim_loss(few: int = 8):
        """Learn to point: a few clicks per step, with the picture (and the place) moved by up to 15%."""
        pick = clicks[torch.randint(0, len(clicks), (few,), generator=g).numpy()]
        x, xy = pictures(torch.from_numpy(pick)), tr.mouse[pick, :2].astype(np.float64)
        h, w = x.shape[-2:]
        for i in range(few):
            sx, sy = (float(v) for v in (torch.rand(2, generator=g) - 0.5) * 0.3)
            sx, sy = np.clip(xy[i, 0] + sx, 0.02, 0.98) - xy[i, 0], np.clip(xy[i, 1] + sy, 0.02, 0.98) - xy[i, 1]  # fmt: skip
            px, py = int(round(sx * w)), int(round(sy * h))
            ys = torch.arange(h, device=dev).sub(py).clamp_(0, h - 1)
            xs = torch.arange(w, device=dev).sub(px).clamp_(0, w - 1)
            x[i] = x[i][:, ys][:, :, xs]
            xy[i] += (px / w, py / h)
        cell = torch.from_numpy(aim_net.cells(xy)).to(dev)
        with torch.autocast(device_type=dev.type, enabled=amp):
            out = model(vary(x, g))
        return F.cross_entropy(out[:, aim_at:].float(), cell)

    calib = torch.randperm(n, generator=torch.Generator().manual_seed(seed))[: min(n, 1500)]  # fmt: skip
    best, best_state, history, since, bad = float("inf"), None, [], 0, 0
    patience = max(3, epochs // 3)
    for epoch in range(epochs):
        model.train()
        total = seen = 0.0
        order = torch.randperm(n, generator=g)
        for i in range(0, n - fit + 1, fit):
            if should_stop():
                raise Cancelled("training stopped")
            at = order[i : i + fit]
            x = vary(pictures(at), g)
            rest = [t[at].to(dev, non_blocking=True) for t in targets]
            opt.zero_grad(set_to_none=True)
            with torch.autocast(device_type=dev.type, enabled=amp):
                out = model(x)
            loss = loss_of(out.float(), *rest, pos_weight)
            if len(clicks) >= MIN_TAPS:
                loss = loss + 0.25 * aim_loss()
            if not torch.isfinite(loss):  # skip a bad step; stop if it doesn't recover
                bad += 1
                if bad > 20:
                    raise TrainerError("training became unstable (no valid numbers): try again")  # fmt: skip
                sched.step()
                continue
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt)
            scaler.update()
            sched.step()
            total, seen = total + float(loss.detach()) * len(at), seen + len(at)
            if (i // fit) % 10 == 0:
                share = (epoch + (i + fit) / n) / epochs
                spent = time.monotonic() - t0
                tell({"stage": "training", "epoch": epoch + 1, "epochs": epochs, "share": round(share, 4),
                      "left_s": int(spent * (1 - share) / max(share, 1e-3)), "device": dev.type})  # fmt: skip
        # MobileNetV3's BatchNorm momentum is 0.01: re-estimate its statistics, or eval-mode output collapses to one
        # answer (the AutoTeach runner's M1 finding; seen here too as predictions equal to the baseline)
        recalibrate_batchnorm(
            model,
            ((pictures(calib[i : i + 64]), None) for i in range(0, len(calib), 64)),
        )
        v = val_loss()
        history.append({"epoch": epoch + 1, "train_loss": round(total / max(seen, 1), 5), "val_loss": round(v, 5)})  # fmt: skip
        if v < best - 1e-5:
            best, best_state, since = v, copy.deepcopy(model.state_dict()), 0
        else:
            since += 1
            if since >= patience:
                break
    if best_state is None:
        raise TrainerError("training found no valid model: try again")
    model.load_state_dict(best_state)
    model.eval()

    # decisions are tuned on the validation part
    tell({"stage": "checking"})

    def answers(o: np.ndarray):
        return (sigmoid(o[:, :mo_at] - offsets), sigmoid(o[:, mo_at:lx_at]), softmax(o[:, lx_at:ly_at]),
                softmax(o[:, ly_at:aim_at]))  # fmt: skip

    pv, _, lxv, lyv = answers(outputs(model, va.frames, dev))
    policy = kp.fit_policy(names, pv, down_va, new_va, kinds, va.runs, learned)
    cx, cy = look_counts(va.mouse)
    look = {"x": kp.fit_look(lxv, cx), "y": kp.fit_look(lyv, cy)}
    policy_ms = {"policy": policy, "look": look}

    # the test part, once, at the end
    outs: List[np.ndarray] = []
    te = load_many(root, parts["test"], on_frames=lambda fr: outs.append(outputs(model, fr, dev)))  # fmt: skip
    down_te, new_te, yte = labels(te)
    raw = np.concatenate(outs)
    pt, mouse_pred, lxt, lyt = answers(raw)
    thr = np.array([policy[k]["thr"] if policy[k] else 2.0 for k in names])
    act_pred = (pt >= thr).astype(np.uint8)
    model_test = f1_scores(yte, act_pred, names)
    usual = f1_scores(yte, np.tile(base_act, (len(yte), 1)), names)
    guess = blind_guess(ytr_all, yte, names) if n_act else {"micro_f1": 0.0, "macro_f1": 0.0}  # fmt: skip
    base_test = {**usual, **{k: max(usual[k], guess[k]) for k in guess}}
    tx, ty = look_counts(te.mouse)
    aim = None
    if len(clicks) >= MIN_TAPS:
        at, usual_place = pointing(te), np.median(tr.mouse[clicks, :2], 0)
        aim = aim_net.report(raw[at, aim_at:], te.mouse[at, :2], tuple(usual_place))
    result = {
        "model": model.cpu(),
        "actions": names,
        "kinds": kinds,
        "too_rare": too_rare,
        "offsets": [round(float(v), 5) for v in offsets],
        **policy_ms,
        "split": {
            k: [e if len(ids) == 1 else f"{d}/{e}" for d, e in v]
            for k, v in parts.items()
        },
        "frame_shape": list(tr.frames.shape[1:]),
        "history": history,
        "train_seconds": round(time.monotonic() - t0, 2),
        "device": str(dev),
        "frames": {
            "train": n,
            "val": len(va.mouse),
            "test": len(te.mouse),
        },
        "test": {
            "actions": model_test,
            "mouse": mouse_scores(te.mouse, mouse_pred),
            "keys": kp.report(names, pt, down_te, new_te, policy, te.runs),
            "look": {"x": kp.look_report(lxt, tx, look["x"]), "y": kp.look_report(lyt, ty, look["y"])},
            "aim": aim,
        },
        "baseline_test": {
            "actions": base_test,
            "usual": {k: usual[k] for k in ("micro_f1", "macro_f1")},
            "blind_guess": guess,
            "mouse": mouse_scores(te.mouse, np.tile(base_mouse, (len(te.mouse), 1))),
        },
    }  # fmt: skip
    result["gate"] = mmorpg_gate(model_test, base_test)
    result["config"] = {"architecture": architecture, "epochs": epochs, "batch_size": batch_size,
                        "learning_rate": learning_rate, "seed": seed, "mouse_weight": mouse_weight, "look_weight": look_weight,
                        "pretrained": pretrained, "space": space, "datasets": ids}  # fmt: skip
    return result


def export_candidate(result: Dict[str, Any], root: Path, dataset_id: str, game_id: str, out_dir: Path,
                     register_root: Optional[Path] = None) -> Dict[str, Any]:  # fmt: skip
    """Bundle + ModelHub 'testing' candidate, only for a model that passed its gate. Never activates it."""
    from . import export as ex

    if not result["gate"]["accepted"]:
        raise TrainerError("not exported: " + "; ".join(result["gate"]["reasons"]))
    model_id = f"autoteach-{game_id}-mmorpg-{time.strftime('%Y%m%d-%H%M%S')}"
    names = result["actions"]
    m = ds.load_manifest(root, dataset_id)
    schema = m.get("mmorpg_actions") or {}
    a, mo, k = len(names), len(MOUSE_FIELDS), len(kp.LOOK_CENTERS)
    aims = result["config"]["architecture"] == aim_net.ARCHITECTURE
    man = {
        "model_id": model_id,
        "game_id": game_id,
        "task_id": "mmorpg_imitation",
        "mode": "human_recorded_imitation",
        "architecture": result["config"]["architecture"],
        "dataset_id": dataset_id,
        "label_schema": {"type": "multi_head", "classes": names + [f"mouse_{f}" for f in MOUSE_FIELDS]
                         + [f"look_{axis}_{c}" for axis in "xy" for c in kp.LOOK_CENTERS]
                         + [f"aim_{c}" for c in range(aim_net.CELLS if aims else 0)]},
        "heads": {"actions": [0, a], "mouse": [a, a + mo], "look_x": [a + mo, a + mo + k],
                  "look_y": [a + mo + k, a + mo + 2 * k],
                  **({"aim": [a + mo + 2 * k, a + mo + 2 * k + aim_net.CELLS]} if aims else {}),
                  "mouse_encoding": "action_mapping.normalize_mouse_vector (signed fields as (v + 1) / 2)"},
        "play": {  # how to turn the answers into key presses (key_policy.Decider): exactly what was tested
            "policy": result["policy"], "offsets": result["offsets"], "look": result["look"],
            "bindings": {n: v for n, v in (schema.get("bindings") or {}).items() if n in names},
            "fps": schema.get("fps", kp.FPS), "too_rare": result["too_rare"],
        },
        "game": m.get("game"),
        "window": m.get("window"),
        "label_provenance": {"human_recorded": sum(result["frames"].values())},
        "preprocessing": {"input_shape": result["frame_shape"], "color": "RGB", "scale": "x/255", "layout": "NCHW"},
        "metrics": result["test"],
        "baseline_metrics": result["baseline_test"],
        "split": result["split"],
        "training": result["config"] | {"history": result["history"]},
        "status": "testing",
        "intended_use": "your own AI for your own game on your own PC, at your own responsibility",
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
