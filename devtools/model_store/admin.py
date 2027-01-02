"""Admin-only tools for the ModelHub "Download models" store (development only, never shipped).

Only the BOT-MMORPG-AI admin publishes. The app itself has no upload button: it only
searches, shows, installs and tries models.

    # 1. publish a trained AutoTeach bundle as an official model repo
    python devtools/model_store/admin.py publish BUNDLE_DIR --name autoteach-flare-screens \
        --title "Flare screens" --game "Flare" --genre rpg --license cc-by-sa-3.0 \
        --summary "Knows which screen is open" --score "90/90 on a new play session" \
        --example example.jpg --readme README.md

    # 2. put it on the approved list (pins the exact weights fingerprint)
    python devtools/model_store/admin.py approve ruslanmv/autoteach-flare-screens

    # list / remove
    python devtools/model_store/admin.py list
    python devtools/model_store/admin.py unapprove ruslanmv/autoteach-flare-screens

Needs ``huggingface_hub`` and the admin's Hugging Face token (HF_TOKEN or a logged-in
CLI). The approved list lives in the dataset repo ``ruslanmv/bot-mmorpg-ai-approved``
(file ``approved.json``), which only the admin account can change. If an admin
signing key is configured (``--key``), the list is also signed (Ed25519).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from bot_mmorpg.plugins.ai_training import export as ex  # noqa: E402
from bot_mmorpg.plugins.ai_training import signing, store  # noqa: E402

ADMIN = "ruslanmv"
LIST_REPO = f"{ADMIN}/bot-mmorpg-ai-approved"
TAGS = ["game-ai", store.TAG, "autoteach", "research"]


def _api():
    from huggingface_hub import HfApi

    return HfApi()


def card_front_matter(a, *, architecture=None) -> str:
    fields = {
        "title": a.title,
        "game_name": a.game,
        "game_genre": a.genre,
        "summary": a.summary,
        "score": a.score,
        "license": a.license,
        "library_name": "pytorch",
        "pipeline_tag": "image-classification",
    }
    if architecture == "crafter_policy":
        # JSON ridge coefficients plus a local planner, no torch checkpoint.
        fields.pop("library_name")
        fields.pop("pipeline_tag")
    lines = ["---"] + [
        f'{k}: "{v}"'
        if k in ("title", "game_name", "summary", "score")
        else f"{k}: {v}"
        for k, v in fields.items()
        if v
    ]
    extra = [store.DEV_TAG] if getattr(a, "audience", "dev") == "dev" else []
    tags = [t for t in TAGS if t != store.TAG or not getattr(a, "not_in_store", False)]
    lines += ["tags:"] + [f"  - {t}" for t in tags + [a.genre] + extra]
    return "\n".join(lines + ["---", ""])


def publish(a) -> None:
    if not a.name.startswith(store.PREFIX):
        raise SystemExit(f"model names must start with '{store.PREFIX}'")
    if a.genre not in store.GENRES:
        raise SystemExit(f"genre must be one of {store.GENRES}")
    if not a.video:
        raise SystemExit(
            "every published model needs its evidence video (--video): a 30-60 s clip of "
            "this model on a recording it never trained on (factory makes it; or "
            "devtools/sim_games/demo_video.py --bundle)"
        )
    video = Path(a.video)
    if video.suffix.lower() != ".mp4" or not video.is_file():
        raise SystemExit(f"--video must be an existing .mp4 file: {video}")
    bundle = Path(a.bundle)
    _, manifest = ex.load_bundle(
        bundle
    )  # refuse anything that would not load safely in the app
    repo_id = f"{ADMIN}/{a.name}"
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        for f in ("model.pth", "student_manifest.json"):
            (t / f).write_bytes((bundle / f).read_bytes())
        (t / "evidence.mp4").write_bytes(video.read_bytes())
        if a.example:
            ext = Path(a.example).suffix.lower()
            (t / f"example{ext}").write_bytes(Path(a.example).read_bytes())
        body = (
            Path(a.readme).read_text(encoding="utf-8")
            if a.readme
            else f"# {a.title}\n\n{a.summary}\n"
        )
        if body.startswith("---"):
            body = body.split("---", 2)[2].lstrip()
        if "evidence.mp4" not in body:
            body += (
                "\n<!-- evidence-video -->\n## ▶ Watch it work\n\n"
                "[A short video of this AI on a recording it never saw](evidence.mp4).\n"
            )
        (t / "README.md").write_text(
            card_front_matter(a, architecture=manifest.get("architecture")) + body,
            encoding="utf-8",
        )
        for name in getattr(a, "also", []):
            src = (bundle / name).resolve()
            if bundle.resolve() not in src.parents:
                raise SystemExit(f"--also must be inside the bundle: {name}")
            if src.is_dir():
                shutil.copytree(
                    src, t / name, ignore=shutil.ignore_patterns("__pycache__")
                )
            else:
                shutil.copyfile(src, t / name)
        sys.path.insert(0, str(REPO))
        from devtools.stats.downloads import MARK, mark_file

        (t / MARK).write_bytes(mark_file(repo_id))  # Hugging Face counts downloads by it
        api = _api()
        api.create_repo(repo_id, repo_type="model", private=False, exist_ok=True)
        api.upload_folder(
            repo_id=repo_id,
            folder_path=str(t),
            commit_message="Publish AutoTeach model (BOT-MMORPG-AI admin)",
        )
    print(
        f"published https://huggingface.co/{repo_id}  (not approved yet: run `approve {repo_id}`)"
    )


def _read_list(api) -> dict:
    from huggingface_hub import hf_hub_download

    try:
        p = hf_hub_download(LIST_REPO, "approved.json", repo_type="dataset")
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 -- first run: no list yet
        return {"models": []}


def _write_list(api, data: dict, key: str | None) -> None:
    data["updated"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    data["about"] = (
        "Models approved by the BOT-MMORPG-AI admin. The app shows them as Official only if the downloaded weights match weights_sha256."
    )
    if key:
        secret = bytes.fromhex(Path(key).read_text().strip())
        body = json.dumps(
            data["models"], sort_keys=True, separators=(",", ":")
        ).encode()
        data["key_id"] = signing.key_id(signing.public_key(secret))
        data["signature"] = signing.sign(secret, body).hex()
    api.create_repo(LIST_REPO, repo_type="dataset", private=False, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "approved.json"
        f.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        api.upload_file(
            path_or_fileobj=str(f),
            path_in_repo="approved.json",
            repo_id=LIST_REPO,
            repo_type="dataset",
            commit_message="Update approved models (BOT-MMORPG-AI admin)",
        )


def approve(a) -> None:
    from huggingface_hub import hf_hub_download

    if not store.compatible_name(a.repo_id):
        raise SystemExit(f"not a compatible name (owner/{store.PREFIX}...)")
    api = _api()
    info = api.model_info(a.repo_id)
    if store.is_bot_package({s.rfilename for s in info.siblings or []}):
        return _approve_bot(a, api, info)
    with tempfile.TemporaryDirectory() as tmp:
        b = Path(tmp)
        for f in ("model.pth", "student_manifest.json"):
            Path(hf_hub_download(a.repo_id, f, revision=info.sha, local_dir=tmp))
        _model, man = ex.load_bundle(
            b
        )  # hash-checked, weights_only: the same check the app runs
        actual = hashlib.sha256((b / "model.pth").read_bytes()).hexdigest()
    if actual != man["weights_sha256"]:
        raise SystemExit("weights do not match their manifest; not approving")
    data = _read_list(api)
    data["models"] = [
        m for m in data.get("models", []) if m.get("repo_id") != a.repo_id
    ]
    data["models"].append(
        {
            "repo_id": a.repo_id,
            "weights_sha256": actual,
            "revision": info.sha,
            "model_id": man["model_id"],
            "audience": a.audience,
            "approved_at": time.strftime("%Y-%m-%d", time.gmtime()),
        }
    )
    if (
        getattr(a, "kind", "watch") == "runnable"
    ):  # play package: only with PASS evidence
        _check_play_package(api, a.repo_id, info.sha)
        data["models"][-1]["kind"] = "runnable"
    data["models"].sort(key=lambda m: m["repo_id"])
    _write_list(api, data, a.key)
    print(
        f"approved {a.repo_id} (weights {actual[:12]}…, audience {a.audience}); "
        + (
            "players see it as Official"
            if a.audience == "public"
            else "listed under 🧪 Test worlds, not among the recommended models"
        )
    )
    update_catalog()


def _approve_bot(a, api, info) -> None:
    """A hand-written bot (no weights): its bot.zip must match the play manifest's sha256 and the manifest must say
    PASS. Bots are always approved as runnable; the approved list pins the bot file's hash (``weights_sha256``)."""
    from huggingface_hub import hf_hub_download

    _check_play_package(api, a.repo_id, info.sha)
    with tempfile.TemporaryDirectory() as tmp:
        man = json.loads(
            Path(
                hf_hub_download(
                    a.repo_id, "play_manifest.json", revision=info.sha, local_dir=tmp
                )
            ).read_text()
        )
        z = Path(
            hf_hub_download(a.repo_id, "bot.zip", revision=info.sha, local_dir=tmp)
        )
        actual = hashlib.sha256(z.read_bytes()).hexdigest()
    if man.get("package") != "bot" or actual != (man.get("bot") or {}).get("sha256"):
        raise SystemExit("bot.zip does not match its play manifest; not approving")
    data = _read_list(api)
    data["models"] = [
        m for m in data.get("models", []) if m.get("repo_id") != a.repo_id
    ]
    data["models"].append({
        "repo_id": a.repo_id, "weights_sha256": actual, "revision": info.sha,
        "model_id": a.repo_id.split("/", 1)[1], "audience": a.audience, "kind": "runnable", "package": "bot",
        "approved_at": time.strftime("%Y-%m-%d", time.gmtime()),
    })  # fmt: skip
    data["models"].sort(key=lambda m: m["repo_id"])
    _write_list(api, data, a.key)
    print(
        f"approved bot {a.repo_id} (bot.zip {actual[:12]}…, audience {a.audience}, runnable)"
    )
    update_catalog()


