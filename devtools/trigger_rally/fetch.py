"""Fetch only the Trigger Rally Warm Up development inputs and local build dependencies."""

import hashlib
import io
import json
import os
from pathlib import Path
import platform
import subprocess
import tarfile
import zipfile

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
ROOT = PROJECT / ".dev-data" / "trigger-rally"
PKG = "pool/main/t/trigger-rally/trigger-rally_0.6.6.1.orig.tar.gz"
SHA = "7f086e13d142b8bb07e808ab9111e5553309c1413532f56c754ce3cfa060cb04"
LEVEL = "events/01-triggercup/warmup/"
VEHICLE = "vehicles/cordo_kitcar/cordo_kitcar.vehicle"
FILE_HASHES = {
    "warmup/warmup.level": "bb5fe84fa05f853835aac81dc1c10ebe187f852453b536d6d2ba6c20d69bac65",
    "warmup/r.png": "151339df3c8ccb1b38267ea028a4b75f6721a7fb01608ae15657d68215ad8231",
    "warmup/h.png": "8c3fb66bd019a00770404d994c8f5e5b94340e7ca36f57ee62eb2f6f6a0733d7",
    "warmup/t.png": "f6bcf6c2949c587b24eadc487e26a80aae59398d7c4abe2a5caa6cb6077de0c2",
    "data/cordo.vehicle": "2e4570136b47dfbd958c3ca28f09fb8a28d37fd53fa53d392d58077b9ddcac6f",
}
RUNTIME_HASHES = {
    "h.raw": "ceb2a704034f967418db32168620d1a8a16bd0e8027128680a3197314646e727",
    "r.raw": "c57b0e25bf7b0eb86956866bae1d9fc1d47e4a78b2d361998b4bd1b34b7b6e2a",
    "t.raw": "cec88583801c07ff1cba20b8c0dac598270614b34068c0f0ebeeb4fa09fc42cd",
    "libtinyxml2.so.11": "8360abd816ee82eb1bbd7ab0409247924c6504b8f665c0909679ec474c2cb64e",
}
ASSETS = {
    LEVEL + Path(name).name: name for name in FILE_HASHES if name.startswith("warmup/")
}
ASSETS[VEHICLE] = "data/cordo.vehicle"
CODE = {
    "src/include/" + name + ".h"
    for name in "app audio codriver engine exception hiscore1 pengine physfs_utils psim render subsys terrainmap vbuffer vehicle vmath".split()
}
CODE.update(
    "src/PSim/" + name + ".cpp" for name in ("engine", "vehicle", "sim", "rigidbody")
)
CODE.update("src/PEngine/" + name + ".cpp" for name in ("terrain", "texture", "util"))


def require_dev():
    if os.environ.get("BOTMMO_DEV") != "1":
        raise SystemExit("Private development tool. Set BOTMMO_DEV=1 first.")
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise SystemExit("This native probe requires Linux x86-64.")


def target(name):
    """No absolute paths, traversal, or symlinked destination components."""
    path = ROOT / name
    if (
        not name
        or Path(name).is_absolute()
        or ".." in Path(name).parts
        or path.resolve() != path
    ):
        raise ValueError(f"Unsafe development path {name!r}")
    return path


def write(name, data):
    dest = target(name)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        if not dest.is_file() or dest.read_bytes() != data:
            raise FileExistsError(f"Refusing to overwrite {dest}")
    else:
        with dest.open("xb") as out:
            out.write(data)


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def verify_asset(name):
    path = target(name)
    if digest(path.read_bytes()) != FILE_HASHES[name]:
        raise ValueError(f"Modified Trigger Rally input {name}")
    return path


def verify_runtime():
    verify_asset("data/cordo.vehicle")
    for name, expected in RUNTIME_HASHES.items():
        if digest(target(name).read_bytes()) != expected:
            raise ValueError(f"Modified native input {name}")


def verify_sources():
    # Hash the exact ordered file set again before compiling cached inputs.
    for directory, expected in {
        "src": "0b158d04c6bd209628023120c953d809089e0582d495b90cad3d1852b1233f2c",
        "usr": "3ef0a8bb4be3142015390781a2515f8ab951d9e7f60dd01c74aaf626ffe86ca4",
    }.items():
        names = sorted(
            p.relative_to(ROOT).as_posix()
            for p in target(directory).rglob("*")
            if p.is_file()
        )
        listing = "".join(
            f"{digest(target(name).read_bytes())}  {name}\n" for name in names
        )
        if digest(listing.encode()) != expected:
            raise ValueError(f"Unexpected source or headers in {directory}")


def download(source, sha256):
    if not source.startswith("pool/main/") or ".." in source:
        raise ValueError("Invalid source path")
    url = "https://deb.debian.org/debian/" + source
    payload = subprocess.check_output(
        ["curl", "-q", "--proto", "=https", "-fsS", "--max-time", "240", url]
    )
    if digest(payload) != sha256:
        raise ValueError(f"SHA-256 mismatch for {source}")
    return payload


def game():
    payload = download(PKG, SHA)
    written = set()
    with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
        for entry in archive:
            if not entry.isfile():
                continue
            rel = entry.name.split("/", 1)[-1]
            if rel in CODE:
                if rel in written:
                    raise ValueError("Duplicate code entry")
                write(rel, archive.extractfile(entry).read())
                written.add(rel)
            if rel == "data/data.zip":
                with zipfile.ZipFile(
                    io.BytesIO(archive.extractfile(entry).read())
                ) as assets:
                    for member in assets.infolist():
                        out = ASSETS.get(member.filename.removeprefix("./"))
                        if out is None:
                            continue
                        if out in written or member.file_size > 4194304:
                            raise ValueError(f"Invalid asset {out}")
                        data = assets.read(member)
                        if digest(data) != FILE_HASHES[out]:
                            raise ValueError(f"Unexpected asset {out}")
                        write(out, data)
                        written.add(out)
    if written != CODE.union(FILE_HASHES):
        raise ValueError(f"Missing files {CODE.union(FILE_HASHES) - written}")
    print("Verified Trigger Rally 0.6.6.1, Cordo Kitcar and Warm Up", flush=True)


def headers():
    pins = json.loads((HERE / "packages.json").read_text())
    for package, (source, sha) in pins.items():
        raw = download(source, sha)
        archive = subprocess.run(
            ["dpkg-deb", "--fsys-tarfile", "-"],
            input=raw,
            stdout=subprocess.PIPE,
            check=True,
        ).stdout
        with tarfile.open(fileobj=io.BytesIO(archive)) as tf:
            for member in tf:
                if not member.isfile():
                    continue
                rel = member.name.removeprefix("./")
                if rel == "usr/lib/x86_64-linux-gnu/libtinyxml2.so.11.0.0":
                    dest = "libtinyxml2.so.11"
                elif rel in {
                    "usr/include/GL/gl.h",
                    "usr/include/GL/glew.h",
                    "usr/include/GL/glu.h",
                    "usr/include/physfs.h",
                    "usr/include/tinyxml2.h",
                    "usr/include/x86_64-linux-gnu/SDL2/_real_SDL_config.h",
                } or (rel.startswith("usr/include/SDL2/") and rel.endswith(".h")):
                    dest = rel
                else:
                    continue
                write(dest, tf.extractfile(member).read())
        print("Verified", package, flush=True)


if __name__ == "__main__":
    require_dev()
    game()
    headers()
    verify_sources()
