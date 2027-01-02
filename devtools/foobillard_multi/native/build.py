"""Build the five-ball helper from the same verified archive as last-nine."""

import argparse
import hashlib
from pathlib import Path
import runpy
import shutil
import subprocess
import tarfile
import tempfile

# Share the pinned upstream units and archive identity. The frozen last-nine
# build function itself selects its own adapter and must not be changed.
SPEC = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "foobillard/native/build.py")
)


def build(archive: Path, output: Path) -> None:
    with archive.open("rb") as source:
        digest = hashlib.sha256()
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
        if digest.hexdigest() != SPEC["SHA256"]:
            raise ValueError(
                f"Expected {SPEC['ARCHIVE']} with SHA-256 {SPEC['SHA256']}"
            )
        source.seek(0)
        output.parent.mkdir(exist_ok=True, parents=True)
        with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
            root = Path(tmp)
            wanted = {
                SPEC["ROOT"] + name: name for name in SPEC["UNITS"] + SPEC["HEADERS"]
            }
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

            # Only GLfloat is used in this build. No rendering, input or mixer.
            (root / "GL").mkdir()
            (root / "SDL").mkdir()
            (root / "GL/gl.h").write_text("typedef float GLfloat;\n")
            (root / "SDL/SDL.h").touch()
            binary = root / "multi-shot"
            subprocess.run(
                [
                    "gcc",
                    "-std=gnu11",
                    "-fgnu89-inline",
                    "-O3",
                    "-flto",
                    "-ffp-contract=off",
                    "-fno-math-errno",
                    "-I",
                    str(root),
                    str(Path(__file__).with_name("shot.c")),
                    *(str(root / name) for name in SPEC["UNITS"]),
                    "-lm",
                    "-o",
                    str(binary),
                ],
                check=True,
            )
            binary.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help=SPEC["ARCHIVE"])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.archive, args.output)
