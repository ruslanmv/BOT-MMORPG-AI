"""Build the shared handoff list for the AI Video Studio session.

One file says what is ready for a video: every passed bot (from devtools/bot_arena/tasks.json)
and every approved model (from the approved list on Hugging Face), each with its honest verdict,
where its results/replays/gameplay live, and its Hugging Face links. Failed, paused and blocked
tasks are listed under "not_ready" so nobody presents them as a pass.

  HF_TOKEN=... python3 devtools/video_handoff/build_ready.py            # writes docs/video-handoff/ready.json
  HF_TOKEN=... python3 devtools/video_handoff/build_ready.py --upload   # + mirror to the private HF dataset
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if not __package__:
    sys.path.insert(0, str(REPO))

from devtools.video_handoff import release_filter  # noqa: E402

OUT = REPO / "docs" / "video-handoff" / "ready.json"
HANDOFF_DATASET = "ruslanmv/bot-mmorpg-ai-handoff"  # private, shared by both sessions
APPROVED = "https://huggingface.co/datasets/ruslanmv/bot-mmorpg-ai-approved/resolve/main/approved.json"
VIDEOS = "https://huggingface.co/datasets/ruslanmv/bot-mmorpg-ai-videos"


def media(data_dir: str | None) -> dict:
    """What raw material a task has on disk (same layout the Studio reads)."""
    out = {"final_results": [], "replays": [], "event_logs": [], "gameplay": []}
    if not data_dir:
        return out
    d = REPO / data_dir
    if not d.is_dir():
        return out
    for p in sorted(d.rglob("*")):
        rel = str(p.relative_to(REPO))
        if p.suffix == ".jsonl" and "final" in p.name:
            out["final_results"].append(rel)
        elif p.name.endswith(".events.jsonl"):
            out["event_logs"].append(rel)
        elif p.suffix in (".SC2Replay", ".replay", ".dem") or (
            p.parent.name == "replays" and p.is_file()
        ):
            out["replays"].append(rel)
        elif p.parent.name == "gameplay" and p.suffix in (".mp4", ".json"):
            out["gameplay"].append(rel)
    return out


def approved_models() -> list[dict]:
    req = urllib.request.Request(
        APPROVED, headers={"Authorization": f"Bearer {os.environ.get('HF_TOKEN', '')}"}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
    except (OSError, ValueError) as e:
        # Never overwrite the saved handoff with an incomplete list.
        raise RuntimeError("Could not read the approved models") from e
    cat = json.loads((REPO / "docs" / "games" / "catalog.json").read_text(encoding="utf-8"))
    by_repo = {
        g.get("repo"): g
        for g in (cat.get("games", cat) if isinstance(cat, dict) else cat)
    }
    rows = []
    for m in data.get("models", []):
        name = m["repo_id"].split("/")[-1]
        g = by_repo.get(m["repo_id"], {})
        v = g.get("verdict") or {}
        rows.append(
            {
                "kind": "model",
                "id": name,
                "hf_model": f"https://huggingface.co/{m['repo_id']}",
                "audience": m.get("audience", "dev"),
                "verdict": " ".join(
                    x for x in (v.get("headline"), v.get("detail")) if x
                )
                or None,
                "verdict_note": v.get("note"),
                "hf_revision": m.get("revision"),
                **{k: m[k] for k in ("status", "passed", "evaluation") if k in m},
                "media": {
                    x.get("kind"): f"{VIDEOS}/resolve/main/{x['src']}"
                    for x in g.get("media", [])
                    if x.get("src")
                },
                "weights_sha256": m.get("weights_sha256"),
                "tutorial": g.get("tutorial"),
            }
        )
    return rows


def pc_captures() -> list[dict]:
    """Recordings made on the owner's Windows PC that the command center has CHECKED ok
    (devtools/windows_pc/pc_capture.py: sha256, >= 30 fps / 1280x720, frozen bot). Unchecked ones are not listed."""
    try:
        from huggingface_hub import HfApi, hf_hub_download

        files = HfApi().list_repo_files(HANDOFF_DATASET, repo_type="dataset")
    except Exception:  # noqa: BLE001 - offline or no token: no PC captures listed
        return []
    out = []
    for f in sorted(
        x for x in files if x.startswith("pc-captures/") and x.endswith("/checked.json")
    ):
        try:
            c = json.loads(
                Path(
                    hf_hub_download(HANDOFF_DATASET, f, repo_type="dataset")
                ).read_text(encoding="utf-8")
            )
        except Exception:  # noqa: BLE001
            continue
        if c.get("ok") is True:
            base = f.rsplit("/", 1)[0]
            out.append({"game": c["game"], "source_id": c.get("source_id"), "name": c["name"], "folder": f"{HANDOFF_DATASET}/{base}",
                        "videos": c.get("videos", []), "label": c.get("label"), "result": c.get("result")})  # fmt: skip
    return out


def build() -> dict:
    tasks = json.loads((REPO / "devtools" / "bot_arena" / "tasks.json").read_text(encoding="utf-8"))[
        "tasks"
    ]
    ready, not_ready = [], []
    for t in tasks:
        status = t.get("status", "")
        row = {
            "kind": "bot",
            "id": t["id"],
            "title": t.get("title"),
            "verdict": status,
            "doc": t.get("doc"),
            "data": t.get("data"),
            "media": media(t.get("data")),
            "round2": t.get("round2"),
        }
        (ready if status.lower().startswith("pass") else not_ready).append(row)
    ready += approved_models()
    # Resolve exact game IDs before attaching either evidence or permission.
    index = release_filter.Index(REPO)
    pcs = pc_captures()
    unique = release_filter.unique_by(ready + not_ready, "id")
    keep, needs_review = [], []
    for r in ready:
        title = index.title_for(r)
        screen = index.screen(title)
        r["rights"] = screen["category"]
        r["game_id"] = screen["game_id"]
        evidence = index.evidence(r) if screen["video_eligible"] else None
        if evidence and unique.get(r["id"]) is r:
            r["editorial_only"] = evidence["grade"] == "editorial"
            keep.append(r)
        else:
            needs_review.append(r)
        # Legacy captures identify a game only. Keep those in the top-level list for assignment.
        mine = [
            c
            for c in pcs
            if title
            and unique.get(r["id"]) is r
            and c.get("source_id") == r["id"]
            and index.capture_title(c.get("game")) == title
        ]
        if mine:
            r.setdefault("media", {})["pc_captures"] = mine
    ready = keep
    return {
        "schema": "bot-video-handoff.v1",
        "updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "rules": [
            "Editorial-only entries have a recorded score without an explicit pass. Keep drafts private.",
            "PC captures without a verified source ID need manual assignment before use.",
            "Ready is a production queue. Dev models get evidence clips only. Run release_filter.py "
            "with the final video and owner decision before considering YouTube or monetization.",
            "Quote only the verdict text; a FAIL/paused/blocked task is never shown as a pass.",
            "Gameplay footage: >= 30 fps, >= 1280x720, no overlay.",
            "demo-*.events.jsonl / rows with demonstration=true are demonstrations, not the final test.",
            "Bots for commercial games are never published; only free/open games here.",
            "Publishing guardrail (rights.py): 'ready' holds only distribution-eligible games. 'needs_review' games "
            "(research only, e.g. StarCraft II, Pokémon Showdown) may get NO public video, screenshot or promotion "
            "until the owner approves that exact material; restricted games never.",
            "pc_captures: recordings made on the owner's Windows PC, listed only after the command center checked them "
            "(sha256, >= 30 fps / 1280x720, frozen bot); the game's rights still decide what may become public.",
        ],
        "pc_captures": pcs,
        "ready": ready,
        "needs_review": needs_review,
        "not_ready": not_ready,
        "messages": "messages.jsonl in the HF dataset: one JSON per line {time, from, to, text}",
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--upload", action="store_true")
    a = ap.parse_args()
    doc = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(f"{OUT}: {len(doc['ready'])} ready, {len(doc['not_ready'])} not ready")
    if a.upload:
        from huggingface_hub import HfApi

        api = HfApi()
        api.create_repo(
            HANDOFF_DATASET, repo_type="dataset", private=True, exist_ok=True
        )
        api.upload_file(
            path_or_fileobj=str(OUT),
            path_in_repo="ready.json",
            repo_id=HANDOFF_DATASET,
            repo_type="dataset",
            commit_message="ready.json from BOT-MMORPG-AI",
        )
        readme = REPO / "docs" / "video-handoff" / "README.md"
        if readme.exists():
            api.upload_file(
                path_or_fileobj=str(readme),
                path_in_repo="README.md",
                repo_id=HANDOFF_DATASET,
                repo_type="dataset",
                commit_message="README from BOT-MMORPG-AI",
            )
        print(f"uploaded to https://huggingface.co/datasets/{HANDOFF_DATASET}")


if __name__ == "__main__":
    main()
