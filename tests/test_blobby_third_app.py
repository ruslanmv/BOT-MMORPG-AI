"""V3 score gates and private Play with synthetic evidence and an in-memory session."""

import json
import sys
import time

import pytest

from bot_mmorpg.plugins.gameplay import (
    factory_preview,
    packages,
    volley_driver,
    volley_render,
    volley_return,
    volley_second,
    volley_third,
)
from bot_mmorpg.plugins.gameplay.games.blobby_volley import VolleyAdapter
from bot_mmorpg.plugins.gameplay.play import PlayError, PlayManager
from devtools.blobby_volley import app_check, capture, matches, returns, stages, third
from devtools.game_factory import cli


def result(start, won):
    target = start.get("points", 3)
    return dict(
        **start,
        won=won,
        score=target if won else 1,
        rival=1 if won else target,
        ticks=750,
        timeout=False,
    )


def checks(development=8, total=22, receiving=5):
    remaining = {True: receiving, False: total - receiving}
    diagnostic = []
    for c in returns.DIAGNOSTIC:
        group = c["player"] != c["server"] and c["delay"] in (17, 8)
        diagnostic.append(result(c, remaining[group] > 0))
        remaining[group] -= 1
    return dict(
        check=[result(c, i < development) for i, c in enumerate(matches.DEVELOPMENT)],
        diagnostic=diagnostic,
    )


def test_v3_requires_improvement_on_both_practice_counts(tmp_path):
    f = stages.VolleyFactory(third, tmp_path, tmp_path)
    assert f.book.name == "review-v3.json" and third.ID == "blobby_volley_v3"
    assert f.matches is returns and f.driver is volley_return and f.fit is returns.fit
    assert returns.DIAGNOSTIC == matches.paired(
        volley_driver.PRACTICE, (24, 17, 8), (341,)
    )
    assert f.qualified(checks())
    assert not f.qualified(checks(development=7))
    assert not f.qualified(checks(total=21))
    assert not f.qualified(checks(receiving=4))
    changed = checks()
    changed["diagnostic"][0]["seed"] = 342
    with pytest.raises(ValueError):
        f.qualified(changed)


def test_native_session_selection_is_local_and_unambiguous():
    assert VolleyAdapter().driver is volley_driver
    assert VolleyAdapter(attack=True).driver is volley_second
    assert VolleyAdapter(challenge=third.ID).driver is volley_third
    with pytest.raises(ValueError):
        VolleyAdapter(challenge=third.ID, attack=True)
    with pytest.raises(ValueError):
        VolleyAdapter(challenge="unrecognized")


