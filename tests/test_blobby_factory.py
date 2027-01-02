"""Blobby Volley 2 evaluation contract, using synthetic frames and scores only."""

import io
import itertools
import json
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from bot_mmorpg.plugins.gameplay import volley_driver as driver
from devtools.blobby_volley import learn, matches, pilot, stages
from devtools.game_factory import cli


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("A unit test tried to start a real match")

    monkeypatch.setattr(driver, "checked_engine", forbidden)
    monkeypatch.setattr(matches, "Session", forbidden)
    monkeypatch.setattr(stages, "match", forbidden)
    monkeypatch.setattr(pilot, "engine", forbidden)
    monkeypatch.delenv("BOTMMO_BLOBBY_ENGINE", raising=False)


def test_registered_plan_and_independent_opponents():
    assert cli.sha(cli.ROOT / pilot.PLAN) == pilot.PLAN_SHA256
    assert set(driver.PRACTICE) == {"hyp014", "reduced", "axji-0-2"}
    assert {s["opponent"] for s in matches.LESSONS} == set(driver.PRACTICE)
    assert all(100 <= s["seed"] < 1000 for s in matches.LESSONS)
    assert matches.EXHIBITION == dict(
        opponent="reduced", delay=18, seed=51, player=0, server=0, points=15
    )
    for fixtures, opponents, delays, seeds in (
        (matches.DEVELOPMENT, ["Union"], [17, 24], [1201, 1202]),
        (matches.FINAL, ["com_11", "gintonicV9"], [8, 17, 24], [4001, 4002]),
    ):
        expected = set(itertools.product(opponents, delays, seeds, (0, 1), (0, 1)))
        actual = {
            (s["opponent"], s["delay"], s["seed"], s["player"], s["server"])
            for s in fixtures
        }
        assert actual == expected
        assert len(fixtures) == len(expected)


@pytest.mark.parametrize("kind", ["examples", "trace"])
def test_no_test_lessons_or_replay_before_opening_engine(kind):
    allowed_seed = 100 if kind == "examples" else 17
    wrong = (99, 1000) if kind == "examples" else (16, 100)
    for start in (matches.DEVELOPMENT[0], matches.FINAL[0]):
        with pytest.raises(ValueError):
            matches.match(dict(start, seed=allowed_seed), matches.teacher, **{kind: []})
    for seed in wrong:
        with pytest.raises(ValueError):
            matches.match(
                dict(matches.LESSONS[0], seed=seed), matches.teacher, **{kind: []}
            )


def state(right=False):
    ours, theirs = [158, 400, 4.5, -2], [655, 430, 0, 1]
    ball = [336, 213, 2.45, 3]
    if right:
        ours[0], ours[2], ball[0], ball[2] = 642, -4.5, 464, -2.45
        left, right_blob = [145, 430, 0, 1], ours
    else:
        left, right_blob = ours, theirs
    return dict(
        raw=[
            0,
            *left,
            *right_blob,
            *ball,
            0,
            0,
            int(right),
            int(not right),
            int(right),
            1,
            0,
            -1,
            0,
            0,
            0,
        ],
        side="right" if right else "left",
        done=False,
        tick=0,
    )


def model(untrained=False):
    layers = [np.zeros(shape).tolist() for shape in driver.SHAPES]
    layers[-1] = [1, 0, 0, 1, 0] if untrained else [0, 0, 1, 0, 1]
    return dict(
        schema="blobby-volley.mlp.v1", features=list(driver.FIELDS), layers=layers
    )


def test_mirrored_courts_flip_movement_only():
    left, right = state(), state(True)
    assert driver.features(left) == pytest.approx(driver.features(right))
    policy = driver.load_model(model())
    assert driver.predict(policy, left) == (1, 1)
    assert driver.predict(policy, right) == (-1, 1)
    for fn in (matches.teacher, matches.simple):
        move, jump = fn(left)
        assert move and fn(right) == (-move, jump)
    right["raw"][18] = 0
    assert driver.features(right)[9:11] == (1, 0)
    right["raw"][19] = 1
    assert driver.features(right)[9:11] == (0, 0)


