"""Private previews are separate from approved downloads. No native game needed."""

import hashlib
import json
import time
from types import SimpleNamespace

import pytest

from bot_mmorpg.plugins.gameplay import factory_preview, games, packages
from bot_mmorpg.plugins.gameplay.adapter import ActionSpec, GameAdapter, Observation
from bot_mmorpg.plugins.gameplay.play import PlayManager
from devtools.foobillard.app_check import verify_play


class FixtureGame(GameAdapter):
    game_id = "foobillard"

    def reset(self, seed, challenge):
        self.seed, self.frames = seed, 0
        return self.observe()

    def observe(self):
        return Observation(self.frames, time.monotonic())

    def allowed_actions(self):
        return [ActionSpec("aim")]

    def step(self, action):
        if action["aim"]:
            self.frames += 1
            time.sleep(0.01)

    def status(self):
        return dict(
            done=self.seed != 20 and self.frames >= 2,
            success=self.seed == 17,
            outcome="Sink" if self.seed == 17 else "Miss",
            image="data:image/png;base64,fixture",
        )

    def stop(self):
        pass


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    folder = tmp_path / factory_preview.FOLDER / "foobillard"
    folder.mkdir(parents=True)
    model = b'{"choice":0.5}'
    (folder / "student.json").write_bytes(model)
    weights = hashlib.sha256(model).hexdigest()
    report = json.dumps(
        {
            "schema": "factory-score.v1",
            "game": "foobillard",
            "verdict": "PASS",
            "weights_sha256": weights,
        }
    ).encode()
    (folder / "report.json").write_bytes(report)
    monkeypatch.setitem(
        factory_preview.PINS,
        "foobillard",
        (weights, hashlib.sha256(report).hexdigest()),
    )
    module = SimpleNamespace(
        FoobillardAdapter=FixtureGame,
        MAX_STEPS=100,
        ready=lambda: True,
        make_policy=lambda data: lambda obs: {"aim": data["choice"]},
    )
    monkeypatch.setattr(games, "foobillard", module, raising=False)
    return folder


def test_private_play_keeps_missed_shots_and_checks_stop(tmp_path, bundle):
    pytest.importorskip("httpx")
    pytest.importorskip("fastapi")
    result = verify_play(tmp_path)
    assert result["verdict"] == "PASS", result
    assert result["stop"] == "stopped"
    assert [s["seed"] for s in result["shots"]] == [17, 18, 19]
    assert [s["success"] for s in result["shots"]] == [True, False, False]
    assert packages.scan(tmp_path) == []
    assert not list(tmp_path.rglob("active_model.json"))
    assert not list(tmp_path.rglob("store_source.json"))


@pytest.mark.parametrize("filename", ["student.json", "report.json"])
def test_play_rechecks_both_files_after_discovery(tmp_path, bundle, filename):
    manager = PlayManager(tmp_path)
    (row,) = packages.register_installed(manager, tmp_path)
    assert row["origin"] == "factory" and "repo_id" not in row
    (bundle / filename).write_bytes(b"{}")
    assert packages.register_installed(manager, tmp_path) == []
    manager.start(row["policy_id"])
    deadline = time.monotonic() + 5
    while manager.status()["state"] == "starting" and time.monotonic() < deadline:
        time.sleep(0.01)
    assert manager.status()["state"] == "error"
    assert "files changed" in manager.status()["error"]


@pytest.mark.parametrize(
    "change", [{"game": "other"}, {"verdict": "FAIL"}, {"weights_sha256": "wrong"}]
)
def test_even_pinned_report_must_match_game_model_and_verdict(tmp_path, bundle, change):
    path = bundle / "report.json"
    report = json.loads(path.read_bytes())
    path.write_text(json.dumps({**report, **change}))
    weights, _ = factory_preview.PINS["foobillard"]
    factory_preview.PINS["foobillard"] = (
        weights,
        hashlib.sha256(path.read_bytes()).hexdigest(),
    )
    with pytest.raises(ValueError):
        factory_preview.checked_model(bundle, "foobillard")


def test_no_engine_no_preview(tmp_path, bundle):
    games.foobillard.ready = lambda: False
    assert packages.register_installed(PlayManager(tmp_path), tmp_path) == []


def test_extra_file_is_not_part_of_the_export(tmp_path, bundle):
    (bundle / "untrusted.py").write_text("raise AssertionError()")
    assert packages.register_installed(PlayManager(tmp_path), tmp_path) == []


def test_unpinned_model_and_symlink_are_refused(tmp_path, bundle, monkeypatch):
    path = bundle / "student.json"
    with monkeypatch.context() as context:
        context.delitem(factory_preview.PINS, "foobillard")
        assert packages.register_installed(PlayManager(tmp_path), tmp_path) == []
    target = path.rename(tmp_path / "elsewhere.json")
    try:
        path.symlink_to(target)
    except OSError:
        pytest.skip("File symlinks are unavailable on this system")
    assert packages.register_installed(PlayManager(tmp_path), tmp_path) == []
