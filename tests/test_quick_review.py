"""Only generated frames and private temporary trees. No live sessions."""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
TOOLS = Path(__file__).resolve().parents[1] / "devtools"
sys.path[:0] = [
    str(TOOLS / name) for name in ("meeting_review", "outdoor_map", "enemy_eyes")
]
import quick_review as qr  # noqa: E402
import prompts  # noqa: E402
import healthbar  # noqa: E402


@pytest.fixture
def root(tmp_path):
    p = tmp_path / ".dev-data" / "game_sessions"
    p.mkdir(parents=True)
    return p


def image(root, i, task="panels", yes=True, run="01"):
    d = root / ("explore-" + run) / ("prompts" if task == "panels" else "pictures")
    d.mkdir(exist_ok=True, parents=True)
    path = d / f"{i:05d}.png"
    im = np.full((48, 320, 3) if task == "panels" else (360, 640, 3), 40, np.uint8)
    if task == "panels":
        cv2.circle(im, (66, 24), 10, (40, 40, 220) if yes else (230, 230, 230), -1)
    elif yes:
        im[153:156, 200:245] = (0, 0, 255)
    im[0, 0] = i
    assert cv2.imwrite(str(path), im)
    return path


def submit(c, kind):
    c.answer({"label": [kind], "id": [c.pending[0]]}, "pc")


def test_only_independent_numbered_files_blind_round_robin_and_resume(root):
    first = image(root, 1)
    image(root, 2)
    image(root, 3, run="02")
    image(root, 4, task="bars")
    for p in ["find_0001", "sheet_01", "12345"]:
        (first.parent / (p + ".png")).write_bytes(first.read_bytes())
    (first.parent / "00005.png").write_bytes(b"not a png")
    c = qr.Cards(root, "panels")
    assert c.status()["skipped"] == {"non_sample": 2, "unreadable": 1, "duplicate": 1}
    assert [p.stem for p in c.files.values()] == ["00001", "00003", "00002"]
    uid = c.pending[0]
    assert c.picture(uid, "")[0] == first.read_bytes()
    assert c.picture("../secret", "") is None
    page = c.render("test", "")
    assert "Loose item" in page and "explore-01" not in page and "00001.png" not in page
    assert not c.log.exists()
    submit(c, "unsure")
    assert c.picture(uid, "") is None
    with pytest.raises(ValueError):
        c.answer({"label": ["other"], "id": [uid]}, "pc")
    with pytest.raises(ValueError):
        submit(c, "assume_other")
    c = qr.Cards(root, "panels")
    assert c.status()["left"] == 2 and c.status()["still_needed"]["other"] == 30
    assert c.undo() == uid and c.pending[0] == uid
    submit(c, "chest")
    assert c.status()["answers"] == {"chest": 1}
    assert c.status()["still_needed"]["item"] == 20
    with pytest.raises(ValueError, match="More labelled"):
        c.score(root)


def test_refuse_changed_evidence_private_paths_and_stale_tabs(root):
    with pytest.raises(ValueError, match="private"):
        qr.Cards(root.parent.parent, "panels")
    f = image(root, 1)
    c = qr.Cards(root, "panels")
    stale = qr.Cards(root, "panels")
    submit(c, "item")
    with pytest.raises(ValueError, match="another session"):
        submit(stale, "other")
    f.write_bytes(b"broken")
    with pytest.raises(ValueError, match="evidence"):
        qr.Cards(root, "panels")


@pytest.mark.parametrize("task", ["panels", "bars"])
def test_score_matches_folder_checker_and_preserves_existing_approvals(
    root, task, monkeypatch
):
    positive, negative = qr.GOALS[task].keys()
    cut = qr.GOALS[task][positive]
    total = sum(qr.GOALS[task].values())
    for i in range(total + 1):
        image(root, i, task, yes=i < cut)
    kinds = root / "prompt_kinds"
    kinds.mkdir()
    assert cv2.imwrite(str(kinds / "never_test.png"), np.eye(10, dtype=np.uint8) * 255)
    guard = kinds / "checked.json"
    guard.write_text("unchanged")
    c = qr.Cards(root, task)
    for i in range(total):
        submit(c, positive if i < cut else negative)
    submit(c, "unsure")
    result = c.score(kinds)
    assert guard.read_text() == "unchanged"
    assert not list(root.rglob("bars_checked.json"))
    out = root.parent / "export"
    monkeypatch.setattr(
        qr.shutil, "disk_usage", lambda _: SimpleNamespace(free=14 * 10**9)
    )
    with pytest.raises(ValueError, match="15 GB"):
        c.export(out)
    assert not out.exists()
    monkeypatch.setattr(
        qr.shutil, "disk_usage", lambda _: SimpleNamespace(free=30 * 10**9)
    )
    c.export(out)
    with pytest.raises(ValueError, match="new export"):
        c.export(out)
    assert len(list(out.rglob("*.png"))) == total
    if task == "panels":
        assert not result.pop("item_guide_100")
        assert result.pop("item_no_errors")
        assert result.pop("chests_mistaken_for_items") == 0
        assert result == prompts.check(
            prompts.detect.load_kinds(kinds), out / "other", out / "chest", out / "item"
        )
        assert result["item"]["pass"] and not result["chest"]["pass"]
    else:
        assert result == healthbar.check(out / "bar", out / "no-bar")
        assert result["pass"] and result["found"] == 50 and result["wrong"] == 0


def test_false_acceptance_and_tampered_log_fail_closed(root):
    for i in range(50):
        image(root, i, yes=i <= 20)
    kinds = root / "prompt_kinds"
    kinds.mkdir()
    assert cv2.imwrite(str(kinds / "never_test.png"), np.eye(10, dtype=np.uint8) * 255)
    c = qr.Cards(root, "panels")
    for i in range(50):
        submit(c, "item" if i < 20 else "other")
    result = c.score(kinds)
    assert result["others_pressed"] == 1
    assert not result["item"]["pass"] and not result["item_no_errors"]
    c.log.write_text(json.dumps(c.labels + c.labels[:1]))
    with pytest.raises(ValueError, match="Duplicate"):
        qr.Cards(root, "panels")
