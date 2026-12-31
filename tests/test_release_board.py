import csv

from devtools.video_handoff.board import COLUMNS, board, plans
from devtools.video_handoff.release_filter import _screen


def test_task_does_not_inherit_public_evidence(tmp_path):
    p = tmp_path / "plan.csv"
    with p.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        writer.writerow(["1", "Crafter", "<script>alert(1)</script>", "General checks"])
        writer.writerow(["2", "Crafter II", "Collect wood", "General checks"])
    r = _screen("Crafter")
    r.update(studio_ready=["other-player"], category="distribution_eligible")
    tasks = list(plans(p, [r]))
    assert [t["category"] for t in tasks] == ["distribution_eligible", "unknown"]
    text = board([r], tasks)
    assert "<script>alert(1)" not in text and "&lt;script&gt;" in text
    assert text.count("other-player") == 1
    assert "youtube_upload" not in tasks[0]


def test_empty_report_has_no_approvals():
    text = board([])
    assert "Upload passed <b>0</b>" in text
    assert 'value="tasks"' not in text
