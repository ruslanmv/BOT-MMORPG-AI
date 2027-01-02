"""Verify the second build with inert files. No native games or downloads."""

import io
import tarfile

import pytest

from bot_mmorpg.plugins.gameplay import volley_driver, volley_second
from devtools.blobby_volley import second_engine as second


@pytest.fixture
def engine(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    binary = root / "blobby-play"
    binary.write_bytes(b"fixture")
    binary.chmod(0o700)
    digest = second.original.digest
    sha = digest(binary.read_bytes())
    (root / "engine.sha256").write_bytes((sha + "\n").encode("ascii"))
    lines = []
    for name in second.LUA:
        path = root / "engine/data" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode())
        lines.append(f"{digest(name.encode())}  {name}\n")
    listing = "".join(lines).encode()
    (root / "assets.sha256").write_bytes(listing)
    monkeypatch.setenv("BOTMMO_BLOBBY_ENGINE", str(binary))
    monkeypatch.setattr(volley_second, "ENGINE", sha)
    monkeypatch.setattr(volley_second, "ASSETS", digest(listing))
    monkeypatch.setattr(second, "ASSETS", digest(listing))
    return root


def test_second_build_is_separate(engine):
    assert second.checked_engine() == engine / "blobby-play"
    assert second.Session._checked_engine() == engine / "blobby-play"
    with pytest.raises(ValueError, match="Unexpected"):
        volley_driver.Session._checked_engine()
    assert set(second.LUA) - set(second.original.LUA) == {
        "scripts/old/com_10eB2.lua",
        "scripts/old/gintonicV7.lua",
    }
    assert set(second.original.LUA) - set(second.LUA) == {
        "scripts/com_11.lua",
        "scripts/gintonicV9.lua",
    }


@pytest.mark.parametrize(
    "name",
    [
        "blobby-play",
        "engine.sha256",
        "assets.sha256",
        "engine/data/rules/default.lua",
        "engine/data/scripts/old/com_10eB2.lua",
        "engine/data/scripts/old/gintonicV7.lua",
    ],
)
def test_changed_files_rejected(engine, name):
    (engine / name).write_bytes(b"changed")
    if name == "blobby-play":
        (engine / "engine.sha256").write_bytes(
            (second.original.digest(b"changed") + "\n").encode("ascii")
        )
    with pytest.raises(ValueError, match="Unexpected"):
        second.checked_engine()


def test_checksum_requires_the_exact_native_bytes(engine):
    path = engine / "engine.sha256"
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    with pytest.raises(ValueError, match="Unexpected"):
        second.checked_engine()


def test_linked_stock_script_rejected(engine):
    path = engine / "engine/data/scripts/reduced.lua"
    saved = path.rename(engine / "copy")
    try:
        path.symlink_to(saved)
    except OSError:
        pytest.skip("symlink creation unavailable")
    with pytest.raises(ValueError, match="linked"):
        second.checked_engine()


def test_build_protects_first_tree(engine, monkeypatch):
    monkeypatch.delenv("BOTMMO_DEV", raising=False)
    with pytest.raises(RuntimeError, match="BOTMMO_DEV"):
        second.build(engine, engine, fetch=True)
    monkeypatch.setenv("BOTMMO_DEV", "1")
    with pytest.raises(ValueError, match="fresh"):
        second.build(engine, engine)
    assert second.checked_engine() == engine / "blobby-play"


def test_fetch_stages_only_the_two_new_scripts(engine, monkeypatch):
    (engine / "engine/data/scripts/old").rename(engine / "saved")
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w") as archive:
        for bot in (*second.OPPONENTS, "com_11"):
            name = f"scripts/{bot}.lua"
            entry = tarfile.TarInfo(f"upstream/data/{name}")
            entry.size = len(name)
            archive.addfile(entry, io.BytesIO(name.encode()))

    def download(*package):
        assert package == second.original.SOURCE
        return data.getvalue()

    monkeypatch.setattr(second.original, "download", download)
    target = engine / "staged"
    second._stage_assets(engine, target, True)
    assert (target / "assets.sha256").read_bytes() == (
        engine / "assets.sha256"
    ).read_bytes()
    assert not (target / "engine/data/scripts/com_11.lua").exists()
