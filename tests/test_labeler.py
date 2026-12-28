import importlib.util
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "labeler"))
import labeler as lb  # noqa: E402


def _task(tmp_path, ai=False):
    pics = tmp_path / "pics"
    pics.mkdir()
    for n in range(4):
        cv2.imwrite(str(pics / f"{n}.png"), np.full((20, 30, 3), n * 40, np.uint8))
    lb.new(
        tmp_path / "t",
        pics,
        "Open way?",
        ["o|Open|walks", "c|Closed|stops"],
        example=str(pics / "0.png"),
        example_label="o",
        ai_may_look=ai,
    )
    return tmp_path / "t"


def test_a_person_and_an_ai_label_apart_and_are_compared(tmp_path):
    t = _task(tmp_path)
    assert lb.show(t)["items"] == 3  # the example is not asked again
    i, item = lb.next_item(t, "human")
    lb.answer(t, item, "o", "human")
    lb.answer(t, item, "c", "ai:test")
    s = lb.show(t)
    assert (
        s["human"]["done"] == 1
        and s["ai"]["done"] == 1
        and s["human_vs_ai"] == {"both": 1, "same": 0}
    )
    assert lb.next_item(t, "human")[1] != item  # the next one
    with pytest.raises(ValueError):
        lb.answer(t, item, "x", "human")
    with pytest.raises(ValueError):
        lb.answer(t, item, "o", "somebody")


def test_the_connector_tools(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "srv", ROOT / "devtools" / "claude_connector" / "server.py"
    )
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    _task(tmp_path, ai=True)
    monkeypatch.setattr(srv, "LABELS_DIR", tmp_path)
    assert [x["name"] for x in srv.t_label_tasks({})] == ["t"]
    got = srv.t_label_next({"task": "t"})
    assert got["_image_png"] == got["item"] and got["question"] == "Open way?"
    srv.t_label_answer({"task": "t", "item": got["item"], "label": "c", "model": "m"})
    assert srv.t_label_next({"task": "t"})["item"] != got["item"]
    with pytest.raises(srv.ToolError):
        srv.t_label_next({"task": "../x"})


def test_an_ai_gets_no_picture_unless_the_owner_said_yes(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "srv", ROOT / "devtools" / "claude_connector" / "server.py"
    )
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    t = _task(tmp_path)
    monkeypatch.setattr(srv, "LABELS_DIR", tmp_path)
    with pytest.raises(srv.ToolError, match="person only"):
        srv.t_label_next({"task": "t"})
    old = lb._read(t)
    del old["ai_may_look"]  # a task from before the switch: also no
    (t / "task.json").write_text(lb.json.dumps(old))
    with pytest.raises(srv.ToolError, match="person only"):
        srv.t_label_next({"task": "t"})
    assert lb.next_item(t, "human") is not None
