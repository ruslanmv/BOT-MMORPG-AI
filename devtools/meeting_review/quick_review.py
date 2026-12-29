"""Sort private prompt rows or full frames locally, without predictions or game input."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import shutil
import sys
import tempfile
from collections import Counter
from itertools import zip_longest
from pathlib import Path

import cv2
import numpy as np

import review

TOOLS = Path(__file__).resolve().parents[1]

# No unlabelled picture defaults to a negative. Chests get a separate folder.
CHOICES = {
    "panels": {
        "item": "Loose item or flower",
        "other": "Talk, read, shop or other",
        "chest": "Chest",
    },
    "bars": {"bar": "Enemy bar visible", "no-bar": "No enemy bar"},
}
SKIP = "unsure"
GOALS = {"panels": {"item": 20, "other": 30}, "bars": {"bar": 50, "no-bar": 50}}


def private(path: Path) -> Path:
    path = path.resolve()
    if ".dev-data" not in path.parts:
        raise ValueError("Keep private sessions and exports under .dev-data")
    return path


def digest(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class Cards:
    """One local batch per sessions directory and task. Persist only answers and source IDs."""

    def __init__(self, sessions: Path, task: str):
        self.root, self.task = private(sessions), task
        if not self.root.is_dir():
            raise ValueError(
                "Missing sessions directory. Use --sessions to select the saved runs."
            )
        self.choices = {**CHOICES[task], SKIP: "Unsure or already used"}
        self.log = self.root / f"review-{task}.json"
        self.labels = (
            json.loads(self.log.read_text(encoding="utf-8"))
            if self.log.exists()
            else []
        )
        self.files = {}
        self.skipped = Counter()
        folder = "prompts" if task == "panels" else "pictures"
        # Interleave runs, so a long time in one place does not dominate the first page.
        groups = [
            sorted(d.glob("*.png")) for d in sorted(self.root.glob(f"*/{folder}"))
        ]
        for group in zip_longest(*filter(bool, groups)):
            for f in group:
                if f is None:
                    continue
                if (
                    not f.stem.isascii()
                    or not f.stem.isdigit()
                    or not f.resolve().is_relative_to(self.root)
                ):
                    self.skipped["non_sample"] += 1
                    continue
                data = f.read_bytes()
                uid = digest(data)
                if uid in self.files:
                    self.skipped["duplicate"] += 1
                    continue
                if (
                    not data.startswith(b"\x89PNG\r\n\x1a\n")
                    or cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
                    is None
                ):
                    self.skipped["unreadable"] += 1
                    continue
                self.files[uid] = f
        seen = set()
        for row in self.labels:
            uid = row["id"]
            if (
                uid in seen
                or uid not in self.files
                or row["label"] not in self.choices
                or row["file"] != self.files[uid].relative_to(self.root).as_posix()
            ):
                raise ValueError(
                    "Duplicate, changed or missing evidence. Check this batch before continuing."
                )
            seen.add(uid)
        self.pending = [uid for uid in self.files if uid not in seen]

    def status(self):
        counts = Counter(r["label"] for r in self.labels)
        return {
            "task": self.task,
            "available": len(self.files),
            "left": len(self.pending),
            "answers": dict(counts),
            "skipped": dict(self.skipped),
            "still_needed": {
                k: max(0, v - counts[k]) for k, v in GOALS[self.task].items()
            },
        }

    def _write(self, updated):
        # Catch a second reviewer using a stale browser session.
        disk = (
            json.loads(self.log.read_text(encoding="utf-8"))
            if self.log.exists()
            else []
        )
        if self.labels != disk:
            raise ValueError(
                "Answers changed in another session. Restart this reviewer."
            )
        with tempfile.NamedTemporaryFile(
            mode="w", dir=self.root, delete=False, encoding="utf-8"
        ) as f:
            json.dump(updated, f, indent=1)
        Path(f.name).replace(self.log)
        self.labels = updated

    def _read(self, uid):
        path = self.files[uid]
        if path.resolve().is_relative_to(self.root) and path.is_file():
            data = path.read_bytes()
            if digest(data) == uid:
                return data
        raise ValueError("Source changed during review. Recheck the batch.")

    def picture(self, m, n):
        if self.pending and m == self.pending[0]:
            try:
                return self._read(m), "image/png"
            except ValueError:
                return None
        return None

    def answer(self, form, by):
        uid, kind = form.get("id", [""])[0], form.get("label", [""])[0]
        if kind not in self.choices or not self.pending or self.pending[0] != uid:
            raise ValueError(
                "Stale card or invalid answer. Review the current picture."
            )
        self._read(uid)
        row = {
            "id": uid,
            "file": self.files[uid].relative_to(self.root).as_posix(),
            "label": kind,
            "by": by,
        }
        self._write(self.labels + [row])
        self.pending.pop(0)
        return "Saved · " + self.choices[kind]

    def undo(self):
        if not self.labels:
            return ""
        uid = self.labels[-1]["id"]
        self._write(self.labels[:-1])
        self.pending.insert(0, uid)
        return uid

    def _images(self, kind):
        for row in self.labels:
            if row["label"] == kind:
                data = self._read(row["id"])
                yield cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)

    def score(self, kinds):
        """Read-only check. Never overwrite an existing approval or enable controls."""
        if any(self.status()["still_needed"].values()):
            raise ValueError("More labelled examples are needed. See --status.")
        if self.task == "bars":
            sys.path.insert(0, str(TOOLS / "enemy_eyes"))
            import healthbar

            return healthbar.check_images(self._images("bar"), self._images("no-bar"))
        sys.path.insert(0, str(TOOLS / "outdoor_map"))
        import prompts

        icons = prompts.detect.load_kinds(private(kinds))
        if not icons:
            raise ValueError(
                "Missing prompt icons. Set --kinds to the original prompt_kinds directory."
            )
        result = prompts.check_images(
            icons, self._images("other"), self._images("chest"), self._images("item")
        )
        item = result["item"]
        result["item_guide_100"] = item["rows"] >= 100 and item["pass"]
        result["chests_mistaken_for_items"] = sum(
            prompts.take(prompts.detect.prompt_kind(im, icons)) == "item"
            for im in self._images("chest")
        )
        result["item_no_errors"] = (
            item["pass"]
            and item["rows"] == item["right"]
            and not result["chests_mistaken_for_items"]
        )
        return result

    def export(self, folder):
        """Stage a separate, complete set for the existing checkers. Preserve the originals."""
        dest = private(folder)
        if dest.exists() or not dest.parent.is_dir():
            raise ValueError(
                "Choose a new export name in an existing private directory."
            )
        chosen = [r for r in self.labels if r["label"] != SKIP]
        if any(self.status()["still_needed"].values()):
            raise ValueError("More labelled examples are needed. See --status.")
        total = sum(self.files[r["id"]].stat().st_size for r in chosen)
        if shutil.disk_usage(dest.parent).free < total + 15_001_000_000:
            raise ValueError("Keep 15 GB free. Leave labels in place and export later.")
        with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
            stage = Path(temp) / "ready"
            for kind in CHOICES[self.task]:
                (stage / kind).mkdir(parents=True)
            for r in chosen:
                uid = r["id"]
                (stage / r["label"] / (uid + ".png")).write_bytes(self._read(uid))
            (stage / "review.json").write_text(
                json.dumps(self.labels, indent=1), encoding="utf-8"
            )
            stage.rename(dest)

    def render(self, key, last):
        counts = self.status()["answers"]
        progress = " &nbsp; · &nbsp; ".join(
            f"{self.choices[k]} {counts.get(k, 0)}/{v}"
            for k, v in GOALS[self.task].items()
        )
        undo = (
            f"<form method=post action='/undo?k={key}'><button class=q>Undo last answer</button></form>"
            if self.labels
            else ""
        )
        if self.pending:
            uid = self.pending[0]
            title = (
                "What does this prompt offer?"
                if self.task == "panels"
                else "Is there a health bar above an enemy?"
            )
            buttons = "".join(
                f"<button name=label value='{k}' class='{'q' if k == SKIP else ''}' disabled>{i} · {v}</button>"
                for i, (k, v) in enumerate(self.choices.items(), 1)
            )
            card = f"""<h1>{title}</h1>
