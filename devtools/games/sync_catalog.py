"""Keep docs/games/catalog.json in step with what is released (dev tool, run after every approval).

1. Every model on the approved list (``bot-mmorpg-ai-approved/approved.json``) gets a catalog
   entry; a newly approved model gets a starter entry (``needs_review: true``) built from its repo
   name, so it shows up in the Game Library at once. Its audience (public / dev) comes from the
   list; an entry whose model left the list is hidden (``listed: false``), never deleted.
   Website-only standalone ZIPs are explicitly curated in the catalog. They pin a Hub revision
   and the hashes of both weights and player, and can be withdrawn by setting listed to false.
   They do not add a package to the desktop app.
2. Each entry's videos are refreshed from what is really on the Hub: the 30 fps showcase
   (``showcase/<name>.mp4``), the clean capture (``presentation/<name>.mp4``) and the evidence
   video (``<name>.mp4`` at the top of the videos dataset, else ``evidence.mp4`` in the model
   repo). Local clips (``local: true``) are kept.
3. Each listed game gets 4 screenshots (``docs/images/gallery/<id>-<n>.jpg``), real frames
   taken with ffmpeg from its showcase video at 20/40/60/80 %, made once and kept.
4. The tutorial block, as below.

For every game in the catalog, read
``bot-mmorpg-ai-videos/tutorials/<repo-name>/tutorial.json`` (``library-tutorial.v1``, written by
AI Video Studio's ``tools/publish_to_library.py`` after the owner approved the video), check that
every file it lists is on the Hub, read the video durations, and copy what the store page shows
(title, videos, captions, thumbnail, chapters, credit) into the catalog. A game without a published
tutorial gets ``"tutorial": null`` and its page shows only the other media. Nothing is uploaded.

    python3 devtools/games/sync_catalog.py            # writes docs/games/catalog.json
    python3 devtools/games/sync_catalog.py --check    # exit 1 if the file would change
    python3 devtools/games/sync_catalog.py --tutorials rps-bot,screeps-bot   # only link the tutorials of these games
    python3 devtools/games/sync_catalog.py --watch naev-bot=bot-naev-gameplay   # a second, narrated gameplay video
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Optional

REPO = Path(__file__).resolve().parents[2]
CATALOG = REPO / "docs" / "games" / "catalog.json"
TUTORIAL_FOLDER = {
    "bar-tank-commander": "bot-beyond-all-reason",
    "lux-ai-s3-bot": "bot-luxai-s3",
}  # catalog id -> tutorials/<folder> on the Hub
BASE = "https://huggingface.co/datasets/ruslanmv/bot-mmorpg-ai-videos/resolve/main/"
APPROVED = "https://huggingface.co/datasets/ruslanmv/bot-mmorpg-ai-approved/resolve/main/approved.json"
MODEL = "https://huggingface.co/{repo}/resolve/main/{path}"
AUTO_KINDS = ("showcase", "clean", "evidence")


def starter_entry(repo: str, audience: str) -> dict:
    """Catalog entry for a newly approved model: shows at once, flagged for a human to polish."""
    name = repo.split("/")[-1]
    gid = name.replace("autoteach-", "")
    title = gid.replace("-", " ").title()
    return {
        "id": gid, "repo": repo, "audience": audience, "needs_review": True,
        "badge": "✅ Recommended" if audience == "public" else "🧪 Test world",
        "genre": "other", "title": title, "cover": None,
        "card_line": "New AI model: see the model card for what it does.",
        "score_line": "see the model card's honest test",
        "pitch": "New AI model, just released. Its model card has the honest test score.",
        "verdict": {"headline": "New", "detail": "", "note": "(the model card has the honest fresh-test score)"},
        "facts": [["Runs on", "Your PC, offline. No graphics card needed for the AI."]],
        "tags": ["New", "Free", "Offline"],
        "links": {"ai": f"https://huggingface.co/{repo}", "game": f"https://huggingface.co/{repo}"},
        "requirements": [["App", "BOT-MMORPG-AI for Windows 10/11 (installer on the Download page); Linux and macOS from source.",
                          "https://github.com/ruslanmv/BOT-MMORPG-AI/releases"]],
        "media": [], "tutorial": None,
    }  # fmt: skip


def auto_media(repo: str, cover, exists: Callable[[str], bool]) -> list:
    """The released videos of one model, in gallery order (pure apart from ``exists``; tested)."""
    name = repo.split("/")[-1]
    out = []
    if exists(BASE + f"showcase/{name}.mp4"):
        out.append(
            {
                "kind": "showcase",
                "label": "▶ Gameplay",
                "sub": "30 fps · real gameplay",
                "src": f"showcase/{name}.mp4",
                "poster": cover,
            }
        )
    if exists(BASE + f"presentation/{name}.mp4"):
        out.append(
            {
                "kind": "clean",
                "label": "🎬 Clean capture",
                "sub": "no overlay",
                "src": f"presentation/{name}.mp4",
                "poster": cover,
            }
        )
    ev = {
        "kind": "evidence",
        "label": "🔬 Test clip",
        "sub": "the AI on new levels",
        "poster": cover,
    }
    if exists(
        BASE + f"{name}.mp4"
    ):  # evidence videos live at the top of the videos dataset
        out.append(dict(ev, src=f"{name}.mp4"))
    elif exists(
        MODEL.format(repo=repo, path="evidence.mp4")
    ):  # and newer models carry a copy
        out.append(dict(ev, src=MODEL.format(repo=repo, path="evidence.mp4"), abs=True))
    return out


GALLERY = REPO / "docs" / "images" / "gallery"
SHOT_AT = (0.2, 0.4, 0.6, 0.8)


def screenshot_paths(gid: str) -> list:
    return [f"images/gallery/{gid}-{i + 1}.jpg" for i in range(len(SHOT_AT))]


def make_screenshots(g: dict, duration=None) -> list:
    """Real frames from the game's showcase video; existing files are kept (made once)."""
    want = screenshot_paths(g["id"])
    if all((REPO / "docs" / p).exists() for p in want):
        return want
    show = next((m for m in g.get("media", []) if m.get("kind") == "showcase"), None)
    if not show:
        return [p for p in want if (REPO / "docs" / p).exists()]
    src = show["src"] if show.get("abs") else BASE + show["src"]
    length = (duration or _duration)(src)
    GALLERY.mkdir(parents=True, exist_ok=True)
    for frac, path in zip(SHOT_AT, want):
        out = REPO / "docs" / path
        if not out.exists():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{length * frac:.2f}", "-i", src,
                            "-frames:v", "1", "-vf", "scale=960:-2", "-q:v", "4", str(out)],
                           check=True, timeout=180)  # fmt: skip
    return want


