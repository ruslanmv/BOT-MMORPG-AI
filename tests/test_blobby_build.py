"""Offline checks for the private Blobby Volley build. Never launches a match."""

import io
import tarfile

import pytest

from devtools.blobby_volley import build


def sample(entries):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        for name, body in entries.items():
            entry = tarfile.TarInfo(name)
            if body is None:
                entry.type = tarfile.SYMTYPE
                entry.linkname = "/outside"
                archive.addfile(entry)
            else:
                entry.size = len(body)
                archive.addfile(entry, io.BytesIO(body))
    return stream.getvalue()


def test_no_download_without_opt_in(tmp_path, monkeypatch):
    monkeypatch.delenv("BOTMMO_DEV", raising=False)
    monkeypatch.setattr(build, "download", lambda *_: pytest.fail("network"))
    with pytest.raises(RuntimeError, match="BOTMMO_DEV"):
        build.build(tmp_path / "private", fetch=True)
    assert not (tmp_path / "private").exists()


def test_pinned_inputs_fail_closed(monkeypatch):
    monkeypatch.setattr(build.subprocess, "check_output", lambda *_: b"damaged")
    for package in (build.SOURCE, build.PHYSFS, *build.PACKAGES):
        assert package[0].startswith("pool/main/")
        assert len(bytes.fromhex(package[1])) == 32
        with pytest.raises(ValueError, match="SHA-256"):
            build.download(*package)


def test_unpack_selects_only_code_and_stock_lua(tmp_path):
    tmp_path = tmp_path.resolve()
    data = sample(
        {
            "game/src/PhysicWorld.cpp": b"game",
            "game/src/vendor.h": None,
            "game/data/api.lua": b"api",
            "game/data/scripts/reduced.lua": b"bot",
            "game/data/scripts/other.lua": b"other",
            "game/data/rules/custom.lua": b"custom",
            "game/data/sounds/song.ogg": b"music",
            "game/data/graphics/art.png": b"art",
        }
    )
    build.unpack(tmp_path, "engine", data)
    build.unpack(tmp_path, "engine", data)
    files = {
        f.relative_to(tmp_path / "engine").as_posix()
        for f in (tmp_path / "engine").rglob("*")
        if f.is_file() or f.is_symlink()
    }
    assert files == {"src/PhysicWorld.cpp", "data/api.lua", "data/scripts/reduced.lua"}
    changed = tmp_path / "engine/data/api.lua"
    changed.write_bytes(b"edited")
    with pytest.raises(ValueError, match="overwrite"):
        build.unpack(tmp_path, "engine", data)
    assert changed.read_bytes() == b"edited"


@pytest.mark.parametrize(
    "name",
    [
        "game/src/../../file.h",
        "/root/path.h",
        "C:/root/path.h",
        "game/C:src/path.h",
        r"game\src\..\..\file.h",
        r"\\server\share\src\file.h",
    ],
)
def test_unpack_blocks_unsafe_paths(tmp_path, name):
    with pytest.raises(ValueError, match="Unsafe"):
        build.unpack(tmp_path.resolve(), "engine", sample({name: b"header"}))


def test_cached_build_rejects_modified_headers_or_extra_files(tmp_path, monkeypatch):
    sdk = tmp_path / "sdk"
    sdk.mkdir()
    original = sdk / "header.h"
    original.write_bytes(b"pinned")
    expected = build.digest(f"{build.digest(b'pinned')}  header.h\n".encode())
    monkeypatch.setattr(build, "TREES", {"sdk": expected})
    build.verify_inputs(tmp_path)
    original.write_bytes(b"changed")
    with pytest.raises(ValueError, match="modified sdk"):
        build.verify_inputs(tmp_path)
    original.write_bytes(b"pinned")
    (sdk / "shadow.h").write_bytes(b"include")
    with pytest.raises(ValueError, match="modified sdk"):
        build.verify_inputs(tmp_path)


@pytest.fixture
def practice(tmp_path, monkeypatch):
    work = tmp_path.resolve()
    binary = work / "blobby-play"
    binary.write_bytes(b"fake binary")
    binary.chmod(0o700)
    (work / "engine.sha256").write_text(build.digest(binary.read_bytes()) + "\n")
    lines = []
    for name in build.LUA:
        file = work / "engine/data" / name
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_bytes(name.encode())
        lines.append(f"{build.digest(name.encode())}  {name}\n")
    listing = "".join(lines).encode()
    (work / "assets.sha256").write_bytes(listing)
    monkeypatch.setattr(build, "ASSETS", build.digest(listing))
    return work


@pytest.mark.parametrize(
    "file",
    [
        "blobby-play",
        "engine.sha256",
        "assets.sha256",
        "engine/data/scripts/reduced.lua",
        "engine/data/rules/default.lua",
    ],
)
def test_ready_requires_all_checks(practice, file):
    assert build.ready(practice) == practice / "blobby-play"
    (practice / file).write_bytes(b"edited")
    with pytest.raises(ValueError, match="Unexpected"):
        build.ready(practice)


def test_replacing_manifest_and_script_together_is_detected(practice):
    path = practice / "engine/data/api.lua"
    path.write_bytes(b"altered Lua")
    listing = practice / "assets.sha256"
    listing.write_bytes(
        listing.read_bytes().replace(
            build.digest(b"api.lua").encode(), build.digest(path.read_bytes()).encode()
        )
    )
    with pytest.raises(ValueError, match="stock"):
        build.ready(practice)


def test_unsafe_link_is_never_followed(practice):
    path = practice / "engine/data/api.lua"
    dest = practice / "copy"
    path.rename(dest)
    try:
        path.symlink_to(dest)
    except OSError:
        pytest.skip("symlink creation unavailable")
    with pytest.raises(ValueError, match="linked"):
        build.ready(practice)