def test_features_exclude_identity_time_score_opponent_and_outcome():
    s = state()
    x = driver.features(s)
    assert len(x) == len(driver.FIELDS) == len(set(driver.FIELDS))
    assert x[6] == pytest.approx(2.45 / 13) and x[16] == 1
    s.update(opponent="other", seed=99, tick=600, score=9, rival=10, won=True)
    s["raw"][0] = 600
    s["raw"][5:9] = [603, 210, 4.5, -8]
    s["raw"][13:15] = [9, 10]
    s["raw"][17] = 2
    s["raw"][20:] = [0, 4.75, 2, 1]
    assert driver.features(s) == x


@pytest.mark.parametrize("bad", [float("inf"), float("nan"), 101])
def test_model_requires_bounded_finite_parameters_and_exact_schema(bad):
    student = model()
    student["layers"][0][0][0] = bad
    with pytest.raises(ValueError):
        driver.load_model(student)
    with pytest.raises(ValueError):
        driver.load_model(dict(model(), features=["opponent"]))
    with pytest.raises(ValueError):
        driver.load_model(dict(model(), layers=model()["layers"][:-1]))


def test_reject_invalid_training_data_before_training():
    sample = list(driver.features(state()))
    for rows in (
        [],
        [sample],
        [[np.nan, *sample[1:], 1, 0]],
        *(
            [[*sample, m, j]]
            for m, j in ((-1, 0), (3, 0), (0.5, 0), (2, -1), (0, 2), (1, 0.5))
        ),
    ):
        with pytest.raises(ValueError):
            learn.fit(rows)


@pytest.mark.parametrize("player", [0, 1])
def test_one_corrected_lesson_includes_winning_action_and_closes(monkeypatch, player):
    closed = []

    class Sim:
        def __init__(self, **kw):
            self.state = state(bool(kw["player"]))

        def step(self, move, jump):
            assert (move, jump) == (0, 0)
            return dict(
                self.state, done=True, tick=1, score=3, rival=0, won=True, timeout=False
            )

        def close(self):
            closed.append(True)

    monkeypatch.setattr(matches, "Session", Sim)
    config = dict(matches.LESSONS[0], player=player)
    rows = []
    result = matches.match(config, lambda s: (0, 0), examples=rows)
    assert result["won"] and result["ticks"] == 1 and len(rows) == 1
    assert rows[0][:-2] == pytest.approx(driver.features(state()))
    assert rows[0][-2:] == (2, 1)
    with pytest.raises(ZeroDivisionError):
        matches.match(config, lambda s: 1 / 0)
    assert closed == [True, True]


@pytest.mark.parametrize("winner,expected", [(-1, (False, True)), (1, (True, False))])
def test_last_tick_win_precedes_timeout_and_input_stops(monkeypatch, winner, expected):
    raw = state(True)["raw"]
    raw[0] = driver.MAX_TICKS
    raw[13:15] = [1, 2 if winner == -1 else 3]
    raw[20] = winner
    process = SimpleNamespace(
        stdin=io.BytesIO(), stdout=io.BytesIO((" ".join(map(str, raw)) + "\n").encode())
    )
    monkeypatch.setattr(driver.select, "select", lambda readers, *_: (readers, [], []))
    session = driver.Session.__new__(driver.Session)
    session.__dict__.update(
        player=1,
        points=3,
        process=process,
        opponent="fixture",
        limit=13500,
        tick=13499,
        state=state(True),
    )
    s = session.step(-1, 1)
    assert process.stdin.getvalue() == b"5\n"
    assert s["done"] and (s["won"], s["timeout"]) == expected
    assert (s["score"], s["rival"]) == (raw[14], raw[13])
    with pytest.raises(ValueError):
        session.step(0, 0)


