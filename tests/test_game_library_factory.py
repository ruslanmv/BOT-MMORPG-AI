"""Website-only players must stay distinct from same-game observation models."""

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from devtools.games import register_standalone as register
from devtools.games import sync_catalog as sc

REPO = "ruslanmv/autoteach-example-play"
FOLDER = "tutorials/autoteach-example-play/"
BASE = f"https://huggingface.co/{REPO}/resolve/" + "a" * 40 + "/"


@pytest.fixture
def player():
    return {
        "repo": REPO,
        "id": "example-play",
        "audience": "public",
        "listed": True,
        "kind": "runnable",
        "standalone": {
            "revision": "a" * 40,
            "weights_sha256": "b" * 64,
            "player_sha256": "c" * 64,
        },
    }


@pytest.fixture
def tutorial():
    def cut(shape):
        return {
            "title": "Play",
            "sha256": "d" * 64,
            "approval": {"decision": "owner_approved_editorial"},
            "path": FOLDER + shape + ".mp4",
            "captions": {"vtt": {"path": FOLDER + shape + ".vtt"}},
            "thumbnail": FOLDER + shape + ".jpg",
        }

    return {
        "schema": "library-tutorial.v1",
        "model_repo": REPO,
        "weights_sha256": "b" * 64,
        "videos": [cut("16x9"), cut("9x16")],
        "thumbnail": FOLDER + "16x9.jpg",
        "captions": {"path": FOLDER + "16x9.srt"},
    }


def refresh(player, tutorial):
    def get(url):
        return tutorial if url == sc.BASE + FOLDER + "tutorial.json" else None

    return sc.sync(
        {"games": [player]},
        get_json=get,
        exists=lambda _: True,
        duration=lambda _: 25,
        shots=False,
    )["games"][0]


def test_standalone_has_no_desktop_listing_and_no_invented_tutorial(player):
    result = refresh(player, None)
    assert result["listed"] and result["tutorial"] is None
    assert result["media"][0]["src"] == BASE + "evidence.mp4"
    player["listed"] = False
    assert not refresh(player, None)["listed"]


def test_zip_must_exist_at_reviewed_revision(player):
    with pytest.raises(SystemExit, match="missing player.zip"):
        sc.sync_released(
            {"games": [player]}, [], lambda url: url != BASE + "player.zip"
        )
    player["standalone"]["revision"] = "main"
    with pytest.raises(SystemExit, match="invalid standalone"):
        refresh(player, None)


@pytest.mark.parametrize(
    "field,value",
    [
        ("model_repo", "ruslanmv/autoteach-example-facing"),
        ("weights_sha256", "0" * 64),
        ("model_repo", None),
    ],
)
def test_same_game_different_model_is_rejected(player, tutorial, field, value):
    tutorial[field] = value
    with pytest.raises(SystemExit, match="mismatch"):
        refresh(player, tutorial)


def test_other_models_short_and_pending_short_are_rejected(player, tutorial):
    tall = tutorial["videos"][1]
    tall["path"] = "tutorials/autoteach-example-facing/9x16.mp4"
    with pytest.raises(SystemExit, match="outside"):
        refresh(player, tutorial)
    tall["approval"] = {"decision": "pending"}
    with pytest.raises(SystemExit, match="owner-approved"):
        refresh(player, tutorial)


@pytest.mark.skipif(not shutil.which("node"), reason="Node required for gallery tests")
def test_download_and_separate_short_captions_only_on_the_right_player(
    player, tutorial
):
    g = refresh(player, tutorial)
    gallery = Path(__file__).resolve().parents[1] / "docs/games/gallery.js"
    script = """
    const api = require(process.argv[1]), g = JSON.parse(process.argv[2]);
    console.log(JSON.stringify([
      api.split(g, p => p), api.playerZip(g), api.playerZip({...g, listed:false}),
      api.playerZip({...g, kind:'watch'}), api.playerZip({...g, standalone:null}),
      api.split({...g, tutorial:null}, p => p)
    ]));
    """
    raw = subprocess.check_output(["node", "-e", script, str(gallery), json.dumps(g)])
    gal, url, hidden, watch, legacy, missing = json.loads(raw)
    assert url == BASE + "player.zip?download=true"
    assert hidden is watch is legacy is None
    assert [m["kind"] for m in gal["main"]] == ["gameplay", "tutorial", "short"]
    assert gal["main"][2]["cc"] == FOLDER + "9x16.vtt"
    assert gal["main"][2]["poster"] == FOLDER + "9x16.jpg"
    assert [m["kind"] for m in missing["main"]] == ["gameplay"]


