"""Check the frozen comparison contract without opening any real circuit."""

import copy

import pytest

from bot_mmorpg.plugins.gameplay import dust_driver as engine
from devtools.dust_racing import laps, pilot, stages, capture
from devtools.game_factory.cli import ROOT, sha


def model():
    matrices = []
    for before, after in zip(engine.WIDTHS, engine.WIDTHS[1:]):
        matrices.append(
            {"w": [[0.0] * before for _ in range(after)], "b": [0.0] * after}
        )
    matrices[-1]["b"] = [0.0, 0.0, 1.0, 0.0, 0.0, 1.0]
    return {"format": "dust-mlp.v1", "layers": matrices}


def state():
    return dict(
        angle=359,
        x=0,
        y=0,
        kmh=0,
        yaw=0,
        route=[[300, 0], [400, 100], [500, 0]],
        target=0,
        tick=0,
        progress=0,
        offroad=False,
        done=False,
        lap=0,
    )


def test_seven_inputs_no_track_identity_and_six_logits():
    s = state()
    x = engine.features(s)
    assert x == pytest.approx((1 / 30, 1 / 90, 0, 0, 0.75, 0.5, 0.5))
    assert x == engine.features(dict(s, track="elsewhere", tick=46, progress=12))
    assert engine.predict(engine.load_model(model()), s) == (1, 1, 0)
    assert laps.teacher(s) == (0, 1, 0)
    assert laps.simple(dict(s, angle=10)) == (-1, 1, 0)
    assert laps.teacher(dict(s, kmh=130)) == (0, 0, 1)


def test_no_executable_or_nonfinite_weights():
    for value in (float("nan"), float("inf"), -200):
        student = model()
        student["layers"][0]["w"][0][0] = value
        with pytest.raises(ValueError):
            engine.load_model(student)
    student = model()
    student["layers"][-1]["b"].pop()
    with pytest.raises(ValueError):
        engine.load_model(student)


def test_native_engine_is_operator_selected(tmp_path, monkeypatch):
    file = tmp_path / "dustrac-game"
    file.write_bytes(b"fixture")
    file.chmod(0o700)
    file.with_name("engine.sha256").write_text(sha(file))
    monkeypatch.setenv("BOTMMO_DUST_ENGINE", str(file))
    assert engine.engine_path() == file
    file.write_bytes(b"replaced")
    with pytest.raises(ValueError):
        engine.engine_path()


def test_finish_action_retained_no_postfinish_examples(monkeypatch):
    closed = []

    class Sim:
        def __init__(self, track, video_fd):
            self.state = state()

        def step(self, *action):
            assert action == (0, 1, 0)
            return dict(self.state, tick=2, lap=1, progress=3, done=True)

        def close(self):
            closed.append(True)

    monkeypatch.setattr(laps, "Session", Sim)
    rows = []
    result = laps.lap("toy", laps.teacher, examples=rows)
    assert result["lap"] == 1 and result["ticks"] == 2
    assert len(rows) == 1 and rows[0][-2:] == [1, 2]
    with pytest.raises(ZeroDivisionError):
        laps.lap("toy", lambda s: 1 / 0)
    assert closed == [True, True]


def test_disjoint_circuits_and_no_final_media_or_lessons(tmp_path, monkeypatch):
    assert len(set(engine.PRACTICE + laps.DEVELOPMENT + laps.SEALED)) == 16
    assert sha(ROOT / pilot.PLAN) == pilot.PLAN_SHA256
    monkeypatch.setattr(laps, "Session", lambda **kw: pytest.fail("opened a game"))
    for track in laps.SEALED:
        with pytest.raises(ValueError):
            laps.lap(track, laps.teacher, examples=[])
        with pytest.raises(ValueError):
            capture.capture(tmp_path, track, tmp_path / "bad.mp4")


def scores(wins, control):
    return {
        driver: [
            dict(
                track=t,
                lap=int(i < n),
                passed=4 if i < n else 0,
                checkpoints=4,
                ticks=1000 if i < n else engine.LIMIT,
                off_ticks=0,
            )
            for i, t in enumerate(laps.SEALED)
        ]
        for driver, n in zip(stages.DRIVERS, (5, 5, wins, control))
    }


def test_gate_rejects_repeated_tracks_and_premature_end():
    assert stages.passed(scores(4, 1))
    assert not stages.passed(scores(3, 0))
    assert not stages.passed(scores(4, 2))
    clean = scores(5, 1)
    for patch in (
        dict(ticks=5402),
        dict(track=laps.SEALED[2]),
        dict(passed=1),
        dict(lap=0),
    ):
        rows = copy.deepcopy(clean)
        rows["student"][0].update(patch)
        with pytest.raises(ValueError):
            stages.passed(rows)


def test_no_automatic_final_or_unscored_export(tmp_path, monkeypatch):
    game = stages.DustFactory(pilot, tmp_path, tmp_path / "app")
    game.run("register")
    monkeypatch.setattr(stages, "lap", lambda *a: pytest.fail("opened a game"))
    for stage in ("benchmark", "export", "prepare-video"):
        with pytest.raises((ValueError, FileNotFoundError)):
            game.run(stage)


def test_pedal_correction_brakes_before_tight_bends_without_overwriting_teacher():
    from devtools.dust_racing.learn import brake_labels

    row = [0, 0, 0.62, 0, 0.5, 1, 1, 2, 1]
    straight = row.copy()
    straight[5:7] = [0, 0]
    turn, fast = brake_labels([row, straight])
    assert turn == [*row[:-1], 0] and row[-1] == 1
    assert fast == [*straight[:-1], 2]


def test_interrupted_native_comparison_cannot_resume(tmp_path, monkeypatch):
    from devtools.game_factory.cli import save

    work = tmp_path / "fake"
    game = stages.DustFactory(pilot, work, tmp_path / "app")
    monkeypatch.setattr(stages, "ROOT", tmp_path)
    monkeypatch.setattr(stages, "PINS", {})
    monkeypatch.setattr(game, "frozen", lambda: {})
    save(game.pins, {})
    for name in ("student", "untrained"):
        save(game.work / (name + ".json"), model())
    save(
        tmp_path / "devtools/dust_racing/review.json", {"freeze_sha256": sha(game.pins)}
    )

    def abort(track, policy):
        raise RuntimeError("interrupted")

    monkeypatch.setattr(stages, "lap", abort)
    with pytest.raises(RuntimeError, match="interrupted"):
        game.evaluate_once()
    with pytest.raises(FileExistsError):
        game.evaluate_once()
    assert not game.result.exists()


def test_delivery_matches_the_scored_freeze():
    from bot_mmorpg.plugins.gameplay.factory_preview import PINS
    from devtools.game_factory.cli import require

    review = require(ROOT / "devtools/dust_racing/review.json")
    weights, report = PINS[pilot.ID]
    assert report == review["report_sha256"]
    results = (ROOT / "docs/dust-racing-results.md").read_text(encoding="utf-8")
    for value in (weights, report, review["freeze_sha256"]):
        assert len(bytes.fromhex(value)) == 32
        assert value in results