def result(start, win=True):
    points = start.get("points", 3)
    return dict(
        **start,
        score=points if win else 1,
        rival=1 if win else points,
        ticks=750,
        won=win,
        timeout=False,
    )


def scores():
    return {
        name: [result(start, i % period == 0) for i, start in enumerate(matches.FINAL)]
        for name, period in (
            ("student", 2),
            ("untrained", 4),
            ("simple", 3),
            ("teacher", 1),
        )
    }


def test_paired_ablation_margin_and_each_opponent_required():
    table = scores()
    assert stages.passed(table)  # 24 vs 12
    table["untrained"][1] = result(matches.FINAL[1])
    assert not stages.passed(table)
    table = scores()
    table["student"][0] = result(matches.FINAL[0], False)
    table["untrained"][0] = result(matches.FINAL[0], False)
    assert not stages.passed(table)  # 23 vs 11
    table["student"] = [result(s, s["opponent"] == "com_11") for s in matches.FINAL]
    assert not stages.passed(table)
    table.pop("untrained")
    with pytest.raises(ValueError):
        stages.passed(table)


def test_scoring_enforces_deuce_fixture_and_duration():
    start = matches.LESSONS[0]
    row = result(start)
    assert stages.wins([dict(row, score=5, rival=3)], [start]) == 1
    tied = dict(row, score=3, rival=2, ticks=13500, won=False, timeout=True)
    assert stages.wins([tied], [start]) == 0
    for invalid in [
        dict(row, score=True),
        dict(row, ticks=0),
        dict(row, score=4, rival=1),
        dict(row, points=15),
        dict(row, seed=99),
        dict(row, ticks=13501),
        dict(tied, won=True),
        dict(tied, ticks=13499),
        dict(tied, timeout=False),
    ]:
        with pytest.raises(ValueError):
            stages.wins([invalid], [start])
    show = matches.EXHIBITION
    assert stages.wins([dict(result(show), ticks=67500)], [show]) == 1
    with pytest.raises(ValueError):
        stages.wins([dict(result(show), ticks=67501)], [show])


@pytest.fixture
def factory(tmp_path, monkeypatch):
    monkeypatch.setattr(stages, "BOOK", tmp_path / "review.json")
    monkeypatch.setattr(stages, "PINS", {})
    engine = tmp_path / "dummy"
    engine.write_bytes(b"fixture")
    monkeypatch.setattr(pilot, "engine", lambda: engine)
    f = stages.VolleyFactory(pilot, tmp_path, tmp_path / "app")
    f.run("register")
    cli.save(f.work / "validation.json", dict(source=f.source(), verdict="PASS"))
    return f


def train(factory, monkeypatch, count):
    calls = []

    def rollout(config, policy, examples=None):
        if examples is not None:
            assert config in matches.LESSONS and policy is matches.teacher
            examples.append((*driver.features(state()), 2, 1))
            return dict(result(config), ticks=1)
        assert config in matches.DEVELOPMENT and policy(state()) == (1, 1)
        calls.append(config)
        return result(config, len(calls) <= count)

    def fit(rows):
        assert rows.shape == (len(matches.LESSONS), len(driver.FIELDS) + 2)
        return model(True), model()

    monkeypatch.setattr(stages, "match", rollout)
    monkeypatch.setattr(stages, "fit", fit)
    factory.teach()
    return factory.train()


@pytest.mark.parametrize("count", [7, 8])
def test_development_gate_and_random_parameters_are_frozen(factory, monkeypatch, count):
    verdict = train(factory, monkeypatch, count)
    if count == 7:
        assert verdict["verdict"] == "FAIL"
        with pytest.raises(ValueError):
            factory.frozen()
    else:
        assert (
            verdict["verdict"] == "PASS"
            and factory.frozen()["weights_sha256"] == verdict["weights_sha256"]
        )
        (factory.work / "untrained.json").write_bytes(b"{}")
        with pytest.raises(ValueError):
            factory.frozen()