def _check_play_package(api, repo_id: str, revision: str) -> None:
    """A model is approved as "runnable" only if its play_manifest.json is a play package whose own
    closed-loop evidence says PASS (docs/play-runtime-design.md)."""
    from huggingface_hub import hf_hub_download

    try:
        m = json.loads(
            Path(
                hf_hub_download(repo_id, "play_manifest.json", revision=revision)
            ).read_text()
        )
    except Exception as e:  # noqa: BLE001 - any missing/broken manifest means not runnable
        raise SystemExit(f"not runnable: no readable play_manifest.json ({e})") from e
    if m.get("schema") != "play-package.v1" or m.get("kind") != "runnable":
        raise SystemExit("not runnable: play_manifest.json is not a play-package.v1")
    if (m.get("evidence") or {}).get("verdict") != "PASS":
        raise SystemExit("not runnable: the closed-loop evidence does not say PASS")


def update_catalog() -> None:
    """Every approval updates the website's Game Library (docs/games/catalog.json) at once:
    the new model gets its entry and its released videos. Commit the file in the next PR."""
    import subprocess
    import sys

    script = Path(__file__).resolve().parents[1] / "games" / "sync_catalog.py"
    r = subprocess.run([sys.executable, str(script)], capture_output=True, text=True)
    if r.returncode == 0:
        print(
            "Game Library updated: docs/games/catalog.json (commit it in the next PR)"
        )
    else:
        print(
            "Game Library NOT updated, run devtools/games/sync_catalog.py:",
            (r.stderr or r.stdout)[-300:],
        )