def standalone_media(g: dict, exists: Callable[[str], bool]) -> list:
    """Check a reviewed standalone release independently of the desktop registry."""
    spec = g["standalone"]
    if (
        g.get("kind") != "runnable"
        or not re.fullmatch(r"ruslanmv/autoteach-[a-z0-9][a-z0-9-]*", g["repo"])
        or not re.fullmatch(r"[a-f0-9]{40}", spec.get("revision", ""))
        or not all(
            re.fullmatch(r"[a-f0-9]{64}", spec.get(key, ""))
            for key in ("weights_sha256", "player_sha256")
        )
    ):
        raise SystemExit(f"{g['id']}: invalid standalone release")
    base = f"https://huggingface.co/{g['repo']}/resolve/{spec['revision']}/"
    for filename in ("player.zip", "evidence.mp4"):
        if not exists(base + filename):
            raise SystemExit(f"{g['id']}: missing {filename} at pinned revision")
    return [
        {
            "kind": "evidence",
            "label": "Gameplay",
            "sub": "Demonstration world",
            "poster": g.get("cover"),
            "src": base + "evidence.mp4",
            "abs": True,
        },
        {"kind": "short"},
    ]


def sync_released(catalog: dict, approved: list, exists: Callable[[str], bool]) -> dict:
    """Add/flag entries from the approved list and refresh their released videos (tested)."""
    out = json.loads(json.dumps(catalog))
    by_repo = {g["repo"]: g for g in out["games"]}
    aud = {m["repo_id"]: m.get("audience", "dev") for m in approved}
    for repo, a in aud.items():
        if repo not in by_repo:
            g = starter_entry(repo, a)
            out["games"].append(g)
            by_repo[repo] = g
    for g in out["games"]:
        if (
            g.get("kind") == "experiment"
        ):  # an honest result with a video but no model: kept as written, no download
            g["listed"] = True
            continue
        if "standalone" in g:
            if g.get("listed") is True:
                g["media"] = standalone_media(g, exists)
            else:
                g["listed"] = False
            continue
        g["listed"] = g["repo"] in aud
        if g["listed"]:
            g["audience"] = aud[g["repo"]]
        kept = [m for m in g.get("media", []) if m.get("kind") not in AUTO_KINDS]
        g["media"] = auto_media(g["repo"], g.get("cover"), exists) + kept
    out["games"].sort(
        key=lambda g: (not g.get("listed", True), g.get("audience") != "public")
    )
    return out


def mmss(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}"


