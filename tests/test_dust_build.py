"""Private build checks with synthetic files. No downloads, binaries or tracks."""

import io
from pathlib import Path
import tarfile

import pytest

from devtools.dust_racing import build, instrument


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def unexpected(*args, **kwargs):
        pytest.fail("An offline integrity check launched a subprocess")

    monkeypatch.setattr(build.subprocess, "check_output", unexpected)
    monkeypatch.setattr(build.subprocess, "run", unexpected)
    return tmp_path


def test_preparation_requires_dev_switch_before_any_io(local, monkeypatch):
    monkeypatch.delenv("BOTMMO_DEV", raising=False)
    work = local / "unused"
    with pytest.raises(RuntimeError, match="BOTMMO_DEV"):
        build.build(work, fetch=True)
    assert not work.exists()


def test_source_and_sdk_are_pinned_to_debian(local, monkeypatch):
    assert build.SOURCE_SHA == instrument.SOURCE
    assert len(bytes.fromhex(build.SDK_SHA)) == 32
    for name, sha in ((build.SOURCE, build.SOURCE_SHA), *build.PACKAGES):
        assert name.startswith("pool/main/") and ".." not in name
        assert len(bytes.fromhex(sha)) == 32
    raw = b"untrusted bytes"
    (local / "src.tar.gz").write_bytes(raw)
    with pytest.raises(ValueError, match="pinned"):
        build.upstream(False)
    with pytest.raises(ValueError, match="unexpected"):
        instrument.apply(local)
    assert not (local / "engine").exists()
    monkeypatch.setattr(build.subprocess, "check_output", lambda *args: raw)
    with pytest.raises(ValueError, match="SHA-256"):
        build.download(build.SOURCE, build.SOURCE_SHA)


def test_archive_keeps_only_expected_inputs_and_detects_tampering(local, monkeypatch):
    archive = local / "src.tar.gz"
    toy = {
        "src/common/component.hpp": b"header",
        "src/game/sounds/unneeded.wav": b"raw",
        "src/editor/editor.cpp": b"editor",
    }
    with tarfile.open(archive, "w:gz") as tar:
        for name, data in toy.items():
            entry = tarfile.TarInfo("DustRacing2D-2.1.1/" + name)
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
    monkeypatch.setattr(build, "SOURCE_SHA", build.digest(archive.read_bytes()))
    build.upstream(True)
    build.upstream(False)
    header = local / "engine/src/common/component.hpp"
    assert header.read_bytes() == b"header"
    assert not (local / "engine/src/editor").exists()
    assert not (local / "engine/src/game/sounds").exists()
    header.write_bytes(b"edited")
    with pytest.raises(ValueError, match="overwrite"):
        build.upstream(False)
    assert header.read_bytes() == b"edited"


def test_sdk_hash_covers_contents_and_file_names(local, monkeypatch):
    # The fixture runs on Windows too. The builder hashes native relative paths.
    relative = Path("usr", "include", "toy.h")
    source = Path("sdk") / relative
    build.install(source, b"example")
    pin = build.digest(f"{build.digest(b'example')}  {relative}\n".encode())
    monkeypatch.setattr(build, "SDK_SHA", pin)
    build.sdk(False)
    source.write_bytes(b"changed")
    with pytest.raises(ValueError, match="SDK"):
        build.sdk(False)
    source.write_bytes(b"example")
    source.rename(source.with_name("different.h"))
    with pytest.raises(ValueError, match="SDK"):
        build.sdk(False)


def test_install_rejects_traversal_and_absolute_names(local):
    for path in (Path("sdk/../outside"), local / "outside"):
        with pytest.raises(ValueError, match="Unsafe"):
            build.install(path, b"x")
    assert not (local / "outside").exists()


def test_install_rejects_linked_parents(local):
    dest = local / "outside"
    dest.mkdir()
    try:
        Path("sdk").symlink_to(dest, target_is_directory=True)
    except OSError:
        pytest.skip("This OS does not grant symlink creation")
    with pytest.raises(ValueError, match="Unsafe"):
        build.install(Path("sdk/include/toy.h"), b"x")
    assert not list(dest.iterdir())