def archive(factory, monkeypatch):
    train(factory, monkeypatch, 8)
    monkeypatch.setattr(stages, "match", lambda *_: pytest.fail("replayed a match"))
    report = dict(
        schema="factory-score.v1",
        game=pilot.ID,
        verdict="PASS",
        trials=48,
        weights_sha256=factory.frozen()["weights_sha256"],
        freeze_sha256=cli.sha(factory.pins),
        scores=scores(),
        exhibition=result(matches.EXHIBITION, False),
    )
    cli.save(factory.result, report)
    cli.save(
        stages.BOOK,
        dict(
            freeze_sha256=cli.sha(factory.pins), report_sha256=cli.sha(factory.result)
        ),
    )
    return report


def test_cli_benchmark_reads_archive_and_cannot_replay(factory, monkeypatch, capsys):
    report = archive(factory, monkeypatch)
    monkeypatch.setattr(
        sys,
        "argv",
        ["factory", "benchmark", pilot.ID, "--work", str(factory.work.parent)],
    )
    assert cli.main() == 0
    assert json.loads(capsys.readouterr().out) == report
    with pytest.raises(ValueError):
        factory.evaluate_once()
    factory.result.write_bytes(cli.encode(dict(report, verdict="FAIL")))
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 1


def test_archive_rechecks_results_even_after_rehashing(factory, monkeypatch):
    report = archive(factory, monkeypatch)
    report["scores"]["student"].pop()
    factory.result.write_bytes(cli.encode(report))
    book = dict(cli.require(stages.BOOK), report_sha256=cli.sha(factory.result))
    stages.BOOK.write_bytes(cli.encode(book))
    with pytest.raises(ValueError):
        factory.benchmark()


def test_interrupted_evaluation_cannot_restart(factory, monkeypatch):
    train(factory, monkeypatch, 8)
    cli.save(stages.BOOK, dict(freeze_sha256=cli.sha(factory.pins)))
    (factory.work / "started").write_text("interrupted")
    with pytest.raises((ValueError, FileExistsError)):
        factory.evaluate_once()


def test_play_remaps_arbitrary_seeds_to_practice_only(monkeypatch, tmp_path):
    commands = []

    def launch(args, **kw):
        assert kw["cwd"] == tmp_path
        commands.append(args)
        return SimpleNamespace(stdin=io.BytesIO(), stdout=io.BytesIO(), poll=lambda: 0)

    monkeypatch.setattr(driver, "checked_engine", lambda: tmp_path / "blobby-play")
    monkeypatch.setattr(driver.subprocess, "Popen", launch)
    monkeypatch.setattr(driver.Session, "_read", lambda _: state())
    for seed in (-7, 16, 17, 18, 19, 99, 100, 1201, 4001):
        session = driver.Session(seed)
        session.close()
        args = commands[-1]
        assert args[1] in driver.PRACTICE and 17 <= int(args[3]) <= 99
        if 17 <= seed <= 99:
            assert int(args[3]) == seed
    assert {args[1] for args in commands} == set(driver.PRACTICE)


def test_tampered_weights_block_export_even_with_valid_report(factory, monkeypatch):
    archive(factory, monkeypatch)
    student = factory.work / "student.json"
    monkeypatch.setitem(
        stages.PINS, pilot.ID, (cli.sha(student), cli.sha(factory.result))
    )
    assert factory.reviewed()[0] == model()
    student.write_bytes(cli.encode(model(True)))
    with pytest.raises(ValueError):
        factory.export()
    assert not factory.preview.exists()


def test_replay_includes_last_tick_without_adding_a_frame():
    from devtools.blobby_volley.capture import sampled_ticks

    # 401 steps plus tick zero. The decisive point is scored at tick 401.
    ticks = list(sampled_ticks(0, 402))
    assert len(ticks) == 161
    assert ticks[0] == 0 and ticks[-1] == 401
    assert all(1 <= b - a <= 4 for a, b in zip(ticks, ticks[1:]))
    assert list(sampled_ticks(73, 74)) == [73]
    assert len(list(sampled_ticks(550, 625))) == 30
