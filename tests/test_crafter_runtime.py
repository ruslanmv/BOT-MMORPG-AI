"""Offline Play, Stop and a fake Hub. Never download or approve a real model."""

from __future__ import annotations

import hashlib
import io
import json
import sys
import threading
import time
from types import SimpleNamespace

import numpy as np
import pytest

from bot_mmorpg.plugins.ai_training import export, store
from bot_mmorpg.plugins.gameplay import packages
from bot_mmorpg.plugins.gameplay.adapter import ControlLoop, EventRecorder
from bot_mmorpg.plugins.gameplay.games import crafter
from bot_mmorpg.plugins.gameplay.play import PlayManager

REPO = "example/autoteach-crafter-play"


def fake_hub(*, approved=True, verdict="PASS", padding=0, **overrides):
    data = {"schema": "crafter-tiles.v1", "classes": ["blocked", "open", "tree"],
            "coef": [[0.0] * 3 for _ in range(21)]}  # fmt: skip
    raw = json.dumps(data).encode() + b" " * padding
    digest = hashlib.sha256(raw).hexdigest()
    student = {
        "model_id": "test-player",
        "game_id": "crafter",
        "bundle_version": 1,
        "architecture": "crafter_policy",
        "weights_file": "model.pth",
        "weights_format": "json",
        "weights_sha256": digest,
        "preprocessing": {"input_shape": [64, 64, 3]},
        "label_schema": {"classes": data["classes"]},
        **overrides,
    }
    play = {
        "schema": "play-package.v1",
        "game_id": "crafter",
        "kind": "runnable",
        "controller": {"kind": "hybrid"},
        "evidence": {"verdict": verdict},
    }
    files = {"model.pth": raw, "student_manifest.json": json.dumps(student).encode(),
             "play_manifest.json": json.dumps(play).encode()}  # fmt: skip
    entry = {"repo_id": REPO, "kind": "runnable", "weights_sha256": digest}

    def fetch(url, limit):
        if url == store.APPROVED_URL:
            return json.dumps({"models": [entry] if approved else []}).encode()
        if url == f"{store.HF_BASE}/api/models/{REPO}":
            return json.dumps(
                {
                    "id": REPO,
                    "tags": [store.TAG],
                    "sha": "a" * 40,
                    "siblings": [{"rfilename": name} for name in files],
                }
            ).encode()
        assert url.startswith(f"{store.HF_BASE}/{REPO}/resolve/{'a' * 40}/")
        return files[url.rsplit("/", 1)[1]]

    return fetch


class Game:
    def __init__(self, *, seed, length, size):
        assert length == 300 and size == (64, 64)
        self.image = np.zeros((64, 64, 3), dtype=np.uint8)
        self.actions = []
        self.closed = False
        self.health = 9

    def reset(self):
        return self.image

    def step(self, action):
        self.actions.append(action)
        # 3 wood, then table (-2 wood), then the pickaxe
        wood = (3, 1, 0)[len(self.actions) - 1]
        info = {
            "inventory": {"wood": wood, "health": self.health},
            "achievements": {"make_wood_pickaxe": int(action == 11)},
            "semantic": "teacher only",
            "player_pos": "teacher only",
            "reward": 42,
        }
        return self.image, 42, False, info

    def close(self):
        self.closed = True


def test_download_register_and_play_offline(tmp_path, monkeypatch):
    from PIL import Image

    monkeypatch.setitem(sys.modules, "crafter", SimpleNamespace(Env=Game))
    monkeypatch.setattr(packages, "_have", lambda *mods: True)
    record = store.download(REPO, tmp_path, fetch=fake_hub())
    assert record["approved"] and record["status"] == "testing"
    png = io.BytesIO()
    Image.new("RGB", (64, 64)).save(png, "PNG")
    with pytest.raises(store.StoreError, match="Play"):
        store.try_image(REPO, tmp_path, png.getvalue())
    manager = PlayManager(tmp_path)
    (row,) = packages.register_installed(manager, tmp_path)
    assert row["playable"] and row["controller"] == "hybrid"
    policy = manager._policies[row["policy_id"]]
    ad = crafter.CrafterAdapter("headless")
    drive = policy.policy_factory(ad)
    for _ in range(2):
        assert ad.reset(1, "play").info == {}
        game = ad.env
        for i in range(3):
            obs = ad.observe()
            if i:
                assert set(obs.info) == {"inventory"}
            ad.step(drive(obs))
        ad.step(ad.neutral_action())
        assert game.actions == [5, 8, 11] and ad.status()["success"]
        ad.stop()
        assert game.closed


@pytest.mark.parametrize(
    "overrides",
    [
        {"weights_file": "../model.pth"},
        {"weights_format": "pickle"},
        {"game_id": "other"},
        {"weights_sha256": "0" * 64},
        {"padding": 65536},
    ],
)
def test_bad_bundle_refused_before_registration(tmp_path, overrides):
    with pytest.raises(store.StoreError, match="safety check"):
        store.download(REPO, tmp_path, fetch=fake_hub(**overrides))
    assert not packages.scan(tmp_path)


def test_failed_unapproved_and_missing_game(tmp_path, monkeypatch):
    monkeypatch.setattr(packages, "_have", lambda *mods: False)
    for key, hub, reason in [
        ("fail", fake_hub(verdict="FAIL"), "did not pass"),
        ("community", fake_hub(approved=False), "approved list"),
        ("missing", fake_hub(), packages.GET_FIRST),
    ]:
        root = tmp_path / key
        store.download(REPO, root, fetch=hub, accept_community=True)
        (row,) = packages.scan(root)
        assert not row["playable"] and reason in row["reason"]
    assert row["install"] == {
        "how": "site",
        "url": "https://github.com/danijar/crafter",
    }


