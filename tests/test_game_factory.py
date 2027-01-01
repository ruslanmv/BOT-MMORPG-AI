"""Factory invariants. Only a toy adapter is scored, never reserved game layouts."""

from types import SimpleNamespace

import pytest

from bot_mmorpg.plugins.gameplay import foobillard_shots as shots
from bot_mmorpg.plugins.gameplay.adapter import AdapterError
from bot_mmorpg.plugins.gameplay.games import foobillard
from bot_mmorpg.plugins.gameplay.neural_ranker import NeuralRanker
from devtools.foobillard import pilot
from devtools.game_factory import cli


@pytest.fixture
def factory(tmp_path, monkeypatch):
    plan = tmp_path / "rule"
    engine = tmp_path / "engine"
    plan.write_text("Pick the bigger number")
    engine.write_bytes(b"fixture")
    rows = [([[2], [-2]], 0, True), ([[-2], [2]], 1, True)]

    def compare(student, split):
        calls.append(split)
        rank = NeuralRanker(student, actions=g.ACTIONS, features=g.FEATURES)
        wins = [rank.predict([[k], [-k]]) == int(k < 0) for k in (3, -3)]
        return {"wins": sum(wins)}, wins

    calls = []
    g = SimpleNamespace(
        ID="numbers",
        TITLE="Bigger number",
        HEADLINE="Choose the biggest",
        PLAN=plan,
        PLAN_SHA256=cli.sha(plan),
        SOURCES=(),
        COUNTS={"teach": 2, "check": 2, "final": 2},
        VIDEO=[],
        ACTIONS=("first", "second"),
        FEATURES=("value",),
        engine=lambda: engine,
        lessons=lambda: rows,
        validate=lambda: {"wins": 2},
        benchmark=compare,
        calls=calls,
        passed=lambda scores, n: scores["wins"] == n,
        verify_play=lambda root: {"verdict": "PASS"},
    )
    monkeypatch.setitem(cli.PLAY_SOURCES, g.ID, ())
    f = cli.Factory(g, tmp_path / "work", tmp_path / "app")
    f.pins, f.result = tmp_path / "pin", tmp_path / "score"
    return f


def train(f):
    for stage in ("register", "validate", "teach", "train"):
        result = f.run(stage)
    cli.save(f.pins, result)


def deliver(f, monkeypatch):
    train(f)
    score = f.run("benchmark")
    cli.save(f.result, score)
    monkeypatch.setitem(
        cli.PINS, f.game.ID, (score["weights_sha256"], cli.sha(f.result))
    )
    assert f.run("export")["status"] == "testing"


def test_second_adapter_learns_and_exports_only_data(factory, monkeypatch):
    f = factory
    deliver(f, monkeypatch)
    assert f.run("benchmark")["reran_layouts"] is False
    assert f.game.calls == ["check", "final"]
    assert {p.name for p in f.preview.iterdir()} == {"student.json", "report.json"}
    with pytest.raises(ValueError, match="latest-play"):
        f.run("prepare-video")
    assert f.run("verify-play")["verdict"] == "PASS"
    assert not f.run("prepare-video")["publish"]
    brief = cli.require(f.work / "video-brief.json")
    assert brief["approval"] == "required" and brief["matching_engine"]
    f.game.engine().write_bytes(b"changed")
    with pytest.raises(ValueError, match="verification"):
        f.run("prepare-video")
    f.run("verify-play")
    f.run("prepare-video")
    for filename in ("latest-play.json", "video-brief.json"):
        proof = cli.require(f.work / filename)
        assert not proof["matching_engine"]
        assert proof["engine_sha256"] == cli.sha(f.game.engine())
        assert proof["frozen_engine_sha256"] == brief["engine_sha256"]
    assert f.game.calls == ["check", "final"]


def test_failed_retry_invalidates_play_receipt(factory, monkeypatch):
    deliver(factory, monkeypatch)
    factory.run("verify-play")
    factory.run("prepare-video")
    factory.game.verify_play = lambda root: {"verdict": "FAIL"}
    with pytest.raises(ValueError, match="Play failed"):
        factory.run("verify-play")
    with pytest.raises(ValueError, match="verification"):
        factory.run("prepare-video")
    assert cli.require(factory.work / "video-brief.json")["state"] == "withdrawn"


def test_tampering_blocks_delivery_and_missing_archive_never_rescores(
    factory, monkeypatch
):
    f = factory
    deliver(f, monkeypatch)
    (f.preview / "script.py").write_text("pass")
    with pytest.raises(ValueError, match="Preview"):
        f.run("verify-play")
    report = cli.require(f.result)
    f.result.write_bytes(cli.encode(dict(report, trials_sha256="changed")))
    with pytest.raises(ValueError, match="matching"):
        f.run("export")
    f.result.unlink()
    with pytest.raises(ValueError, match="Missing"):
        f.run("benchmark")
    assert f.game.calls == ["check", "final"]


