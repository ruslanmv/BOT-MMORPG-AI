"""Model backups (devtools/backup_models.py): every trained weights file is found once, environments are skipped."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "devtools"))

import backup_models as b  # noqa: E402


def test_find_models_finds_weights_with_manifests_and_skips_environments(tmp_path):
    def put(rel, size=2048):
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * size)
        return p

    put(".dev-data/sims/autoteach-stk/premium/runs/job_1/bundle/model.pth")
    (
        tmp_path
        / ".dev-data/sims/autoteach-stk/premium/runs/job_1/bundle/student_manifest.json"
    ).write_text("{}")
    put(".dev-data/sims/runs/mdp/pilot-r0/model.pth")
    put(
        ".dev-data/sims/venv-metadrive/lib/site-packages/torch/x.pth"
    )  # an environment: skipped
    put(".dev-data/games/flare/venv/y.pt")  # an environment: skipped
    put(".dev-data/sims/autoteach-tiny/model.pth", size=10)  # too small to be a model
    found = {m["rel"]: m for m in b.find_models((".dev-data",), tmp_path)}
    assert set(found) == {".dev-data/sims/autoteach-stk/premium/runs/job_1/bundle/model.pth",
                          ".dev-data/sims/runs/mdp/pilot-r0/model.pth"}  # fmt: skip
    stk = found[".dev-data/sims/autoteach-stk/premium/runs/job_1/bundle/model.pth"]
    assert stk["game"] == "autoteach-stk" and [m.name for m in stk["manifests"]] == [
        "student_manifest.json"
    ]
    assert found[".dev-data/sims/runs/mdp/pilot-r0/model.pth"]["game"] == "runs/mdp"
    assert b.DATASET.endswith(
        "-backups"
    )  # private backups, never the public model repos


def test_extra_root_outside_the_repository(tmp_path):
    import backup_models as bm

    repo, extra = tmp_path / "repo", tmp_path / "botmmo-models"
    (extra / "sc2-commander" / "v0-gpu").mkdir(parents=True)
    (extra / "sc2-commander" / "v0-gpu" / "model.pth").write_bytes(b"x" * 2048)
    (repo / ".dev-data").mkdir(parents=True)
    found = bm.find_models((".dev-data", str(extra)), base=repo)
    assert [m["rel"] for m in found] == [
        ".dev-data/extra/botmmo-models/sc2-commander/v0-gpu/model.pth"
    ]
    assert found[0]["game"] == "botmmo-models/sc2-commander"
