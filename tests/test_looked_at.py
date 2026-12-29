"""The check of the way eyes by a person: picked blind, counted by the rule, approves nothing by itself."""

import json
import random
import sys
import types
from pathlib import Path

import pytest

np, cv2 = pytest.importorskip("numpy"), pytest.importorskip("cv2")
sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "devtools" / "outdoor_obstacles")
)
import looked_at as la  # noqa: E402


class Eyes:
    """Says closed for dark pictures."""

    def advice(self, im):
        return {"ways": {0: {"says_closed": bool(im.mean() < 128)}}}


def made(tmp_path, runs=10):
    for k in range(runs):
        d = tmp_path / f"run{k}"
        d.mkdir()
        for i in range(14):
            cv2.imwrite(
                str(d / f"{i:05d}.png"),
                np.full((90, 160, 3), 60 if i % 2 else 200, np.uint8),
            )
    (tmp_path / "w.pt").write_bytes(b"weights")
    a = types.SimpleNamespace(
        out=str(tmp_path / ".dev-data" / "eyes"),
        weights=str(tmp_path / "w.pt"),
        folders=[str(tmp_path / f"run{k}") for k in range(runs)],
        seed=1,
        sides=False,
        videos=None,
    )
    return a, la.pick(a, Eyes())


def answer(a, wrong=0):
    """The person: right for all, except the first ``wrong`` closed ones."""
    rows = json.loads((Path(a.out) / "key.json").read_text())["rows"]
    word = {}
    for r in rows:
        shut = r["said"]
        if shut and wrong > 0:
            shut, wrong = False, wrong - 1
        word[r["n"]] = "c" if shut else "o"
    for page in range(1, -(-len(rows) // 6) + 1):
        w = "".join(word[r["n"]] for r in rows[(page - 1) * 6 : page * 6])
        la.mark(types.SimpleNamespace(out=a.out, page=page, answers=w))


def test_pages_do_not_tell_and_nothing_is_counted_before_the_end(tmp_path, capsys):
    a, say = made(tmp_path)
    assert (
        say["pictures"] == 120
        and say["runs"] == 10
        and say["pages"] == 20
        and "too_few" not in say
    )
    la.mark(types.SimpleNamespace(out=a.out, page=1, answers="cocoo?"))
    capsys.readouterr()
    with pytest.raises(SystemExit, match="hidden"):
        la.count(a)
    assert "really" not in capsys.readouterr().out


@pytest.mark.parametrize("wrong, passes", [(0, True), (10, True), (11, False)])
def test_the_rule(tmp_path, wrong, passes):
    a, _ = made(tmp_path)
    before = {p.name for p in Path(a.out).iterdir()}
    answer(a, wrong)
    n = la.count(a)
    assert (
        n["PASS"] is passes
        and n["said_closed"] == n["said_open"] == 50
        and n["really_closed"] == 50 - wrong
    )
    assert {p.name for p in Path(a.out).iterdir()} == before | {
        "marks.json"
    }  # it writes no approval


def test_too_few_runs_or_pictures(tmp_path):
    a, say = made(tmp_path, runs=5)
    assert "too_few" in say
    answer(a)
    assert la.count(a)["PASS"] is False


def test_private_only_and_one_letter_for_each(tmp_path):
    a, _ = made(tmp_path)
    with pytest.raises(SystemExit, match="one letter"):
        la.mark(types.SimpleNamespace(out=a.out, page=1, answers="cc"))
    with pytest.raises(SystemExit, match="private"):
        la.private(tmp_path / "public")
    with pytest.raises(SystemExit, match="already"):
        la.pick(a, Eyes())


def test_the_sides_are_judged_in_the_picture_after_the_turn(tmp_path):
    """Dark = she looks north. The eyes see one picture, the person the other one of the same turn."""
    run = tmp_path / "run"
    (run / "pictures").mkdir(parents=True)
    steps = []
    for k in range(
        12
    ):  # every 10 s a turn of 45 degrees to the right on the spot, then she has walked on
        for t, cam, x in ((0, 0, 0), (1, 0, 0), (4, 45, 1), (5, 45, 1)):
            steps.append(
                {
                    "t": 10 * k + t,
                    "camera": cam,
                    "camera_fix": 0,
                    "at": [9.0 * k + x, 0.0],
                }
            )
        cv2.imwrite(
            str(run / "pictures" / f"{100 * k:05d}.png"),
            np.full((90, 160, 3), 50, np.uint8),
        )
        cv2.imwrite(
            str(run / "pictures" / f"{100 * k + 45:05d}.png"),
            np.full((90, 160, 3), 220, np.uint8),
        )
    (run / "steps.jsonl").write_text("\n".join(map(json.dumps, steps)))
    got = list(la.turned(run, random.Random(1)))
    assert len(got) >= 6 and {g[2] for g in got} == {45, -45}
    for im, _, side, show in got:
        assert (im.mean() < 128) == (side == 45) and (show.mean() < 128) == (
            side == -45
        )


def test_no_pair_while_she_walks_on(tmp_path):
    run = tmp_path / "run"
    (run / "pictures").mkdir(parents=True)
    steps = [
        {"t": t, "camera": 45 * (t // 4), "camera_fix": 0, "at": [4.0 * t, 0.0]}
        for t in range(40)
    ]
    for t in range(0, 40, 2):
        cv2.imwrite(
            str(run / "pictures" / f"{10 * t:05d}.png"),
            np.zeros((90, 160, 3), np.uint8),
        )
    (run / "steps.jsonl").write_text("\n".join(map(json.dumps, steps)))
    assert list(la.turned(run, random.Random(1))) == []


def _run_with_video(tmp_path, late, turns=True):
    """A run of 90 s and its video that began ``late`` seconds earlier. Grey value = the camera."""
    run, dice = tmp_path / "explore-1", random.Random(3)
    run.mkdir()
    cams, cam = [], 0
    for t in range(100):
        if turns and t % 6 == 0:
            cam = (cam + dice.choice((45, 45, -45, 90, 135))) % 360
        cams.append(cam)
    (run / "steps.jsonl").write_text(
        "\n".join(
            json.dumps({"t": t, "camera": c, "camera_fix": 0, "at": [0.3 * t, 0.0]})
            for t, c in enumerate(cams[:90])
        )
    )
    v = cv2.VideoWriter(
        str(tmp_path / "explore-1.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 10, (160, 96)
    )
    for k in range(950):
        c = cams[min(99, max(0, int(k / 10 - late + 0.5)))]
        v.write(np.full((96, 160, 3), 20 + c * 0.6, np.uint8))
    v.release()
    return run, tmp_path / "explore-1.mp4"


def grey(im):
    return round((float(im.mean()) - 20) / 0.6 / 45) * 45 % 360


def test_a_video_is_laid_over_the_notes_and_gives_the_sides(tmp_path):
    run, video = _run_with_video(tmp_path, late=7.0)
    got = list(la.turned(run, random.Random(1), video, grey))
    assert len(got) >= 3
    for im, _, side, show in got:
        assert (grey(show) - grey(im)) % 360 == side % 360


def test_a_video_that_fits_nowhere_is_left_out(tmp_path):
    run, video = _run_with_video(tmp_path, late=0.0, turns=False)
    assert list(la.turned(run, random.Random(1), video, grey)) == []