def test_training_rejects_changed_lessons_or_engine(factory):
    f = factory
    with pytest.raises(ValueError, match="registration"):
        f.run("teach")
    f.run("register")
    f.run("validate")
    f.run("teach")
    (f.work / "lessons.json").write_text("[]")
    with pytest.raises(ValueError, match="Training data"):
        f.run("train")
    f.game.engine().write_bytes(b"other")
    with pytest.raises(ValueError, match="validated"):
        f.run("teach")


def test_an_interrupted_comparison_is_spent(factory):
    train(factory)
    factory.game.benchmark = lambda *_: ({}, [])
    with pytest.raises(ValueError, match="Incomplete"):
        factory.run("benchmark")
    with pytest.raises(FileExistsError):
        factory.run("benchmark")


@pytest.mark.parametrize("game", [pilot, cli.multi], ids=["last-nine", "five-ball"])
def test_recorded_foobillard_hashes_and_pass_rule(tmp_path, game):
    f = cli.Factory(game, tmp_path, tmp_path)
    assert f.identity()["rights"] == "research_only"
    pin, score = cli.require(f.pins), cli.require(f.result)
    assert cli.PINS[game.ID] == (pin["weights_sha256"], cli.sha(f.result))
    assert score["freeze_sha256"] == cli.sha(f.pins)
    assert pin["plan_sha256"] == game.PLAN_SHA256 == score["plan_sha256"]
    assert score["weights_sha256"] == pin["weights_sha256"]
    assert score["trials"] == game.COUNTS["final"]
    for path in (*game.SOURCES, *cli.SHARED[1:]):
        assert cli.sha(cli.ROOT / path) == pin["sources"][path]
    assert game.passed(score["scores"], score["trials"])
    assert game.passed(pin["check"], game.COUNTS["check"])


@pytest.mark.parametrize(
    "who,field",
    [
        ("student", "wins"),
        ("student", "scratches"),
        ("nearest", "wins"),
        ("random", "wins"),
    ],
)
def test_each_gate_matters(who, field):
    scores = dict(
        student=dict(wins=70, scratches=10), nearest=dict(wins=55), random=dict(wins=45)
    )
    assert pilot.passed(scores, 100)
    scores[who][field] += -1 if (who, field) == ("student", "wins") else 1
    assert not pilot.passed(scores, 100)


@pytest.mark.parametrize(
    "line",
    [
        "",
        "1 0 1 0 0 0 0 -1",
        "0 0 0 0 0 0 0 3",
        "0 0 0 nan 0 0 0 -1",
        "1 2 0 0 0 0 0 4",
    ],
)
def test_engine_protocol_rejects_corruption(line):
    with pytest.raises(ValueError):
        shots._parse(line, False)


def test_runtime_decides_before_simulation_and_never_asks_teacher(monkeypatch):
    adapter = foobillard.FoobillardAdapter()
    obs = adapter.reset(17, None)
    monkeypatch.setattr(pilot, "teacher", lambda *_: pytest.fail("teacher at runtime"))
    seen = []

    def shoot(batch, *, trace):
        assert trace
        seen.extend(batch)
        return [shots.Result(True, True, True, 2, (obs.info["table"],) * 2)]

    monkeypatch.setattr(shots, "shoot", shoot)
    monkeypatch.setattr(foobillard, "FRAME_SECONDS", 0)
    monkeypatch.setattr(foobillard, "_image", lambda *_: "scratch")
    model = cli.fit(
        [[[float(i == j)] * 9 for i in range(6)] for j in range(6)],
        list(range(6)),
        pilot.ACTIONS,
        pilot.FEATURES,
    )
    with pytest.raises(ValueError):
        foobillard.make_policy(dict(model, script="ineligible"))
    policy = foobillard.make_policy(model)
    action = policy(obs)
    adapter.step({})
    with pytest.raises(AdapterError):
        adapter.step({"strike": True, "pocket": 8})
    assert not seen
    adapter.step(action)
    for _ in range(foobillard.AIM_TICKS):
        adapter.step(policy(adapter.observe()))
    assert seen == [(obs.info["table"], action["pocket"])]
    assert not adapter.status()["success"]
    assert "Scratch" in adapter.status()["outcome"]
    adapter.stop()
    adapter.step(action)
    assert len(seen) == 1


def test_failed_archived_score_is_visible_but_cannot_be_promoted(factory):
    train(factory)
    factory.game.benchmark = lambda *_: ({"wins": 0}, [False, False])
    score = factory.run("benchmark")
    cli.save(factory.result, score)
    assert factory.run("benchmark")["verdict"] == "FAIL"
    with pytest.raises(ValueError, match="passing score"):
        factory.run("export")
