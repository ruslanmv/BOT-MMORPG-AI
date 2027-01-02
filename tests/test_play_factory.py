"""Factory regression tests. All trials, weights, logs and archives are synthetic."""

import hashlib
import json
import shutil
import stat
import zipfile
from dataclasses import replace

import pytest

from devtools.play import factory


@pytest.fixture
def recipe():
    return replace(
        factory.RECIPES["crafter"],
        seeds=range(11, 15),
        minimum=3,
        margin=1,
        steps=2,
    )


@pytest.fixture
def evidence():
    return {
        "metric": "success",
        "pass_rule": "3/4 and one clear of both baselines",
        "verdict": "PASS",
        "seeds": [11, 12, 13, 14],
        "results": {
            "hybrid": {"11": 1, "12": 1, "13": 1, "14": 0},
            "random": {"11": 0, "12": 0, "13": 0, "14": 0},
            "blind": {"11": 0, "12": 1, "13": 1, "14": 0},
        },
        "means": {"hybrid": 0.75, "random": 0, "blind": 0.5},
    }


def test_both_floor_and_margin_must_hold_against_best_controller(recipe, evidence):
    assert factory.scores(recipe, evidence) == {
        "worlds": 4,
        "wins": {"hybrid": 3, "random": 0, "blind": 2},
        "strongest_baseline": "blind",
    }
    for stricter in (replace(recipe, minimum=4), replace(recipe, margin=2)):
        with pytest.raises(ValueError, match="strongest baseline"):
            factory.scores(stricter, evidence)


@pytest.mark.parametrize(
    "change",
    [
        lambda ev: ev.update(verdict="FAIL"),
        lambda ev: ev["seeds"].reverse(),
        lambda ev: ev["results"].pop("blind"),
        lambda ev: ev["results"]["random"].pop("14"),
        lambda ev: ev["results"]["blind"].update({"12": True}),
        lambda ev: ev["results"]["hybrid"].update({"11": 0.5}),
        lambda ev: ev["means"].update(blind=0.25),
    ],
)
def test_reject_incomplete_or_inconsistent_paired_scores(recipe, evidence, change):
    change(evidence)
    with pytest.raises(ValueError):
        factory.scores(recipe, evidence)


def replay(seed, success):
    return [
        {
            "schema": "play-events.v1",
            "kind": "decision",
            "step": 0,
            "action": {"move": 0},
        },
        {
            "schema": "play-events.v1",
            "kind": "result",
            "player": "hybrid",
            "seed": seed,
            "steps": 1,
            "success": bool(success),
            "dead": not success,
        },
    ]