def set_audience(a) -> None:
    api = _api()
    data = _read_list(api)
    hit = [m for m in data.get("models", []) if m.get("repo_id") == a.repo_id]
    if not hit:
        raise SystemExit(f"{a.repo_id} is not on the approved list")
    hit[0]["audience"] = a.value
    _write_list(api, data, a.key)
    print(f"{a.repo_id}: audience {a.value}")


def set_state(a) -> None:
    """live, retired (no new downloads) or blocked (▶ Play stops too); players see it after store-publish."""
    api = _api()
    data = _read_list(api)
    hit = [m for m in data.get("models", []) if m.get("repo_id") == a.repo_id]
    if not hit:
        raise SystemExit(f"{a.repo_id} is not on the approved list")
    hit[0].update(state=a.value, why=a.why or "")
    _write_list(api, data, a.key)
    print(f"{a.repo_id}: {a.value}. Now run store-publish.")


def publish_store(a) -> None:
    sys.path.insert(0, str(REPO))
    from devtools.model_store.store_list import publish as publish_list

    publish_list(a, _api() if a.upload else None, LIST_REPO)


def unapprove(a) -> None:
    api = _api()
    data = _read_list(api)
    before = len(data.get("models", []))
    data["models"] = [
        m for m in data.get("models", []) if m.get("repo_id") != a.repo_id
    ]
    if len(data["models"]) == before:
        raise SystemExit("not on the list")
    _write_list(api, data, a.key)
    print(f"removed {a.repo_id} from the approved list")


