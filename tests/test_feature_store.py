"""One dataset per skill: the same on a drive and on a private Hugging Face dataset, and nothing private slips out."""

import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "devtools" / "feature_data"))
import store as st  # noqa: E402

ONE = ("luanti", "way-open")


@pytest.fixture
def runs(tmp_path):
    for k, area in enumerate("abc"):
        d = tmp_path / "runs" / f"night-{k}" / "tries"
        d.mkdir(parents=True)
        rows = []
        for i in range(4):
            im = np.full((256, 448, 3), 40 + 20 * k + i, np.uint8)
            cv2.imwrite(str(d / f"{i:06d}.jpg"), im)
            rows.append({"file": f"{i:06d}.jpg", "label": "open" if i % 2 else "blocked", "rel": 45, "place": f"{area}:0,{i}", "secret": "C:/Users/me"})  # fmt: skip
        (d / "tries.jsonl").write_text("\n".join(map(json.dumps, rows)))
    return tmp_path / "runs"


class Hub:
    """A pretend Hugging Face in a folder."""

    def __init__(self, at, private=True):
        self.at, self.private, self.sent = Path(at), private, 0

    def create_repo(self, *a, private, **k):
        assert private is True

    def list_datasets(self, author):
        return [SimpleNamespace(id=st.REPO, private=True), SimpleNamespace(id="x/open", private=False)]  # fmt: skip

    def whoami(self):
        return {"isPro": False}

    def list_models(self, author):
        return []

    list_spaces = list_models

    def repo_info(self, *a, **k):
        files = [f for f in self.at.rglob("*") if f.is_file()]
        return SimpleNamespace(private=self.private, siblings=[SimpleNamespace(size=f.stat().st_size) for f in files])  # fmt: skip

    def file_exists(self, repo, f, repo_type):
        return (self.at / f).exists()

    def hf_hub_download(self, repo, f, repo_type):
        return str(self.at / f)

    def upload_folder(self, folder_path, path_in_repo, allow_patterns, **k):
        self.sent += 1
        shutil.copytree(folder_path, self.at / path_in_repo, dirs_exist_ok=True)

    def snapshot_download(self, repo, local_dir, allow_patterns, **k):
        shutil.copytree(self.at, local_dir, dirs_exist_ok=True)


def test_there_and_back_gives_the_same_pictures(runs, tmp_path):
    hub = Hub(tmp_path / "hub")
    m = st.build(runs, tmp_path / "drive", *ONE, ["c"], "free")
    assert m["counts"]["train"] == {"blocked": 4, "open": 4} and m["test_areas"] == ["c"]  # fmt: skip
    st.put(tmp_path / "drive", *ONE, api=hub)
    assert "already" in st.put(tmp_path / "drive", *ONE, api=hub)["note"]
    got = st.get(tmp_path / "other", *ONE, api=hub)
    assert got["files"] == m["files"]
    st.unpack(tmp_path / "other", *ONE, "train", tmp_path / "out")
    rows = st.rows_of(tmp_path / "out")
    assert {r["area"] for r in rows} == {"a", "b"} and len(rows) == 8
    first = next(r for r in rows if r["run"] == "night-0")
    assert first["path"].read_bytes() == (runs / "night-0/tries/000000.jpg").read_bytes()  # fmt: skip
    assert not any("secret" in r for r in rows)


def test_a_version_never_changes_and_a_test_stays_a_test(runs, tmp_path):
    d = tmp_path / "drive"
    a = st.build(runs, d, *ONE, ["c"], "free")
    assert st.build(runs, d, *ONE, ["c"], "free")["version"] == a["version"] == 1
    with pytest.raises(SystemExit, match="must stay"):
        st.build(runs, d, *ONE, ["b"], "free")
    with pytest.raises(SystemExit, match="cannot become"):
        st.build(runs, d, *ONE, ["b", "c"], "free")
    f = runs / "night-0/tries/tries.jsonl"
    f.write_text(f.read_text().splitlines()[0])
    assert st.build(runs, d, *ONE, ["c"], "free")["version"] == 2
    assert st.verify(d, *ONE, 1)["files"] == a["files"]
    (d / "luanti/way-open/v1/train/000.tar").write_bytes(b"x")
    with pytest.raises(SystemExit, match="damaged"):
        st.verify(d, *ONE, 1)


def test_a_commercial_game_is_painted_looked_at_and_only_private(runs, tmp_path, monkeypatch):  # fmt: skip
    d, one = tmp_path / "drive", ("genshin", "way-open")
    with pytest.raises(SystemExit, match="painted black"):
        st.build(runs, d, "other", "way-open", ["c"], "private")
    m = st.build(runs, d, *one, ["c"], "private")
    _, _, jpg = next(iter(st.samples(Path(st.verify(d, *one)["at"]), m, "train")))
    im = cv2.imdecode(np.frombuffer(jpg, np.uint8), 1)
    assert im[-4:, -40:].max() < 12 and im[-10:, :100].max() < 12  # number, chat
    assert im[60:160, 100:300].min() > 25
    hub = Hub(tmp_path / "hub")
    with pytest.raises(SystemExit, match="looks at the sheet"):
        st.put(d, *one, api=hub)
    with pytest.raises(SystemExit, match="not private"):
        st.put(d, *one, looked_at=100, api=Hub(tmp_path / "hub", private=False))
    monkeypatch.setattr(st, "ROOM", {"free": 10, "pro": 10**12})
    with pytest.raises(SystemExit, match="too much"):
        st.put(d, *one, looked_at=100, api=hub)
    assert hub.sent == 0 and not (tmp_path / "hub").exists()


def test_names_cannot_leave_the_store(runs, tmp_path):
    for bad in ("../x", "A b", "", "a/b"):
        with pytest.raises(SystemExit):
            st.build(runs, tmp_path, "luanti", bad, ["c"], "free")