@pytest.fixture
def release(tmp_path, monkeypatch, tutorial):
    def digest(blob):
        return hashlib.sha256(blob).hexdigest()

    video_rev = "f" * 40
    base = sc.video_base(video_rev)
    weights = digest(b"weights")
    tutorial["weights_sha256"] = weights
    assets = {
        BASE + "model.pth": b"weights",
        BASE + "play_manifest.json": json.dumps(
            dict(
                schema="play-package.v1",
                kind="runnable",
                game_id="example",
                controller={"kind": "hybrid"},
                evidence={"verdict": "PASS"},
            )
        ).encode(),
        BASE + "player.zip": b"zip",
        BASE + "evidence.mp4": b"evidence",
        BASE + "student_manifest.json": json.dumps(
            {
                "game_id": "example",
                "model_id": "autoteach-example-play",
                "weights_sha256": weights,
            }
        ).encode(),
    }
    files = {k[len(BASE) :]: digest(v) for k, v in assets.items()}
    assets[BASE + "factory.json"] = json.dumps(
        {
            "schema": "play-release.v1",
            "files": files,
            "game": "example",
            "repo": REPO,
            "controller": "hybrid",
            "video_revision": video_rev,
        }
    ).encode()
    for cut in tutorial["videos"]:
        captions = cut["captions"]
        captions["path"] = captions["vtt"]["path"].replace(".vtt", ".srt")
        for item in [cut, captions, captions["vtt"]]:
            assets[base + item["path"]] = data = item["path"].encode()
            item["sha256"] = digest(data)
        assets[base + cut["thumbnail"]] = image = cut["thumbnail"].encode()
        cut["thumbnail_sha256"] = digest(image)
    assets[base + FOLDER + "tutorial.json"] = json.dumps(tutorial).encode()
    monkeypatch.setattr(register, "fetch", assets.__getitem__)
    monkeypatch.setattr(register, "duration", lambda data: 25)
    monkeypatch.setattr(register, "RECIPES", tmp_path)
    (tmp_path / "example.json").write_text(
        (Path(sc.__file__).parent / "standalone/crafter.json").read_text()
    )
    monkeypatch.setattr(sc, "CATALOG", tmp_path / "catalog.json")
    sc.CATALOG.write_text('{"games":[{"id":"example-facing"}]}')
    return [
        "--game",
        "example",
        "--revision",
        "a" * 40,
        "--player-sha256",
        files["player.zip"],
    ], assets


def test_registration_pins_downloads_and_tutorial_and_is_repeatable(release):
    args, assets = release
    before = sc.CATALOG.read_bytes()
    register.main(args + ["--dry-run"])
    assert sc.CATALOG.read_bytes() == before
    register.main(args)
    first = sc.CATALOG.read_bytes()
    game, other = json.loads(first)["games"]
    assert other == {"id": "example-facing"}
    assert game["id"] == "example-play"
    assert game["standalone"]["video_revision"] == "f" * 40
    for key in [
        "video",
        "short",
        "thumbnail",
        "short_thumbnail",
        "captions_vtt",
        "short_captions_vtt",
    ]:
        assert game["tutorial"][key] in assets
    register.main(args + ["--video-revision", "f" * 40])
    assert sc.CATALOG.read_bytes() == first


@pytest.mark.parametrize(
    "filename",
    ["model.pth", "evidence.mp4", "player.zip", "9x16.mp4", "16x9.vtt", "9x16.jpg"],
)
def test_failed_registration_keeps_original_catalog(release, filename):
    args, assets = release
    url = next(k for k in assets if k.endswith("/" + filename))
    assets[url] = b"unexpected contents"
    old = sc.CATALOG.read_bytes()
    with pytest.raises(SystemExit, match="SHA-256 mismatch"):
        register.main(args)
    assert sc.CATALOG.read_bytes() == old


def test_registration_rejects_mismatched_review_and_failed_play(release):
    args, assets = release
    with pytest.raises(SystemExit, match="revision differs"):
        register.main(args + ["--video-revision", "c" * 40])
    filename = "play_manifest.json"
    assets[BASE + filename] = failed = assets[BASE + filename].replace(b"PASS", b"FAIL")
    manifest = json.loads(assets[BASE + "factory.json"])
    manifest["files"][filename] = hashlib.sha256(failed).hexdigest()
    assets[BASE + "factory.json"] = json.dumps(manifest).encode()
    with pytest.raises(SystemExit, match="passing play"):
        register.main(args)


def test_crafter_release_links_the_reviewed_build_and_both_pinned_cuts():
    from devtools.model_store.standalone import RELEASES
    from devtools.play.factory import RECIPES

    games = json.loads(sc.CATALOG.read_text(encoding="utf-8"))["games"]
    game = next(g for g in games if g["id"] == "crafter-play")
    recipe, release = RECIPES["crafter"], RELEASES["crafter"]
    assert game["repo"] == recipe.repo
    spec = game["standalone"]
    assert spec["weights_sha256"] == recipe.weights
    assert spec["player_sha256"] == release["player"]
    assert spec["video_revision"] == release["video_revision"]
    assert f"/resolve/{spec['revision']}/" in game["media"][0]["src"]
    for field in ("short", "video", "short_captions_vtt", "captions_vtt"):
        assert game["tutorial"][field].startswith(
            sc.video_base(release["video_revision"])
        )