def write_log(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


@pytest.mark.parametrize(
    "change",
    [
        lambda rows: rows.pop(0),
        lambda rows: rows[0].update(schema="unknown"),
        lambda rows: rows[0].update(step=1),
        lambda rows: rows[0].update(action={}),
        lambda rows: rows[-1].update(seed=12),
        lambda rows: rows[-1].update(player="blind"),
        lambda rows: rows[-1].update(steps=2),
        lambda rows: rows[-1].update(success=False),
        lambda rows: rows[-1].update(dead=True),
    ],
)
def test_reject_invalid_or_mismatched_logs(tmp_path, recipe, change):
    path = tmp_path / "events.jsonl"
    rows = replay(11, True)
    change(rows)
    write_log(path, rows)
    with pytest.raises(ValueError, match="11"):
        factory.check_log(path, recipe, 11, 1)


def test_log_decision_budget_excludes_terminal_record(tmp_path, recipe):
    path = tmp_path / "events.jsonl"
    rows = replay(11, False)
    rows.insert(1, dict(rows[0], step=1))
    rows[-1]["steps"] = 2
    write_log(path, rows)
    factory.check_log(path, recipe, 11, 0)
    with pytest.raises(ValueError):
        factory.check_log(path, replace(recipe, steps=1), 11, 0)


@pytest.fixture
def package(tmp_path, recipe, evidence):
    source = tmp_path / "Crafter-player"
    logs = source / "play-events"
    logs.mkdir(parents=True)
    raw = json.dumps(
        {
            "schema": "crafter-tiles.v1",
            "classes": ["blocked", "open", "tree"],
            "coef": [[0] * 3 for _ in range(21)],
        }
    ).encode()
    (source / "model.pth").write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    player = {
        "schema": "play-package.v1",
        "kind": "runnable",
        "game_id": recipe.game,
        "controller": {"kind": "hybrid"},
        "safety": {"max_steps": recipe.steps, "offline_only": True},
        "evidence": evidence,
        "rerun": "descriptive only",
    }
    student = {
        "bundle_version": 1,
        "weights_file": "model.pth",
        "weights_format": "json",
        "weights_sha256": digest,
        "game_id": recipe.student_game,
        "architecture": recipe.architecture,
        "model_id": recipe.model_id,
    }
    files = []
    for name, manifest in (("student", student), ("play", player)):
        path = source / f"{name}_manifest.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        files.append(path)
    for seed in recipe.seeds:
        path = logs / f"play-events-{seed}.jsonl"
        write_log(path, replay(seed, evidence["results"]["hybrid"][str(seed)]))
        files.append(path)
    return replace(
        recipe, weights=digest, records=factory.records_digest(files)
    ), source


@pytest.mark.parametrize(
    "name",
    ["student_manifest.json", "play_manifest.json", "play-events/play-events-14.jsonl"],
)
def test_audit_binds_both_manifests_and_even_losing_replays(package, name):
    recipe, source = package
    assert factory.audit(recipe, source)["weights_sha256"] == recipe.weights
    # Preserve the JSON and its scores but alter the reviewed bytes.
    path = source / name
    path.write_bytes(b" " + path.read_bytes())
    with pytest.raises(ValueError, match="digest"):
        factory.audit(recipe, source)


@pytest.mark.parametrize(
    ("file", "mutation", "reason"),
    [
        ("student", {"architecture": "other"}, "identity"),
        ("student", {"model_id": "different"}, "identity"),
        ("student", {"weights_file": "../model.pth"}, "identity"),
        ("play", {"kind": "watch"}, "runnable"),
        ("play", {"controller": {"kind": "learned"}}, "controller"),
        ("play", {"safety": {"max_steps": 2, "offline_only": False}}, "safety"),
        ("play", {"safety": {"max_steps": 3, "offline_only": True}}, "safety"),
    ],
)
def test_audit_enforces_recipe_before_record_digest(package, file, mutation, reason):
    recipe, source = package
    path = source / f"{file}_manifest.json"
    manifest = factory.read(path)
    manifest.update(mutation)
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match=reason):
        factory.audit(recipe, source)


def test_miniworld_audit_supports_legacy_student_and_local_only(package):
    recipe, source = package
    mini = replace(
        factory.RECIPES["miniworld"],
        weights=recipe.weights,
        seeds=recipe.seeds,
        minimum=recipe.minimum,
        margin=recipe.margin,
    )
    student = source / "student_manifest.json"
    manifest = factory.read(student)
    manifest.update(
        game_id="custom", architecture=mini.architecture, model_id=mini.model_id
    )
    student.write_text(json.dumps(manifest), encoding="utf-8")
    play = source / "play_manifest.json"
    player = factory.read(play)
    player.update(
        game_id="miniworld", safety={"max_steps": mini.steps, "local_only": True}
    )
    for key in ("results", "means"):
        scores = player["evidence"][key]
        scores["forward"] = scores.pop("blind")
    play.write_text(json.dumps(player), encoding="utf-8")
    paths = [student, play, *(source / "play-events").glob("*.jsonl")]
    report = factory.audit(replace(mini, records=factory.records_digest(paths)), source)
    assert report["game"] == "miniworld" and report["strongest_baseline"] == "forward"


def test_frozen_weight_digest_is_checked_against_bytes(package):
    recipe, source = package
    (source / "model.pth").write_bytes(b"{}")
    with pytest.raises(ValueError, match="weights"):
        factory.audit(recipe, source)


