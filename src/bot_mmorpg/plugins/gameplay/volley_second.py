"""Verify the second local engine before discovery and again at each start."""

import hashlib
import os

from . import volley_driver

ENGINE = "df54040a53c7503eccd3337ce5aeee5c054d9d02e601d4810a422e6ff61ff38c"
ASSETS = "2fa8b28723992320e8f0a42e4690e75d4e79f0d1aa5b1388b136c13ccd394bf9"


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