<img src="/pic?k={key}&amp;m={uid}" alt="Private sample" title="Click for full resolution" onclick="this.classList.toggle('zoom')">
<form method=post action="/say?k={key}"><input type=hidden name=id value="{uid}">{buttons}</form>
<script>
const img = document.querySelector("main img");
function ready() {{ if(img.naturalWidth) document.querySelectorAll("button[name]").forEach(b=>b.disabled=false); }}
img.addEventListener("load", ready); ready();
</script>"""
        else:
            card = (
                "<h1>Review complete</h1>"
                if self.labels
                else "<h1>No numbered samples found</h1>"
            )
        return f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width">
<title>Private review · {self.task}</title>
<style>{review.CSS}main{{max-width:1260px}} img{{max-height:58vh;object-fit:contain;background:#080e19;margin:8px 0 20px;cursor:zoom-in}} img.zoom{{width:auto;max-height:none;cursor:zoom-out}}
h1{{font-size:clamp(20px,3vw,30px)}}small{{color:#80ead3}}button:disabled{{opacity:.45}}</style>
<main><small>LOCAL REVIEW &nbsp; / &nbsp; {self.task.upper()} &nbsp; / &nbsp; {len(self.labels)} of {len(self.files)} answered</small>
{card}<p>{progress} &nbsp; · &nbsp; Skipped {counts.get(SKIP, 0)}</p>
<p>Use number keys or buttons. Click the image to zoom. Counts alone never enable actions.</p>
<small>{html.escape(last)}</small>{undo}</main>{review.SHORTCUTS}"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=CHOICES)
    parser.add_argument("--sessions", type=Path, default=review.DEV / "game_sessions")
    parser.add_argument("--by", choices=("owner", "pc"), default="owner")
    parser.add_argument(
        "--kinds", type=Path, default=review.DEV / "game_sessions" / "prompt_kinds"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--score",
        action="store_true",
        help="run existing checks in place, no approval files",
    )
    mode.add_argument(
        "--export", type=Path, help="new .dev-data folder for human-sorted images"
    )
    mode.add_argument("--status", action="store_true")
    args = parser.parse_args()
    try:
        cards = Cards(args.sessions, args.task)
        print(json.dumps(cards.status(), indent=1))
        if args.score:
            result = cards.score(args.kinds)
            print(json.dumps(result, indent=1))
            passed = result["pass"] if args.task == "bars" else result["item_no_errors"]
            return 0 if passed else 1
        if args.export:
            cards.export(args.export)
        elif not args.status:
            review.serve(cards, args.by)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