def _get_json(url: str) -> Optional[dict]:
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def _exists(url: str) -> bool:
    req = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status == 200
    except urllib.error.HTTPError:
        return False


def _duration(url: str) -> float:
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", url],
        capture_output=True, text=True, timeout=120, check=True,
    )  # fmt: skip
    return float(r.stdout.strip())


def video_base(revision: Optional[str]) -> str:
    """Resolve tutorial metadata and all its assets at a single dataset commit."""
    if revision is None:
        return BASE
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise SystemExit("invalid video revision")
    return BASE.replace("/main/", f"/{revision}/")


def tutorial_block(
    tj: Optional[dict],
    exists: Callable[[str], bool],
    duration: Callable[[str], float],
    *,
    expected_repo: Optional[str] = None,
    expected_weights: Optional[str] = None,
    video_revision: Optional[str] = None,
) -> Optional[dict]:
    """The store page's tutorial block from a library-tutorial.v1 file (pure, tested)."""
    if tj is None:
        return None
    if tj.get("schema") != "library-tutorial.v1":
        raise SystemExit(f"unexpected tutorial schema {tj.get('schema')!r}")
    if expected_repo and (
        (expected_weights or tj.get("model_repo"))  # older bot videos name no model
        and tj.get("model_repo") != expected_repo
    ):
        raise SystemExit("tutorial model repository mismatch")
    if expected_weights and tj.get("weights_sha256") != expected_weights:
        raise SystemExit("tutorial weights mismatch")
    videos = tj.get("videos") or []
    wide = next((v for v in videos if v["path"].endswith("16x9.mp4")), None)
    tall = next((v for v in videos if v["path"].endswith("9x16.mp4")), None)
    if wide is None:
        raise SystemExit("tutorial.json lists no 16:9 video")
    if (wide.get("approval") or {}).get("decision", "").startswith(
        "owner_approved"
    ) is False:
        raise SystemExit("the 16:9 tutorial is not owner-approved")
    vtt = tj["captions"]["path"].rsplit(".", 1)[0] + ".vtt"
    files = [wide["path"], tj["thumbnail"], tj["captions"]["path"], vtt] + (
        [tall["path"]] if tall else []
    )
    short_vtt = short_image = None
    if tall and expected_weights:
        if (
            not (tall.get("approval") or {})
            .get("decision", "")
            .startswith("owner_approved")
        ):
            raise SystemExit("the vertical tutorial is not owner-approved")
        captions = tall.get("captions") or tj.get("short_captions") or {}
        short_vtt = (captions.get("vtt") or {}).get("path")
        short_image = tall.get("thumbnail") or tj.get("short_thumbnail")
        if not short_vtt or short_vtt == vtt:
            raise SystemExit("provide separate captions for the vertical tutorial")
        files.append(short_vtt)
        if short_image:
            files.append(short_image)
    if expected_weights and expected_repo:
        folder = "tutorials/" + expected_repo.split("/")[-1] + "/"
        if not all(
            re.fullmatch(re.escape(folder) + r"[A-Za-z0-9_-][A-Za-z0-9_.-]*", f)
            for f in files
        ):
            raise SystemExit("tutorial file outside the model's folder")
    base = video_base(video_revision)
    missing = [f for f in files if not exists(base + f)]
    if missing:
        raise SystemExit(f"listed in tutorial.json but not on the Hub: {missing}")
    block = {
        "title": wide["title"],
        "video": wide["path"],
        "video_sha256": wide["sha256"],
        "duration": mmss(duration(base + wide["path"])),
        "thumbnail": tj["thumbnail"],
        "captions_vtt": vtt,
        "chapters": [[c["t"], c["title"]] for c in (wide.get("chapters") or [])],
        "short": tall["path"] if tall else None,
        "short_duration": mmss(duration(base + tall["path"])) if tall else None,
        "made_with": tj.get("made_with", ""),
        "disclosure": tj.get("disclosure", ""),
    }
    if short_vtt:
        block["short_captions_vtt"] = short_vtt
        block["short_thumbnail"] = short_image
    if video_revision:
        for key in (
            "video",
            "short",
            "captions_vtt",
            "short_captions_vtt",
            "thumbnail",
            "short_thumbnail",
        ):
            if block.get(key):
                block[key] = base + block[key]
    return block