def find(a) -> None:
    """Every compatible model with its audience; players see the non-"dev" ones."""
    print(json.dumps(store.search(a.query or "", include_dev=True), indent=2))


def show(a) -> None:
    for m in _read_list(_api()).get("models", []):
        print(
            f"{m['repo_id']:50s} {m['weights_sha256'][:12]}…  "
            f"{m.get('audience', 'public'):6s} {m.get('approved_at', '')}"
        )


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    player = sub.add_parser(
        "stage-player", help="build a verified standalone Hub folder locally"
    )
    player.add_argument("--game", required=True)
    for param in ("--root", "--demo", "--player", "--out"):
        player.add_argument(param, type=Path, required=True)
    pub = sub.add_parser("publish")
    pub.add_argument("bundle")
    for f in (
        "--name",
        "--title",
        "--game",
        "--genre",
        "--license",
        "--summary",
        "--score",
    ):
        pub.add_argument(
            f, required=f in ("--name", "--title", "--game", "--genre", "--license")
        )
    pub.add_argument("--example")
    pub.add_argument(
        "--video", help="evidence video (.mp4, 30-60 s, on unseen data); required"
    )
    pub.add_argument("--readme")
    pub.add_argument(
        "--not-in-store",
        action="store_true",
        help="leave out the store tag: released apps can't load this model yet",
    )
    pub.add_argument(
        "--also",
        action="append",
        default=[],
        help="another file or folder of the bundle to publish (play_manifest.json, code, ...)",
    )
    pub.add_argument("--audience", choices=store.AUDIENCES, default="dev")
    for name in ("approve", "unapprove"):
        sp = sub.add_parser(name)
        sp.add_argument("repo_id")
        sp.add_argument(
            "--key", help="file with the admin's hex Ed25519 secret (optional)"
        )
        if name == "approve":  # nothing reaches players by accident
            sp.add_argument("--audience", choices=store.AUDIENCES, default="dev")
            sp.add_argument(
                "--kind",
                choices=store.KINDS,
                default="watch",
                help="runnable = play package with PASS evidence (the AI really plays)",
            )
    au = sub.add_parser("audience", help="mark an approved model public or dev")
    au.add_argument("repo_id")
    au.add_argument("value", choices=store.AUDIENCES)
    au.add_argument("--key")
    se = sub.add_parser("state", help="take an AI out of the store, or back in")
    se.add_argument("repo_id")
    se.add_argument("value", choices=("live", "retired", "blocked"))
    se.add_argument("--why", help="shown to players who have a blocked AI")
    se.add_argument("--key")
    sp = sub.add_parser("store-publish", help="build the online game list")
    sp.add_argument("--upload", action="store_true", help="put it online (after the owner's yes)")
    sp.add_argument("--out", default=".dev-data/store-v1")
    sp.add_argument("--key")
    sub.add_parser("list")
    fs = sub.add_parser("search")
    fs.add_argument("query", nargs="?", default="")
    a = p.parse_args(argv)
    if a.cmd == "stage-player":
        sys.path.insert(0, str(REPO))
        from devtools.model_store.standalone import stage

        stage(a)
        return 0
    cmds = {
        "publish": publish,
        "approve": approve,
        "unapprove": unapprove,
        "list": show,
        "audience": set_audience,
        "state": set_state,
        "store-publish": publish_store,
        "search": find,
    }
    cmds[a.cmd](a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
