"""Issue #477: skill keys (1-0, F1-F12, ...) are recorded, trained and pressed again; GPU PyTorch installs."""

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
ROOT = Path(__file__).resolve().parents[1]
VERSIONS = ROOT / "versions" / "0.01"
MAIN_RS = (ROOT / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")


def _load(filename, monkeypatch=None):
    for p in (str(ROOT / "src"), str(VERSIONS)):
        if p not in sys.path:
            sys.path.insert(0, p)
    spec = importlib.util.spec_from_file_location(
        "i477_" + re.sub(r"\W", "_", filename), VERSIONS / filename
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


hk = _load("hotkeys.py")


def _block(*names):
    return np.array([1.0 if n in names else 0.0 for n in hk.NAMES], np.float32)


def test_every_reported_key_is_recorded_and_risky_ones_are_not():
    wanted = set("1234567890") | {f"F{i}" for i in range(1, 13)}
    assert wanted <= set(hk.NAMES)
    assert not {"Alt", "Enter", "Escape", "T"} & set(hk.NAMES)  # T pauses the recorder
    scans, codes = zip(*hk.KEYS.values())
    assert len(set(scans)) == len(set(codes)) == hk.SIZE == 40


def test_both_copies_and_modelhub_agree():
    copy = ROOT / "src" / "bot_mmorpg" / "scripts" / "hotkeys.py"
    assert copy.read_text(encoding="utf-8") == (VERSIONS / "hotkeys.py").read_text(
        encoding="utf-8"
    )
    from modelhub.validator import accepted_class_counts

    assert accepted_class_counts(29) == (29, 39, 69, 79)


@pytest.mark.parametrize(
    "width, known",
    [
        (29, (0, False)),
        (35, (6, False)),
        (39, (10, False)),
        (69, (0, True)),
        (79, (10, True)),
        (52, None),
    ],
)
def test_a_width_has_one_meaning(width, known):
    assert hk.layout(width) == known


def test_old_and_new_recordings_train_together():
    old = np.arange(39)
    new = np.concatenate([np.arange(29), _block("F5")])
    a, b = hk.same_width([old, new])
    assert len(a) == len(b) == 79
    assert (a[:39] == old).all() and a[39:].sum() == 0
    assert (b[29:39] == 0).all() and (b[39:] == _block("F5")).all()
    a, b = hk.same_width([old, new], with_keys=False)
    assert len(a) == len(b) == 39 and (a == old).all()


def test_rare_skills_count_more_only_in_the_new_block():
    rows = np.zeros((100, 69), np.float32)
    rows[:4, 29 + hk.NAMES.index("1")] = 1
    w = hk.loss_weights(rows)
    assert (w[:29] == 1).all() and 4 < w[29] < 10
    assert (
        hk.loss_weights(np.zeros((9, 39))) is None
    )  # older recordings train as before


def test_skills_are_tapped_again_and_shift_is_held():
    log, now = [], [0.0]
    k = hk.KeyPresser(
        lambda c: log.append(("down", c)),
        lambda c: log.append(("up", c)),
        clock=lambda: now[0],
    )
    one, shift = hk.KEYS["1"][0], hk.KEYS["Shift"][0]
    want = _block("1", "Shift")
    assert k.step(want) == ["1", "Shift"]
    for now[0] in (0.1, 0.2, 0.3):
        assert k.step(want) == []
    assert ("up", one) in log and ("up", shift) not in log
    now[0] = 0.6
    assert k.step(want) == ["1"]
    k.release_all()
    assert log[-2:] == [("up", one), ("up", shift)] or log[-2:] == [
        ("up", shift),
        ("up", one),
    ]


def test_standing_still_presses_nothing():
    log = []
    k = hk.KeyPresser(lambda c: log.append(c), lambda c: None)
    k.move(8)
    assert log == []
    k.move(5)
    assert log == [0x11, 0x20]


def test_short_taps_are_seen_without_windows():
    r = hk.KeyReader(state=lambda n: False)
    r._state = None

    class Key:
        def __init__(self, char=None, name=None):
            self.char, self.name = char, name

    for key in (Key("3"), Key(name="f7"), Key(name="shift_r"), Key("w")):
        r._press(key)
        r._release(key)
    assert (r.read() == _block("3", "F7", "Shift")).all()
    assert r.read().sum() == 0


def test_the_recorder_writes_the_skill_keys(tmp_path, monkeypatch):
    pytest.importorskip("cv2")
    monkeypatch.setitem(sys.modules, "grabscreen", type(sys)("grabscreen"))
    sys.modules["grabscreen"].grab_screen = lambda region=None: np.zeros(
        (90, 160, 3), np.uint8
    )
    rec = _load("1-collect_data.py")
    frames = iter(range(6))
    monkeypatch.setattr(rec, "key_check", lambda: ["W"])
    monkeypatch.setattr(rec.time, "sleep", lambda s: None)
    monkeypatch.setattr(rec.cv2, "imshow", lambda *a: None)
    monkeypatch.setattr(rec.cv2, "destroyAllWindows", lambda: None)
    monkeypatch.setattr(
        rec.cv2, "waitKey", lambda n: ord("q") if next(frames) == 4 else 0
    )

    class Reader:
        read = staticmethod(lambda: _block("4", "F2"))

    monkeypatch.setattr(rec, "KeyReader", Reader)
    monkeypatch.setenv("BOTMMO_CAPTURE_MOUSE", "")
    rec.main(["--out", str(tmp_path)])
    data = np.load(next(tmp_path.glob("*.npy")), allow_pickle=True)
    row = np.asarray(data[0][1])
    assert len(data) == 5 and len(row) == 69
    assert row[0] == 1 and (row[29:] == _block("4", "F2")).all()


@pytest.mark.parametrize("width, mouse", [(39, 1), (69, 0), (79, 1)])
def test_the_bot_reads_the_right_block(width, mouse):
    pytest.importorskip("cv2")
    bot = _load("3-test_model.py")
    row = np.zeros(width)
    row[-1] = 1.0
    assert (bot.MouseReplayer.parse(row) is not None) == bool(mouse)
    assert len(bot.build_action_weights(width)) == width
    if width != 39:
        assert set(bot.build_action_weights(width)) == {1.0}
        assert (
            bot.MouseReplayer.parse(row) is None
            or max(bot.MouseReplayer.parse(row)) == 0
        )


def test_stop_and_pause_let_go_of_every_key():
    text = (VERSIONS / "3-test_model.py").read_text(encoding="utf-8")
    main = text[text.index("def main(") :]
    assert "BOTMMO_STOP_FLAG" in main
    assert main.count("engine.release_keys()") == 2


def test_the_action_space_choice_reaches_the_trainer():
    ui = (ROOT / "tauri-ui" / "main.js").read_text(encoding="utf-8")
    call = ui[ui.index('invoke("start_training"') :][:500]
    assert 'action_space: getEl("train-action-space")' in call
    body = MAIN_RS[MAIN_RS.index("async fn start_training(") :]
    assert '"--action-space"' in body[: body.index("\n}\n")]


def test_gpu_install_retries_with_another_torchvision_patch():
    body = MAIN_RS[MAIN_RS.index("async fn install_gpu_pytorch(") :]
    body = body[: body.index("\n}\n")]
    exact, other = (
        body.index("args.extend(specs"),
        body.index("and_then(torchvision_any_patch)"),
    )
    assert exact < other < body.index("trying the next CUDA build")


def test_a_trained_bot_presses_the_skill_it_saw(tmp_path):
    """The whole chain on made-up pictures: a red screen means 'stand still and press 1', a blue one 'walk'."""
    torch = pytest.importorskip("torch")
    pytest.importorskip("cv2")
    torch.manual_seed(0)
    trainer = _load("2-train_model.py")
    rng = np.random.default_rng(0)
    rows = []
    for i in range(48):
        red = i % 4 == 0
        frame = np.zeros((270, 480, 3), np.uint8)
        frame[..., 0 if red else 2] = rng.integers(150, 250)
        base = np.zeros(29)
        base[8 if red else 0] = 1
        rows.append([frame, np.concatenate([base, _block("1") if red else _block()])])
    data = np.empty((len(rows), 2), dtype=object)
    for i, (f, a) in enumerate(rows):
        data[i, 0], data[i, 1] = f, a
    np.save(tmp_path / "preprocessed_training_data-1.npy", data)
    ds = trainer.GameplayDataset(tmp_path)
    assert ds.num_actions == 69

    class Small(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.head, self.num_actions = torch.nn.Linear(3, 69), 69

        def forward(self, x):
            return self.head(x.mean((2, 3)) * 4)

    model = Small()
    loader = torch.utils.data.DataLoader(ds, batch_size=16, shuffle=True)
    loss = torch.nn.BCEWithLogitsLoss(
        pos_weight=torch.as_tensor(hk.loss_weights(ds.actions))
    )
    opt = torch.optim.Adam(model.parameters(), 0.1)
    for epoch in range(25):
        trainer.train_epoch(model, loader, opt, loss, torch.device("cpu"), epoch)

    bot = _load("3-test_model.py")
    pressed = []
    engine = bot.InferenceEngine.__new__(bot.InferenceEngine)
    engine.model, engine.device = model.eval(), torch.device("cpu")
    engine.is_temporal, engine.num_actions = False, 69
    engine._action_weights = bot.build_action_weights(69)
    engine.keys = hk.KeyPresser(pressed.append, lambda c: None)
    red, blue = np.zeros((270, 480, 3), np.uint8), np.zeros((270, 480, 3), np.uint8)
    red[..., 2], blue[..., 0] = 200, 200  # the screen arrives as BGR
    idx, val, p = engine.predict(red)
    engine.execute_action(idx, val)
    assert idx == 8 and engine.press_keys(p) == ["1"] and pressed == [0x02]
    idx, val, p = engine.predict(blue)
    engine.execute_action(idx, val)
    assert idx == 0 and engine.press_keys(p) == [] and pressed == [0x02, 0x11]


def test_a_real_checkpoint_with_skill_keys_loads(tmp_path):
    pytest.importorskip("torch")
    pytest.importorskip("cv2")
    bot = _load("3-test_model.py")
    from models_pytorch import get_model, save_model

    path = tmp_path / "m.pth"
    save_model(get_model("mobilenet_v3", num_actions=79, pretrained=False), str(path))
    engine = bot.InferenceEngine(str(path), enable_gamepad=False)
    assert (engine.has_keys, engine.has_mouse_output) == (True, True)
    assert len(engine.predict(np.zeros((270, 480, 3), np.uint8))[2]) == 79
    assert json.dumps(engine.num_actions) == "79"
