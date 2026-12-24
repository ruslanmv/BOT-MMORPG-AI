"""Turn the owner's recorded play (game video + .inputs.npz) into an AutoTeach training dataset (safe .npz, no pickle).

    .venv/Scripts/python devtools/pc_control/recording_to_dataset.py E:/rec/game1.mp4 --dataset mygame-play \
        --game my_game --root .dev-data/datasets

Input: what `game_record.py --exe <game> --inputs` writes: <video>.mp4, <video>.json (video_t_start) and
<video>.inputs.npz (input_record.py). Each video frame is matched to the input row closest in time.

Output (src/bot_mmorpg/plugins/ai_training/dataset.py layout, loaded with allow_pickle=False):
  <root>/<dataset>/manifest.json, episodes/<episode>.npz (frames, labels, label_mask)
  labels   = the app's 9 keyboard slots (W, S, A, D, WA, WD, SA, SD, no keys), the same rule as collect_data.py
  label_mask = False where the game window was not in front (that frame is not the owner's play)
  episodes/<episode>.mouse.npz: the mouse block per frame, already mapped with action_mapping.normalize_mouse_vector
  (signed fields as (v + 1) / 2), the same values collect_data.py --mouse appends, for a mouse head.
  With --space extended|combat or --keymap <game>.json: episodes/<episode>.actions.npz, the MMORPG actions held in each
  frame (skills, combat, targeting, camera, UI; multi-hot, config/key_maps.py), and the key map in the manifest.
Provenance "human_recorded": the owner's own play in a listed game, read from the OS, nothing sent to the game.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

import numpy as np  # noqa: E402

from bot_mmorpg.config.action_mapping import (  # noqa: E402
    KEYBOARD_BASE_ACTIONS,
    NO_KEY_ACTION_ID,
    normalize_mouse_vector,
)
from bot_mmorpg.config.key_maps import KeyMap  # noqa: E402
from bot_mmorpg.plugins.ai_training.dataset import (  # noqa: E402
    MAX_FRAMES_PER_EPISODE,
    DatasetWriter,
    safe_id,
)

_KEY_ALIASES = {" ": "Space", "\b": "Backspace"}
SLOTS = [
    (a.id, tuple(a.key_binding.split("+")) if a.key_binding else ())
    for a in KEYBOARD_BASE_ACTIONS
]
CLASSES = [a.name for a in KEYBOARD_BASE_ACTIONS]


def keys_to_slot(held: set) -> int:
    """The longest matching key combination wins (W+A is forward-left, not forward), like collect_data.keys_to_output."""
    best, best_len = NO_KEY_ACTION_ID, 0
    for slot, combo in SLOTS:
        if combo and len(combo) > best_len and all(k in held for k in combo):
            best, best_len = slot, len(combo)
    return best


def read_frames(video: Path, fps: int, size: tuple) -> np.ndarray:
    """Decode the video to (N, H, W, 3) uint8 RGB at `fps`, scaled to `size` (W, H)."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit(
            "ffmpeg is needed (devtools/windows_pc/pc_env.ps1 puts it on PATH)"
        )
    w, h = size
    cmd = [ffmpeg, "-v", "error", "-i", str(video), "-vf", f"fps={fps},scale={w}:{h}",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]  # fmt: skip
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.uint8).reshape(-1, h, w, 3)


def align(n_frames: int, fps: int, video_t0: float, t: np.ndarray) -> np.ndarray:
    """Index of the input row closest in time to each video frame."""
    ft = video_t0 + np.arange(n_frames) / fps
    idx = np.clip(np.searchsorted(t, ft), 1, max(1, len(t) - 1))
    left = idx - 1
    pick = np.where(
        np.abs(t[left] - ft) <= np.abs(t[np.minimum(idx, len(t) - 1)] - ft), left, idx
    )
    return np.clip(pick, 0, len(t) - 1)


def labels_from_inputs(inp: dict, rows: np.ndarray) -> tuple:
    """(labels, label_mask, mouse) for the chosen input rows."""
    key_names = list(inp["key_names"])
    keys, fg, mouse = inp["keys"][rows], inp["fg"][rows], inp["mouse"][rows]
    labels = np.array(
        [keys_to_slot({key_names[j] for j in np.flatnonzero(r)}) for r in keys],
        dtype=np.int64,
    )
    mouse_norm = np.array([normalize_mouse_vector(m) for m in mouse], dtype=np.float32)
    return labels, fg.astype(bool), mouse_norm