def sync(
    catalog: dict, get_json=_get_json, exists=_exists, duration=_duration, shots=True
) -> dict:
    approved = (get_json(APPROVED) or {}).get("models", [])
    out = sync_released(catalog, approved, exists)
    for g in out["games"]:
        if not g.get("listed", True):
            continue
        if (
            g.get("kind") == "experiment"
        ):  # no model repo: its tutorial folder is named in the entry
            g["tutorial"] = tutorial_block(
                get_json(f"{BASE}tutorials/{g['tutorial_folder']}/tutorial.json"),
                exists,
                duration,
            )
            continue
        if shots:
            g["screenshots"] = make_screenshots(g, duration)
        name = g["repo"].split("/")[-1]
        standalone = g.get("standalone")
        revision = (standalone or {}).get("video_revision")
        tj = get_json(f"{video_base(revision)}tutorials/{name}/tutorial.json")
        if (
            tj is None and not standalone and name.endswith("-bot")
        ):  # bot tutorials live under tutorials/bot-<game>/
            tj = get_json(
                f"{BASE}tutorials/bot-{g['id'].removesuffix('-bot')}/tutorial.json"
            )
        if (
            tj is None and not standalone and g["id"] in TUTORIAL_FOLDER
        ):  # a tutorial named after the game, not the repo
            tj = get_json(f"{BASE}tutorials/{TUTORIAL_FOLDER[g['id']]}/tutorial.json")
        g["tutorial"] = tutorial_block(
            tj,
            exists,
            duration,
            expected_repo=g["repo"],
            expected_weights=(standalone or {}).get("weights_sha256"),
            video_revision=revision,
        )
        for m in g["media"]:
            if (
                m.get("src")
                and not m.get("local")
                and not m.get("abs")
                and not exists(BASE + m["src"])
            ):
                raise SystemExit(f"{g['id']}: media not on the Hub: {m['src']}")
    return out


def link_tutorials(catalog: dict, ids: list, get_json=_get_json, exists=_exists, duration=_duration) -> dict:
    """Add or refresh only the tutorial block of these games; everything else stays as it is."""
    games = {g["id"]: g for g in catalog["games"]}
    unknown = [i for i in ids if i not in games]
    if unknown:
        raise SystemExit(f"not in the catalog: {', '.join(unknown)}")

    def one(gid):
        repo = games[gid]["repo"]
        # an experiment has no model repo: its tutorial folder is named in the entry
        folder = games[gid].get("tutorial_folder") or TUTORIAL_FOLDER.get(gid, (repo or gid).split("/")[-1])
        tj = get_json(f"{BASE}tutorials/{folder}/tutorial.json")
        if tj is None:
            raise SystemExit(f"{gid}: no published tutorial")
        return tutorial_block(tj, exists, duration, expected_repo=repo)

    with ThreadPoolExecutor(6) as pool:
        for gid, block in zip(ids, list(pool.map(one, ids))):
            games[gid]["tutorial"] = block
    return catalog


def link_gameplay(catalog: dict, folders: dict, get_json=_get_json, exists=_exists, duration=_duration) -> dict:
    """A narrated gameplay video (tutorials/<folder>/) as a game's Gameplay video; its tutorial stays."""
    games = {g["id"]: g for g in catalog["games"]}
    for gid, folder in folders.items():
        if gid not in games:
            raise SystemExit(f"not in the catalog: {gid}")
        tj = get_json(f"{BASE}tutorials/{folder}/tutorial.json")
        if tj is None:
            raise SystemExit(f"{gid}: nothing published in tutorials/{folder}")
        t, g = tutorial_block(tj, exists, duration), games[gid]
        g["media"] = [m for m in g["media"] if m.get("kind") != "watch"] + [
            {"kind": "watch", "label": "▶ Watch it play", "sub": t["title"], "src": t["video"], "sha256": t["video_sha256"],
             "duration": t["duration"], "captions": t["captions_vtt"], "poster": g.get("cover"), "disclosure": t["disclosure"]}
        ]  # fmt: skip
    return catalog


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--check", action="store_true")
    p.add_argument("--tutorials", default="", help="only these games, separated by commas")
    p.add_argument("--watch", default="", help="game=folder, separated by commas")
    a = p.parse_args(argv)
    before = CATALOG.read_text(encoding="utf-8")
    only = [i for i in a.tutorials.split(",") if i]
    watch = dict(w.split("=") for w in a.watch.split(",") if w)
    if only or watch:
        new = link_gameplay(link_tutorials(json.loads(before), only), watch)
    else:
        new = sync(json.loads(before))
    after = json.dumps(new, indent=2, ensure_ascii=False) + "\n"
    if a.check:
        print("up to date" if after == before else "catalog.json is out of date")
        return 0 if after == before else 1
    CATALOG.write_text(after, encoding="utf-8")
    for g in json.loads(after)["games"]:
        t = g["tutorial"]
        print(
            g["id"],
            "tutorial:",
            f"{t['title']} ({t['duration']})" if t else "none published yet",
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
