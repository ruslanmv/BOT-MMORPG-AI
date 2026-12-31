"""A student-only export must be bound to the exact reviewed weights and evidence."""

import json

import pytest

from devtools.play import neural_release as export
from devtools.play import neural_students as run
from bot_mmorpg.plugins.gameplay import neural_preview as preview
from bot_mmorpg.plugins.gameplay import neural_ranker


def candidate(folder, monkeypatch):
    game = "minigrid"
    source = folder / "evidence"
    source.mkdir()
    actions, features = export.neural_player.specs(game)
    zeros = [0.0] * neural_ranker.WIDTH
    net = dict(
        schema=neural_ranker.SCHEMA,
        features=features,
        actions=actions,
        hidden=[zeros] * len(features),
        bias=zeros,
        output=zeros,
    )
    run.write_once(
        source / "student.json", dict(schema="neural-player.v1", game=game, network=net)
    )
    weights = run.sha(source / "student.json")
    run.write_once(source / "training.json", {})
    stamp = dict(
        weights_sha256=weights,
        sources={},
        plan_sha256=run.sha(run.PLAN),
        training_sha256=run.sha(source / "training.json"),
    )
    run.write_once(source / "freeze.json", stamp)
    monkeypatch.setattr(run, "PIN", folder / "pinned.json")
    run.write_once(run.PIN, {game: stamp})
    rows = {}
    with (source / "trials.jsonl").open("x") as f:
        for group, seeds in run.CHECK[game].items():
            rows[group] = []
            for seed in seeds:
                row = {
                    role: dict(seed=seed, success=role != "random", steps=4)
                    for role in ("teacher", "student", "random")
                }
                rows[group].append(row)
                f.write(json.dumps(dict(group=group, results=row)) + "\n")
    report = run.summarize(game, rows, True)
    report.update(
        game=game,
        weights_sha256=weights,
        trials_sha256=run.sha(source / "trials.jsonl"),
    )
    run.write_once(source / "report.json", report)
    monkeypatch.setattr(
        preview, "PINS", {game: (weights, run.sha(source / "report.json"))}
    )
    return source


def test_selective_export_and_reverify(tmp_path, monkeypatch):
    source = candidate(tmp_path, monkeypatch)
    (source / "teacher.py").write_text("raise AssertionError()")
    dest = export.stage("minigrid", source, tmp_path / "app")
    assert set(p.name for p in dest.iterdir()) == {"student.json", "report.json"}
    assert export.stage("minigrid", source, tmp_path / "app") == dest
    (dest / "bot.zip").write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="may ship"):
        export.check_export("minigrid", dest)


@pytest.mark.parametrize(
    "name", ["student.json", "trials.jsonl", "training.json", "report.json"]
)
def test_swapped_artifacts_fail_before_install(tmp_path, monkeypatch, name):
    source = candidate(tmp_path, monkeypatch)
    with (source / name).open("a") as f:
        f.write(" ")
    with pytest.raises(ValueError):
        export.stage("minigrid", source, tmp_path / "app")
    assert not (tmp_path / "app").exists()


def test_fake_evidence_cannot_turn_linear_into_neural(tmp_path, monkeypatch):
    source = candidate(tmp_path, monkeypatch)
    (source / "student.json").write_text(
        json.dumps({"schema": "action-ranker.v1", "weights": [1.0]})
    )
    h = run.sha(source / "student.json")
    report = run.read(source / "report.json")
    report["weights_sha256"] = h
    (source / "report.json").write_text(json.dumps(report))
    preview.PINS["minigrid"] = (h, run.sha(source / "report.json"))
    with pytest.raises(ValueError, match="invalid neural player"):
        export.verify("minigrid", source)


def test_private_storage_preserves_neighbors_and_skips_scripts(tmp_path, monkeypatch):
    from devtools.play import neural_hub as hub

    source = candidate(tmp_path, monkeypatch)
    h = run.sha(source / "student.json")
    (source / "training.json").write_text(
        json.dumps(dict(game="minigrid", weights_sha256=h))
    )
    (source / "teacher.py").write_text("raise AssertionError()")
    repo = tmp_path / "backup"
    repo.mkdir()
    run.write_once(
        repo / "index.json",
        dict(schema="model-backups.v1", models={"other": {"preserve": True}}),
    )

    def fake_git(repo, *args):
        return {"rev-parse": "remote", "remote": hub.STORE, "status": ""}[args[0]]

    monkeypatch.setattr(hub, "git", fake_git)
    monkeypatch.setattr(hub, "private_head", lambda: "stale")
    with pytest.raises(ValueError):
        hub.prepare("minigrid", source, repo)
    assert not (repo / "models").exists()
    monkeypatch.setattr(hub, "private_head", lambda: "remote")
    key = hub.prepare("minigrid", source, repo)
    assert key == h[:16]
    assert hub.prepare("minigrid", source, repo) == key
    index = run.read(repo / "index.json")["models"]
    assert index["other"] == {"preserve": True}
    assert index[key]["sha256"] == h
    assert "teacher.py" not in index[key]["files"]
    (source / "report.json").write_text("{}")
    with pytest.raises(ValueError, match="replace"):
        hub.prepare("minigrid", source, repo)


def test_pinned_download_fetches_only_data_and_checks_both_files(tmp_path, monkeypatch):
    import sys
    from types import SimpleNamespace
    from devtools.play import neural_hub as hub

    source = candidate(tmp_path, monkeypatch)
    monkeypatch.setattr(hub, "private_head", lambda: "1" * 40)
    seen = []

    def download(dataset, file, repo_type, revision):
        assert (
            dataset == hub.DATASET and repo_type == "dataset" and revision == "a" * 40
        )
        assert file.startswith("models/" + preview.PINS["minigrid"][0][:16] + "/")
        seen.append(file.rsplit("/", 1)[1])
        return source / seen[-1]

    monkeypatch.setitem(
        sys.modules, "huggingface_hub", SimpleNamespace(hf_hub_download=download)
    )
    with pytest.raises(ValueError):
        hub.fetch("minigrid", "main", tmp_path / "app")
    assert not seen
    out = hub.fetch("minigrid", "a" * 40, tmp_path / "app")
    assert set(seen) == set(export.FILES)
    assert export.check_export("minigrid", out) == preview.PINS["minigrid"][0]
    (source / "student.json").write_text("{}")
    with pytest.raises(ValueError):
        hub.fetch("minigrid", "a" * 40, tmp_path / "second")
    assert not (tmp_path / "second" / preview.FOLDER / "minigrid").exists()
