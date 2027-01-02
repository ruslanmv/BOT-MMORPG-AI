"""Offline v3 build, integrity and serve checks with inert files only."""

import io
from pathlib import Path
import tarfile

import pytest

from bot_mmorpg.plugins.gameplay import volley_driver, volley_second, volley_third
from devtools.blobby_volley import third_engine as third


@pytest.fixture
def engine(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    binary = root / "blobby-play"
    binary.write_bytes(b"fixture")
    binary.chmod(0o700)
    digest = third.original.digest
    sha = digest(binary.read_bytes())
    (root / "engine.sha256").write_bytes((sha + "\n").encode())
    lines = []
    for name in third.LUA:
        file = root / "engine/data" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(name.encode())
        lines.append(f"{digest(name.encode())}  {name}\n")
    listing = "".join(lines).encode()
    (root / "assets.sha256").write_bytes(listing)
    monkeypatch.setenv("BOTMMO_BLOBBY_ENGINE", str(binary))
    monkeypatch.setattr(volley_third, "ENGINE", sha)
    monkeypatch.setattr(volley_third, "ASSETS", digest(listing))
    monkeypatch.setattr(third, "ASSETS", digest(listing))
    return root


def test_only_two_names_change_in_stock_bridge_and_lua(tmp_path):
    third._stage_recipe(tmp_path)
    source = Path(third.original.__file__)
    assert (tmp_path / "build.py").read_bytes() == source.read_bytes()
    bridge = source.with_name("bridge.cpp").read_bytes()
    expected = bridge.replace(b'"com_11"', b'"old/com_04d"').replace(
        b'"gintonicV9"', b'"old/com_10"'
    )
    assert (tmp_path / "bridge.cpp").read_bytes() == expected
    assert third.OPPONENTS == ("old/com_04d", "old/com_10")
    assert set(third.LUA) == {
        "api.lua",
        "bot_api.lua",
        "rules_api.lua",
        "rules/default.lua",
        "scripts/Union.lua",
        *(f"scripts/{bot}.lua" for bot in volley_driver.PRACTICE + third.OPPONENTS),
    }


def test_prior_engines_cannot_substitute_for_third(engine):
    assert (
        third.checked_engine()
        == third.Session._checked_engine()
        == engine / "blobby-play"
    )
    for older in (volley_driver, volley_second):
        with pytest.raises(ValueError, match="Unexpected"):
            older.checked_engine()


@pytest.mark.parametrize(
    "name",
    [
        "blobby-play",
        "engine.sha256",
        "assets.sha256",
        "engine/data/api.lua",
        "engine/data/rules/default.lua",
        "engine/data/scripts/Union.lua",
        "engine/data/scripts/old/com_04d.lua",
        "engine/data/scripts/old/com_10.lua",
    ],
)
def test_start_rechecks_build_and_assets(engine, name):
    assert third.checked_engine() == engine / "blobby-play"
    (engine / name).write_bytes(b"changed")
    if name == "blobby-play":
        replacement = third.original.digest(b"changed")
        (engine / "engine.sha256").write_bytes((replacement + "\n").encode())
    with pytest.raises(ValueError, match="Unexpected"):
        third.Session._checked_engine()


def test_linked_script_rejected(engine):
    path = engine / "engine/data/scripts/reduced.lua"
    saved = path.rename(engine / "copy")
    try:
        path.symlink_to(saved)
    except OSError:
        pytest.skip("symlink creation unavailable")
    with pytest.raises(ValueError, match="linked"):
        third.checked_engine()


def test_build_guards_before_any_download(engine, monkeypatch):
    monkeypatch.setattr(third.original, "download", lambda *_: pytest.fail("network"))
    monkeypatch.delenv("BOTMMO_DEV", raising=False)
    with pytest.raises(RuntimeError, match="BOTMMO_DEV"):
        third.build(engine, engine, fetch=True)
    monkeypatch.setenv("BOTMMO_DEV", "1")
    with pytest.raises(ValueError, match="fresh"):
        third.build(engine, engine, fetch=True)
    monkeypatch.setattr(third, "BRIDGE", "changed")
    with pytest.raises(ValueError, match="recipe"):
        third.build(engine, engine / "new", fetch=True)
    assert not (engine / "new").exists()


def test_fetch_stages_only_pinned_scripts(engine, monkeypatch):
    (engine / "engine/data/scripts/old").rename(engine / "saved")
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w") as archive:
        for bot in (*third.OPPONENTS, "old/hyperion03", "old/Union3", "com_11"):
            name = f"scripts/{bot}.lua"
            entry = tarfile.TarInfo(f"upstream/data/{name}")
            entry.size = len(name)
            archive.addfile(entry, io.BytesIO(name.encode()))

    def download(*package):
        assert package == third.original.SOURCE
        return data.getvalue()

    monkeypatch.setattr(third.original, "download", download)
    target = engine / "staged"
    third._stage_assets(engine, target, True)
    assert (target / "assets.sha256").read_bytes() == (
        engine / "assets.sha256"
    ).read_bytes()
    lua = target / "engine/data"
    assert {p.relative_to(lua).as_posix() for p in lua.rglob("*.lua")} == set(third.LUA)


def test_compatibility_checks_both_sides_and_delays(engine, monkeypatch):
    calls = []

    def fake(binary, opponent, player, delay):
        assert binary == engine / "blobby-play"
        calls.append((opponent, player, delay))
        return {"active_ticks": 1, "moving_ticks": 1}

    monkeypatch.setattr(third.preflight, "probe", fake)
    results = third.compatibility()
    assert len(results) == 12 and all(row["seed"] == 51 for row in results)
    assert calls == [
        (bot, player, delay)
        for bot in third.OPPONENTS
        for player in (0, 1)
        for delay in (8, 17, 24)
    ]
    (engine / "assets.sha256").write_bytes(b"changed")
    with pytest.raises(ValueError, match="Unexpected"):
        third.compatibility()
    assert len(calls) == 12
