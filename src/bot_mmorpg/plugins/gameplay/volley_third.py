"""Pin the third private Blobby Volley build and stock Lua inputs at every start."""

import hashlib
import os

from . import volley_driver
from .volley_second import read_file

ENGINE = "1c3c7df872bd2ef7777e2560e7ccb86d55a96f11cce3f5d164ecb0e6c6892d4e"
ASSETS = "9d2fcbefdc86e1f22ac3ccf53b2469dcf2dccb5cb448dd6b478fc2afdcee3fbd"


def verify(binary):
    manifest = read_file(binary.with_name("assets.sha256"))
    if (
        not os.access(binary, os.X_OK)
        or hashlib.sha256(read_file(binary)).hexdigest() != ENGINE
        or read_file(binary.with_name("engine.sha256")) != (ENGINE + "\n").encode()
        or hashlib.sha256(manifest).hexdigest() != ASSETS
    ):
        raise ValueError("Unexpected third Blobby Volley 2 build")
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