def test_manifest_cannot_switch_architecture_after_download(tmp_path):
    store.download(REPO, tmp_path, fetch=fake_hub())
    folder = tmp_path / "premium" / "store" / REPO.replace("/", "__")
    manifest = folder / "student_manifest.json"
    changed = json.loads(manifest.read_text())
    changed["architecture"] = "kart_pilot"
    manifest.write_text(json.dumps(changed))
    with pytest.raises(export.ExportError, match="architecture"):
        crafter.make_policy(folder)(crafter.CrafterAdapter("headless"))


def test_stop_releases_without_extra_game_action(tmp_path, monkeypatch):
    entered = threading.Event()
    game = Game(seed=1, length=300, size=(64, 64))

    def step(action):
        game.actions.append(action)
        entered.set()
        time.sleep(0.01)
        return (
            game.image,
            0,
            False,
            {"inventory": {"health": 9}, "achievements": {crafter.GOAL: 0}},
        )

    game.step = step
    monkeypatch.setitem(
        sys.modules, "crafter", SimpleNamespace(Env=lambda **kwargs: game)
    )
    monkeypatch.setattr(packages, "_have", lambda *mods: True)
    store.download(REPO, tmp_path, fetch=fake_hub())
    manager = PlayManager(tmp_path)
    (row,) = packages.register_installed(manager, tmp_path)
    manager._policies[row["policy_id"]].adapter_factory = lambda: (
        crafter.CrafterAdapter("headless")
    )
    manager.start(row["policy_id"])
    assert entered.wait(5)
    assert manager.stop()["state"] == "stopped"
    (log,) = (tmp_path / "play").glob("*.jsonl")
    assert ":" not in log.name
    events = [json.loads(s) for s in log.read_text().splitlines()]
    assert [e["kind"] for e in events[-2:]] == ["release", "stop"]
    assert game.closed and len(game.actions) == sum(
        e["kind"] == "action" for e in events
    )


def test_noop_advances_but_release_and_timeout_do_not(monkeypatch):
    game = Game(seed=1, length=300, size=(64, 64))
    monkeypatch.setitem(
        sys.modules, "crafter", SimpleNamespace(Env=lambda **kwargs: game)
    )
    ad = crafter.CrafterAdapter("headless")
    ad.reset(1, "play")
    ad.step(ad.neutral_action())
    ad.steps = crafter.MAX_STEPS - 1
    ad.step({"move": 0.0})
    ad.step({"move": 1.0})
    assert game.actions == [0] and ad.done and not ad.success
    ad.stop()


def test_death_on_crafting_step_is_a_loss(monkeypatch):
    monkeypatch.setitem(sys.modules, "crafter", SimpleNamespace(Env=Game))
    ad = crafter.CrafterAdapter("headless")
    ad.reset(1, "play")
    ad.env.health = 0
    ad.step({"move": 11.0})
    assert ad.done and not ad.success and ad.outcome == "game over"
    ad.stop()


def test_real_window_close_with_dummy_display(monkeypatch):
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    pygame = pytest.importorskip("pygame")
    pytest.importorskip("crafter")
    ad = crafter.CrafterAdapter()

    def close(obs):
        pygame.event.post(pygame.event.Event(pygame.QUIT))
        return {"move": 1.0}

    result = ControlLoop(ad, close, "hybrid", EventRecorder()).run(1, "play")
    assert result["status"]["outcome"] == "window closed"
    assert result["status"]["steps"] == 0 and not pygame.display.get_init()


def test_dev_install_is_pinned_and_needs_no_torch(tmp_path):
    from devtools.play import install_game

    (tmp_path / ".git").mkdir()
    result = install_game.install(
        "crafter",
        with_player=True,
        dry_run=True,
        repo=tmp_path,
        games_dir=tmp_path / "games",
        env={"BOTMMO_DEV": "1"},
    )
    assert result["result"] == "dry_run"
    assert "crafter==1.8.3" in result["packages"]
    assert all("==" in p and "torch" not in p for p in result["packages"])


def test_crafter_metadata_is_not_a_pytorch_classifier():
    from devtools.model_store import admin

    args = SimpleNamespace(
        title="Pilot",
        game="Crafter",
        genre="other",
        summary="Collect wood",
        score="testing",
        license="apache-2.0",
    )
    assert "pytorch" in admin.card_front_matter(args)
    card = admin.card_front_matter(args, architecture="crafter_policy")
    assert "pytorch" not in card and "image-classification" not in card


def test_crafter_refuses_incompatible_interpreter(tmp_path, monkeypatch):
    from devtools.play import install_game

    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(install_game.sys, "version_info", (3, 10, 9))
    with pytest.raises(install_game.Refused, match="3.11"):
        install_game.install(
            "crafter",
            repo=tmp_path,
            games_dir=tmp_path / "games",
            env={"BOTMMO_DEV": "1"},
        )


def test_packaged_runtime_imports_without_checkout(tmp_path):
    import subprocess

    from devtools.crafter.bundle import copy_runtime

    copy_runtime(tmp_path)
    # A missing transitive import can otherwise resolve from the development checkout.
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "import sys; sys.path.insert(0, '.'); import play; "
            "from bot_mmorpg.plugins.ai_training import export; "
            "from pathlib import Path; "
            "assert Path.cwd() in Path(export.__file__).resolve().parents",
        ],
        cwd=tmp_path,
        check=True,
        timeout=30,
    )