def test_no_player_or_missing_video_rights_blocks_audit(package, monkeypatch, tmp_path):
    recipe, source = package
    with pytest.raises(ValueError, match="offline player"):
        factory.audit(replace(recipe, game="unknown"), source)
    rights = tmp_path / "devtools/next_games/rights.json"
    rights.parent.mkdir(parents=True)
    rights.write_text(
        json.dumps(
            {
                "Crafter": {
                    "category": "distribution_eligible",
                    "model_distribution": "allowed",
                    "youtube_clearance": "pending_review",
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(factory, "ROOT", tmp_path)
    with pytest.raises(ValueError, match="rights"):
        factory.audit(recipe, source)


@pytest.mark.parametrize(
    "issue", ["missing", "extra", "modified", "symlink", "traversal"]
)
def test_archive_is_compared_to_runtime_without_extraction(tmp_path, issue):
    folder = tmp_path / "player"
    folder.mkdir()
    (folder / "play.py").write_bytes(b"safe")
    archive = tmp_path / "player.zip"
    with zipfile.ZipFile(archive, "w") as z:
        if issue == "symlink":
            entry = zipfile.ZipInfo("player/play.py")
            entry.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(entry, b"safe")
        elif issue != "missing":
            z.writestr("player/play.py", b"diff" if issue == "modified" else b"safe")
        if issue in {"extra", "traversal"}:
            z.writestr("player/extra.py" if issue == "extra" else "../outside", b"")
    with pytest.raises(ValueError):
        factory.verify_zip(archive, folder)
    assert not (tmp_path.parent / "outside").exists()


def test_build_and_reuse_checked_archive_only(package, monkeypatch, tmp_path):
    from devtools.crafter import bundle

    recipe, source = package
    # Stub only the experiment reader. Exercise the real audit, JSON weight loader,
    # archive writer, ZIP comparison and output copying without running any game.
    monkeypatch.setattr(bundle, "build", shutil.copytree)
    out = tmp_path / "first"
    report = factory.build(recipe, source, out)
    player = out / "player.zip"
    assert report["player_sha256"] == hashlib.sha256(player.read_bytes()).hexdigest()
    assert factory.audit(recipe, out)["wins"] == report["wins"]
    assert factory.build(recipe, source, tmp_path / "reused", player) == report
    with pytest.raises(FileExistsError):
        factory.build(recipe, source, out)
    with zipfile.ZipFile(player, "a") as z:
        z.writestr("Crafter-player/unreviewed.py", b"")
    refused = tmp_path / "refused"
    with pytest.raises(ValueError, match="unexpected archive"):
        factory.build(recipe, source, refused, player)
    assert not refused.exists()
    with pytest.raises(ValueError, match="audit only"):
        factory.build(factory.RECIPES["miniworld"], source, refused)


def test_package_means_use_the_builders_four_decimal_precision(recipe, evidence):
    for name, results in evidence["results"].items():
        results.pop("14")
        evidence["means"][name] = round(sum(results.values()) / 3, 4)
    evidence["seeds"].pop()
    assert (
        factory.scores(replace(recipe, seeds=range(11, 14)), evidence)["wins"]["blind"]
        == 2
    )


def test_stage_requires_reviewed_archive_and_distinct_video(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from devtools.model_store import standalone

    demo = tmp_path / "demo"
    demo.mkdir()
    video = demo / "private-evidence.mp4"
    video.write_bytes(b"demo")
    events = demo / "events.json"
    events.write_text('{"seed":14501}')
    archive = tmp_path / "player.zip"
    archive.write_bytes(b"unreviewed")
    args = SimpleNamespace(
        game="crafter", demo=demo, player=archive, out=tmp_path / "out", root=tmp_path
    )
    with pytest.raises(ValueError, match="unreviewed"):
        standalone.stage(args)
    release = dict(
        player=factory.sha(archive),
        evidence=factory.sha(video),
        events=factory.sha(events),
        video_revision="8" * 40,
    )
    monkeypatch.setitem(standalone.RELEASES, "crafter", release)
    monkeypatch.setattr(standalone.subprocess, "check_output", lambda *a, **kw: b"32")
    with pytest.raises(ValueError, match="separate"):
        standalone.stage(args)
    assert not args.out.exists()
