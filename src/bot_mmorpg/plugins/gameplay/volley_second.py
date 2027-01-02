"""Verify the second local engine before discovery and again at each start."""

import hashlib
import os

from . import volley_driver

ENGINE = "d9cffd640c3c4d9825807cccb5544643a20559bfbe1c1d13995724fd997a058e"
ASSETS = "299768089c965160a4f6c7010ea651bf0da15c6ff4d980a75e3fb9282c45fa0c"


def read_file(file):
    if file.resolve() != file or not file.is_file():
        raise ValueError(f"Missing or linked Blobby file {file}")
    return file.read_bytes()


def verify(binary):
    manifest = read_file(binary.with_name("assets.sha256"))
    if (
        not os.access(binary, os.X_OK)
        or hashlib.sha256(read_file(binary)).hexdigest() != ENGINE
        or read_file(binary.with_name("engine.sha256")) != (ENGINE + "\n").encode()
        or hashlib.sha256(manifest).hexdigest() != ASSETS
    ):
        raise ValueError("Unexpected second Blobby Volley 2 build")
    for line in manifest.decode("ascii").splitlines():
        digest, name = line.split("  ")
        data = read_file(binary.parent / "engine/data" / name)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Unexpected stock rules or opponent")
    return binary


def checked_engine():
    return verify(volley_driver.engine_path())


class Session(volley_driver.Session):
    @staticmethod
    def _checked_engine():
        return checked_engine()