def mmorpg_actions(inp: dict, rows: np.ndarray, keymap: KeyMap) -> np.ndarray:
    """Multi-hot MMORPG actions per frame (config/key_maps.py) from the held keys and the raw mouse block."""
    names = [_KEY_ALIASES.get(k, k) for k in inp["key_names"]]
    missing = sorted(set(keymap.keys_needed()) - set(names))
    if missing:  # a key the map needs was not recorded: say so instead of silently labelling it "not pressed"
        print(
            f"WARNING: these keys were not recorded, their actions stay off: {missing}",
            file=sys.stderr,
        )
    out = np.zeros((len(rows), len(keymap.actions)), dtype=np.uint8)
    for i, r in enumerate(rows):
        held = {names[j] for j in np.flatnonzero(inp["keys"][r])}
        out[i] = keymap.encode(held, inp["mouse"][r])
    return out


def convert(
    video: Path,
    dataset: str,
    game: str,
    root: Path,
    size: tuple = (320, 180),
    platform: str = "windows_pc",
    keymap: Optional[KeyMap] = None,
) -> dict:
    meta = json.loads(video.with_suffix(".json").read_text(encoding="utf-8"))
    inputs_path = video.with_suffix(".inputs.npz")
    inputs_meta = json.loads(
        inputs_path.with_suffix(".json").read_text(encoding="utf-8")
    )
    with np.load(inputs_path, allow_pickle=False) as z:
        inp = {k: z[k] for k in z.files}
    inp["key_names"] = inputs_meta["keys"]
    fps = int(meta.get("fps", 30))
    if not meta.get("video_t_start"):
        raise SystemExit(
            f"{video.with_suffix('.json').name} has no video_t_start: record with game_record.py --inputs"
        )
    frames = read_frames(video, fps, size)
    rows = align(len(frames), fps, float(meta["video_t_start"]), inp["t"])
    labels, mask, mouse = labels_from_inputs(inp, rows)
    actions = mmorpg_actions(inp, rows, keymap) if keymap else None
    writer = DatasetWriter(
        root, dataset, purpose="imitation from the owner's own play", game_id=game,
        platform_id=platform, label_classes=CLASSES, source="pc_control/input_record + game_record",
    )  # fmt: skip
    base = safe_id(video.stem, "episode_id")
    added = []
    for part, start in enumerate(range(0, len(frames), MAX_FRAMES_PER_EPISODE)):
        sl = slice(start, start + MAX_FRAMES_PER_EPISODE)
        ep = base if len(frames) <= MAX_FRAMES_PER_EPISODE else f"{base}-{part}"
        entry = writer.add_episode(
            ep, frames[sl], labels[sl], provenance="human_recorded", label_mask=mask[sl],
            meta={"video": video.name, "fps": fps, "size": list(size), "mouse_file": f"episodes/{ep}.mouse.npz",
                  "mouse_fields": inputs_meta.get("mouse_labels"), "game_exe": inputs_meta.get("game")},
        )  # fmt: skip
        np.savez_compressed(
            writer.dir / "episodes" / f"{ep}.mouse.npz", mouse=mouse[sl]
        )
        if actions is not None:
            np.savez_compressed(
                writer.dir / "episodes" / f"{ep}.actions.npz", actions=actions[sl]
            )
            entry["meta"]["actions_file"] = f"episodes/{ep}.actions.npz"
        added.append(entry)
    if actions is not None:
        writer.manifest["mmorpg_actions"] = {
            "space": keymap.space, "actions": keymap.actions,
            "bindings": {n: "+".join(k) for n, k in keymap.bindings.items()},
            "camera_button": keymap.camera_button, "ambiguous": [list(a) for a in keymap.ambiguous],
        }  # fmt: skip
        writer.save()
    counts = (
        np.bincount(labels[mask], minlength=len(CLASSES)).tolist() if mask.any() else []
    )
    used = {}
    if actions is not None and mask.any():
        sums = actions[mask].sum(axis=0)
        used = {n: int(c) for n, c in zip(keymap.actions, sums) if c}
    return {
        "mmorpg_actions_used": used,
        "dataset": str(writer.dir),
        "episodes": [e["episode_id"] for e in added],
        "frames": int(len(frames)),
        "frames_in_play": int(mask.sum()),
        "label_counts": dict(zip(CLASSES, counts)),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("video", help="the .mp4 written by game_record.py --inputs")
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--game", required=True, help="game id, e.g. starcraft2")
    ap.add_argument("--root", default=str(ROOT / ".dev-data" / "datasets"))
    ap.add_argument("--size", default="320x180", help="frame size WxH (max side 1024)")
    ap.add_argument(
        "--space",
        default=None,
        help="also label MMORPG actions: 'extended' (73) or 'combat' (48)",
    )
    ap.add_argument(
        "--keymap",
        default=None,
        help="game key map json (config/key_maps.py KeyMap.load); implies --space",
    )
    a = ap.parse_args(argv)
    w, h = (int(v) for v in a.size.lower().split("x"))
    km = (
        KeyMap.load(Path(a.keymap))
        if a.keymap
        else (KeyMap.for_space(a.space) if a.space else None)
    )
    print(
        json.dumps(
            convert(Path(a.video), a.dataset, a.game, Path(a.root), (w, h), keymap=km),
            indent=1,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
