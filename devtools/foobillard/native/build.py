"""Build the offline shot helper from a local, pinned FooBillard++ source archive."""

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

ARCHIVE = "foobillardplus_3.43~svn170+dfsg.orig.tar.xz"
SHA256 = "c1220bb8f6c5f6212e1b440829f537e1a18b4c6320436663a9db9c59265b4c1e"
ROOT = "foobillardplus-3.43~svn170/src/"
UNITS = ("billmove.c", "billard.c", "vmath.c")
HEADERS = (
    "billard.h",
    "billard3d.h",
    "billmove.h",
    "options.h",
    "player.h",
    "sound_stuff.h",
    "sys_stuff.h",
    "textobj.h",
    "vmath.h",
)


def build(archive: Path, output: Path) -> None:
    digest = hashlib.sha256()
    with archive.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
        if digest.hexdigest() != SHA256:
            raise ValueError(f"Expected {ARCHIVE} with SHA-256 {SHA256}")
        source.seek(0)
        output.parent.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
            root = Path(tmp)
            # Copy only the regular source files we compile. Never run the
            # upstream build system, unpack assets or install system packages.
            wanted = {ROOT + name: name for name in (*UNITS, *HEADERS)}
            with tarfile.open(fileobj=source, mode="r|xz") as bundle:
                for member in bundle:
                    if member.name not in wanted or not member.isfile():
                        continue
                    dest = root / wanted.pop(member.name)
                    with bundle.extractfile(member) as src, dest.open("wb") as target:
                        shutil.copyfileobj(src, target)
                    if not wanted:
                        break
            if wanted:
                raise ValueError(f"Missing files: {sorted(wanted)}")

            # The audio-free physics units include SDL and GL headers, but
            # reference only the GLfloat typedef. No rendering calls are used.
            (root / "GL").mkdir()
            (root / "SDL").mkdir()
            (root / "GL/gl.h").write_text("typedef float GLfloat;\n")
            (root / "SDL/SDL.h").touch()
            binary = root / "foobillard-shot"
            subprocess.run(
                [
                    "gcc",
                    "-std=gnu11",
                    "-fgnu89-inline",
                    "-O3",
                    "-flto",
                    "-ffp-contract=off",
                    "-I",
                    str(root),
                    str(Path(__file__).with_name("shot.c")),
                    *(str(root / name) for name in UNITS),
                    "-lm",
                    "-o",
                    str(binary),
                ],
                check=True,
            )
            binary.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help=ARCHIVE)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.archive, args.output)
