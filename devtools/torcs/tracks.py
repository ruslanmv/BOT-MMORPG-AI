"""Random race tracks for practice: closed circuits with hills, banked corners and different grip, as TORCS track files.

``write(seed, folder)`` makes the track ``gen-<seed>``; the same seed always gives the same track. The tracks have no
scenery (only for races without graphics). Seeds: practice 1-400, check 5001-5024, final 9001 and up (docs/torcs-task.md).
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np


def layout(r):
    """Turns (angle, radius) with straights between them that close the circuit, or None when this try does not close."""
    n = int(r.integers(6, 17))
    size = r.uniform(0.6, 1.5)
    ang = np.radians(r.uniform(20, 120, n)) * np.where(r.random(n) < 0.68, 1, -1)
    left = 2 * math.pi - ang.sum()  # the whole lap turns once around
    ang = ang + left * np.abs(ang) / np.abs(ang).sum()
    if np.abs(ang).max() > math.radians(200) or np.abs(ang).min() < math.radians(8):
        return None
    rad = np.exp(r.uniform(math.log(16), math.log(220), n)) * size
    rad = np.where(np.abs(ang) > 2.2, np.minimum(rad, 90), rad)
    rad = np.maximum(rad, 15 / np.abs(ang))  # no corner shorter than 15 m
    want = np.where(r.random(n) < 0.3, 0, r.exponential(170, n) * size + 15)
    want[0] = max(want[0], 250)  # the start needs a straight
    h, pos, dirs = 0.0, np.zeros(2), []
    for a, R in zip(ang, rad):  # a straight before every turn
        dirs.append((math.cos(h), math.sin(h)))
        s = math.copysign(R, a)
        pos = pos + s * np.array([math.sin(h + a) - math.sin(h), -math.cos(h + a) + math.cos(h)])  # fmt: skip
        h += a
    D = np.array(dirs).T
    low = np.zeros(n)
    low[0] = 220
    L, free = want.copy(), np.ones(n, bool)
    for _ in range(
        n
    ):  # least change of the straights that closes the lap, none shorter than allowed
        A = D[:, free]
        if free.sum() < 2:
            return None
        gap = -pos - D @ L
        L[free] += A.T @ np.linalg.lstsq(A @ A.T, gap, rcond=None)[0]
        bad = free & (L < low)
        if not bad.any():
            break
        L[bad], free = low[bad], free & ~bad
    if np.abs(D @ L + pos).max() > 0.01 or L.max() > 1600:
        return None
    total = L.sum() + (np.abs(ang) * rad).sum()
    return (ang, rad, L, total) if 1500 < total < 6500 else None


def write(seed: int, folder: Path) -> str:
    r = np.random.default_rng([2026, seed])
    got = None
    while got is None:
        got = layout(r)
    ang, rad, L, _ = got
    if r.random() < 0.5:
        ang = -ang
    width = r.uniform(9, 16)
    grip = r.uniform(0.95, 1.35)
    hilly = r.choice([0.0, 0.03, 0.07])
    banked = r.choice([0.0, 4.0, 9.0])
    segs, z = [], 0.0
    parts = []
    for i in range(len(ang)):
        if L[i] > 0:
            k = 2 if i == 0 else 1  # start line a little way down the first straight
            parts += [("str", L[i] / k, 0.0)] * k
        parts.append(("lft" if ang[i] > 0 else "rgt", rad[i] * abs(ang[i]), ang[i]))
    prev = 0.0
    for i, (kind, length, a) in enumerate(parts):
        rest = sum(p[1] for p in parts[i + 1 :])
        step = r.uniform(-hilly, hilly) * length
        z = 0.0 if i == len(parts) - 1 else float(np.clip(z + step, -hilly * rest * 0.7, hilly * rest * 0.7))  # fmt: skip
        if kind == "str":
            body = f'<attnum name="lg" unit="m" val="{length:.4f}"/>'
            bank = 0.0
        else:
            R = length / abs(a)
            body = f'<attnum name="radius" unit="m" val="{R:.4f}"/><attnum name="arc" unit="deg" val="{math.degrees(abs(a)):.6f}"/>'
            bank = r.uniform(0, banked) * (-1 if a > 0 else 1)
        # as on real roads, banking comes and goes slowly: at most 1 degree in 12 m, and flat again at the finish line
        bank = float(np.clip(np.clip(bank, prev - length / 12, prev + length / 12), -rest / 12, rest / 12))  # fmt: skip
        prev = bank
        segs.append(f'<section name="p{i}"><attstr name="type" val="{kind}"/>{body}<attnum name="z end" unit="m" val="{z:.3f}"/>'
                    f'<attnum name="banking end" unit="deg" val="{bank:.2f}"/><attnum name="profil steps" val="{max(1, round(length / 12))}"/></section>')  # fmt: skip
    side = r.choice(["grass", "sand"])
    sw = r.uniform(3, 12)
    edges = "".join(f'<section name="{s} Side"><attstr name="surface" val="{side}"/><attnum name="width" unit="m" val="{sw:.1f}"/></section>'
                    f'<section name="{s} Border"><attnum name="width" val="0.5"/><attstr name="surface" val="our-road"/><attstr name="style" val="plan"/></section>'
                    for s in ("Left", "Right"))  # fmt: skip
    name = f"gen-{seed}"
    (folder / name).mkdir(parents=True, exist_ok=True)
    data = (
        folder.parents[1] / "data"
    )  # the game's own surface list, read as ../../../data/tracks/surfaces.xml
    game = Path("/usr/share/games/torcs/data")
    if game.is_dir() and not data.is_symlink():
        data.symlink_to(game)
    (folder / name / f"{name}.xml").write_text(
        f'''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE params SYSTEM "../../../../src/libs/tgf/params.dtd" [
<!ENTITY default-surfaces SYSTEM "../../../data/tracks/surfaces.xml">
]>
<params name="{name}" type="trackdef" mode="mw">
<section name="Surfaces">&default-surfaces;<section name="our-road"><attnum name="friction" val="{grip:.3f}"/><attnum name="rolling resistance" val="0.001"/><attnum name="roughness" unit="mm" val="1"/><attnum name="roughness wavelength" unit="m" val="1.0"/></section></section>
<section name="Header"><attstr name="name" val="{name}"/><attstr name="category" val="road"/><attnum name="version" val="4"/><attstr name="author" val="BOT-MMORPG-AI"/><attstr name="description" val="practice"/></section>
<section name="Graphic"><attstr name="3d description" val="none.ac"/></section>
<section name="Main Track"><attnum name="width" unit="m" val="{width:.2f}"/><attstr name="surface" val="our-road"/><attnum name="profil steps length" unit="m" val="12"/>
{edges}
<section name="Track Segments">{"".join(segs)}</section></section>
</params>
'''
    )
    return name