@pytest.fixture
def archive(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Attempted to start a native match")

    monkeypatch.setattr(returns, "match", forbidden)
    monkeypatch.setattr(third, "match", forbidden)
    monkeypatch.setattr(volley_third, "Session", forbidden)
    monkeypatch.setattr(stages, "BOOK", tmp_path / "review.json")
    monkeypatch.setattr(capture, "BOOK", stages.BOOK)
    monkeypatch.delitem(factory_preview.PINS, third.ID, raising=False)
    engine = tmp_path / "engine"
    engine.write_bytes(b"fixture")
    monkeypatch.setattr(third, "engine", lambda: engine)
    monkeypatch.setattr(volley_third, "checked_engine", lambda: engine)
    monkeypatch.setattr(volley_render, "ready", lambda: None)
    f = stages.VolleyFactory(third, tmp_path, tmp_path)
    f.run("register")
    student = f.work / "student.json"
    cli.save(student, dict(schema=volley_return.SCHEMA, move=-1))
    monkeypatch.setattr(volley_return, "load_model", lambda data: data["move"])
    monkeypatch.setattr(volley_return, "predict", lambda move, state: (move, 1))
    pin = dict(**f.source(), **checks(), game=third.ID, weights_sha256=cli.sha(student))
    cli.save(f.pins, pin)
    scores = {
        key: [result(c, i % period == 0) for i, c in enumerate(returns.FINAL)]
        for key, period in dict(teacher=1, simple=3, student=2, untrained=4).items()
    }
    cli.save(
        f.result,
        dict(
            schema="factory-score.v1",
            game=third.ID,
            verdict="PASS",
            weights_sha256=cli.sha(student),
            freeze_sha256=cli.sha(f.pins),
            trials=48,
            scores=scores,
            exhibition=result(returns.EXHIBITION, False),
        ),
    )
    cli.save(
        f.book, dict(freeze_sha256=cli.sha(f.pins), report_sha256=cli.sha(f.result))
    )
    return f


def test_v3_benchmark_uses_only_its_reviewed_archive(archive, monkeypatch, capsys):
    f = archive
    monkeypatch.setattr(
        sys, "argv", ["factory", "benchmark", third.ID, "--work", str(f.work.parent)]
    )
    assert cli.main() == 0
    assert json.loads(capsys.readouterr().out) == cli.require(f.result)
    with pytest.raises(ValueError, match="Unreviewed student"):
        f.export()
    f.book.write_bytes(cli.encode(dict(cli.require(f.book), extra=True)))
    with pytest.raises(ValueError, match="archived score"):
        f.benchmark()
    (f.work / "student.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="original frozen student"):
        capture.capture(f.work, {}, f.work / "bad.mp4")


@pytest.fixture
def preview(archive, monkeypatch):
    f = archive
    monkeypatch.setitem(
        factory_preview.PINS,
        third.ID,
        (cli.sha(f.work / "student.json"), cli.sha(f.result)),
    )
    f.export()
    return f


@pytest.mark.parametrize(
    "change", [dict(game="blobby_volley_v2"), dict(verdict="FAIL")]
)
def test_other_students_and_failed_reports_stay_out_of_play(
    preview, monkeypatch, change
):
    folder = preview.preview
    report = folder / "report.json"
    report.write_bytes(cli.encode({**cli.require(report), **change}))
    monkeypatch.setitem(
        factory_preview.PINS,
        third.ID,
        (cli.sha(folder / "student.json"), cli.sha(report)),
    )
    manager = PlayManager(preview.app)
    assert not packages.register_installed(manager, preview.app)
    with pytest.raises(PlayError):
        manager.start(app_check.POLICY_V3)


def test_v3_authenticated_practice_and_cancel(preview, monkeypatch):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    image = pytest.importorskip("PIL.Image")
    sessions = []

    class Practice:
        def __init__(self, seed, *, cancel):
            assert not cancel()
            self.seed = seed
            self.closed = False
            self.state = dict(
                tick=0,
                done=False,
                won=False,
                timeout=False,
                score=0,
                rival=0,
                side="left",
                opponent={17: "axji-0-2", 18: "reduced"}[seed],
            )
            sessions.append(self)

        def step(self, move, jump):
            assert (move, jump) == (-1, 1)
            tick = self.state["tick"] + 1
            self.state.update(
                tick=tick, done=tick == 60 and self.seed == 17, rival=tick // 20
            )
            return self.state

        def close(self):
            self.closed = True

    monkeypatch.setattr(volley_third, "Session", Practice)
    monkeypatch.setattr(
        volley_driver,
        "render",
        lambda s: image.new("RGB", (20, 15), (10, s["tick"] % 256, 200)),
    )
    outcome = preview.run("verify-play")
    assert outcome["policy_id"] == app_check.POLICY_V3 and outcome["live_motion"]
    assert outcome["practice"]["outcome"] == "AI lost 0–3 vs axji-0-2"
    assert outcome["stop"] == "stopped" and all(s.closed for s in sessions)
    assert [s.seed for s in sessions] == [17, 18]
    assert not preview.run("prepare-video")["publish"]


@pytest.mark.parametrize("change", ["student.json", "report.json", "engine", "art"])
def test_v3_rechecks_files_before_start(preview, change, monkeypatch):
    manager = PlayManager(preview.app)
    (row,) = packages.register_installed(manager, preview.app)
    assert row["policy_id"] == app_check.POLICY_V3 and row["origin"] == "factory"
    with pytest.raises(PlayError):
        manager.start(app_check.POLICY_V3, online=True)
    with pytest.raises(PlayError):
        manager.start(app_check.POLICY_V2)

    def unavailable():
        raise ValueError("Changed file")

    if change == "engine":
        monkeypatch.setattr(volley_third, "checked_engine", unavailable)
    elif change == "art":
        monkeypatch.setattr(volley_render, "ready", unavailable)
    else:
        (preview.preview / change).write_bytes(b"{}")
    assert not packages.register_installed(manager, preview.app)
    manager.start(app_check.POLICY_V3, seed=17)
    deadline = time.monotonic() + 5
    while manager.status()["state"] == "starting" and time.monotonic() < deadline:
        time.sleep(0.01)
    assert manager.status()["state"] == "error"
