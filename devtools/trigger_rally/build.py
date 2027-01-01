"""Assemble the original Trigger Rally PSim locally. No game files ship in Git."""

import os
from pathlib import Path
import subprocess
import tempfile

from PIL import Image

from .fetch import (
    HERE,
    ROOT,
    require_dev,
    target,
    verify_asset,
    verify_sources,
    verify_runtime,
    digest,
    write,
)


def read(name):
    return target("src/" + name).read_text()


def replace(data, old, new, n=1):
    if data.count(old) != n:
        raise RuntimeError("source context changed " + old)
    return data.replace(old, new)


def between(data, start, end):
    begin = data.index(start)
    return data[begin : data.index(end, begin)]


def translation_unit(main="drive.cpp"):
    # Link the original vehicle simulation without constructing a renderer or a window.
    render = replace(
        read("include/render.h"),
        "  PTerrain(XMLElement",
        "  PTerrain();\n  PTerrain(XMLElement",
    )
    pengine = replace(read("include/pengine.h"), '#include "render.h"', render)
    vehicle = replace(read("include/vehicle.h"), ", PSSModel &ssModel", "")
    psim = replace(
        replace(read("include/psim.h"), "#include <pengine.h>", pengine),
        '#include "vehicle.h"',
        vehicle,
    )
    car = replace(
        replace(read("PSim/vehicle.cpp"), ", PSSModel &ssModel", ""),
        "ssModel.loadModel(PUtil::assemblePath(val, filename))",
        "nullptr",
        2,
    )
    sim = replace(
        read("PSim/sim.cpp"), "vtype->load(filename, ssModel)", "vtype->load(filename)"
    )
    # The blur and ground-height loop are lifted directly from terrain.cpp at build time.
    terrain = read("PEngine/terrain.cpp")
    blur = "std::vector<std::vector<float>> " + between(
        terrain, "blurfilter = {", "\n    }"
    )
    height = between(terrain, "  totsizesq = totsize * totsize;", "  img.unload();")
    mat = between(
        read("PEngine/util.cpp"),
        "TerrainType PUtil::decideRoadSurface",
        "/*! Get token",
    )
    pix = read("PEngine/texture.cpp")
    images = between(
        pix, "PImage::~PImage()", "void PImage::load (const std::string"
    ) + between(pix, "void PImage::load (int", "void PTexture::unload()")
    drive = replace(
        (HERE / main).read_text(), "//LOAD_HEIGHTS", blur + "\n" + height
    )
    unit = "\n".join(
        [
            psim,
            read("PSim/engine.cpp"),
            read("PSim/rigidbody.cpp"),
            sim,
            car,
            mat,
            images,
            drive,
        ]
    )
    unit = replace(unit, '#include "psim.h"', "", 3)
    return unit


def build():
    require_dev()
    verify_sources()
    for channel in "hrt":
        with Image.open(verify_asset("warmup/" + channel + ".png")) as image:
            if image.size != (512, 512) or image.mode != (
                "RGB" if channel == "t" else "L"
            ):
                raise ValueError(f"Bad channel {channel}")
            write(
                channel + ".raw",
                image.transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes(),
            )
    verify_asset("warmup/warmup.level")
    verify_runtime()
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        binary = Path(folder) / "drive"
        subprocess.run(
            [
                "g++",
                "-std=gnu++17",
                "-O1",
                "-ffunction-sections",
                "-fdata-sections",
                "-Isrc/include",
                "-Iusr/include",
                "-Iusr/include/SDL2",
                "-Iusr/include/x86_64-linux-gnu",
                "-Wl,--gc-sections",
                "-Wl,-rpath,$ORIGIN",
                "-o",
                str(binary),
                "-x",
                "c++",
                "-",
                "-x",
                "none",
                "libtinyxml2.so.11",
            ],
            cwd=ROOT,
            env={**os.environ, "TMPDIR": folder},
            input=translation_unit().encode(),
            check=True,
        )
        dest = target("drive")
        if dest.exists():
            if dest.read_bytes() != binary.read_bytes():
                raise FileExistsError(
                    f"Refusing to overwrite {dest}. Move the old build aside."
                )
        else:
            os.link(binary, dest)
        write("drive.sha256", digest(dest.read_bytes()).encode())
        print(dest)


if __name__ == "__main__":
    build()
