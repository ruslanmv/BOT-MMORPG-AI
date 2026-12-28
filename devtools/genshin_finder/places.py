"""May she teleport there? Reads the place on the teleport panel ("Stormterror's Lair, Mondstadt") and says yes only to a short list of quiet places.

    from places import place_of, safe_lines, safe_place
    safe_place("Windrise, Mondstadt")          # True
    safe_place("Stormterror's Lair, Mondst")   # False: known, not on the list
    safe_place("Mondstadt")                    # False: only the region could be read, the place could be any
    safe_lines(all lines read on the panel)    # True only when they name one quiet place and no other place

An allow list on purpose: a new place, another country, a line cut off or two places at once is "no", and then the explorer closes the panel and
picks another pin. Why it exists: on 2026-12-28 a teleport landed inside Stormterror's Lair, and three of four characters fell (docs/genshin-work-board.md).

QUIET is a judgement, not a measurement: starting places with mostly weak enemies. The PC corrects it from its own runs: a place where she lost a fight goes out.
Names are the game's own, as in the free genshin-db (area names of the viewpoints), plus the ones the PC has seen on the map.
"""

from __future__ import annotations

import difflib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from names import letters  # noqa: E402

QUIET = ("City of Mondstadt", "Springvale", "Windrise", "Dawn Winery", "Starfell Lake", "Whispering Woods", "Galesong Hill", "Cider Lake")  # fmt: skip
# written down so that a badly read one is recognised as itself and not taken for a quiet one
OTHER = ("Stormterror's Lair", "Wolvendom", "Dadaupa Gorge", "Thousand Winds Temple", "Brightcrown Canyon", "Brightcrown Mountains", "Stormbearer Point",
         "Stormbearer Mountains", "Falcon Coast", "Cape Oath", "Musk Reef", "Stone Gate", "Dragonspine", "Entombed City", "Starglow Cavern", "Skyfrost Nail",
         "Snow-Covered Path", "Wyrmrest Valley", "Windwail Highland", "Millhaven", "Dornman Port", "Windrest Peak", "Starsnatch Cliff", "Starfell Valley")  # fmt: skip
# many panels name only the region. A region listed here is quiet beside a quiet place, but not at its far end (Cape Oath), so its answer is
# "near": yes only close to a place whose own name was quiet (teleport.py measures that). Windwail Highland stays no (Wolvendom, Dadaupa Gorge).
# Empty again since 04:35 the same night: "Starfell Valley" near Windrise was tried once, and she was hit within 25 seconds (71 % to 54 %).
BESIDE = ()
REGION = "mondstadt"
LIKE, AHEAD = 0.86, 0.10
COUNTRIES = (REGION, "liyue", "inazuma", "sumeru", "fontaine", "natlan", "snezhnaya", "nodkrai")
ALL = {letters(n): n for n in QUIET + OTHER + BESIDE}


def _place(text: str) -> str:
    """The letters of the place alone, without the country behind it."""
    q = letters(re.split(r"[,，]", text)[0]) if re.search(r"[,，]", text) else letters(text)  # fmt: skip
    if len(q) > len(REGION) and q.endswith(REGION) and q != "cityofmondstadt":
        q = q[: -len(REGION)]
    return q


def place_of(text: str):
    """The one known place this line names, or None."""
    if not isinstance(text, str):
        return None
    q = _place(text)
    if len(q) < 5 or q == REGION:
        return None
    if q in ALL:
        return ALL[q]
    s = sorted(((difflib.SequenceMatcher(None, q, k, autojunk=False).ratio(), k) for k in ALL), reverse=True)  # fmt: skip
    (a, best), (b, _) = s[:2]
    if a < LIKE or a - b < AHEAD or abs(len(q) - len(best)) > 1:
        return None
    return ALL[best]


def safe_place(text: str) -> bool:
    return place_of(text) in QUIET


def _with_country(text: str):
    """(place, country) of a panel's own place line, like "Starfell Lake,Mondstadt"; None for everything else. Names on the map itself never carry the country."""
    m = re.fullmatch(r"\s*(.+?)\s*[,，.;、]\s*(\D+?)\s*", text)
    if not m:
        return None
    c = max(COUNTRIES, key=lambda k: difflib.SequenceMatcher(None, letters(m[2]), k, autojunk=False).ratio())  # fmt: skip
    return (m[1], c) if difflib.SequenceMatcher(None, letters(m[2]), c, autojunk=False).ratio() >= LIKE else None  # fmt: skip


def safe_lines(lines):
    """The panel's place line decides: every line with a country must be a quiet place. The panel is half transparent, and names on
    the map shine through (night of 2026-12-28: "Woods" and "Windrise" beside "Starfell Lake,Mondstadt", and every quiet place was refused).
    Without such a line, as before: one quiet place, and nothing that names or contains another one."""
    lines = [t for t in lines or [] if isinstance(t, str)]
    own = [w for w in map(_with_country, lines) if w]
    if own:
        if all(c == REGION and place_of(place) in BESIDE for place, c in own):
            return "near"
        return all(c == REGION and safe_place(place) for place, c in own)
    named = {p for p in map(place_of, lines) if p}
    joined = letters(" ".join(lines))
    if any(letters(n) in joined for n in OTHER + BESIDE):
        return False
    return len(named) == 1 and named <= set(QUIET)


PANEL = (
    840,
    0,
    1280,
    720,
)  # left, top, right, bottom on a 1280x720 picture: the whole panel, until the PC has measured the place line


def safe_panel(img, read, where=PANEL):
    """The open teleport panel (waypoint or Statue of the Seven) names one quiet place; "near": only a region that is quiet beside a quiet place. ``read(crop) -> [text, ...]``.

    Reading the whole panel costs a little time, but a second place anywhere on it is seen too. No reader, a reader that fails, nothing readable: False.
    """
    import cv2
    import numpy as np

    if read is None or not isinstance(img, np.ndarray) or img.ndim != 3 or img.shape[0] < 360:  # fmt: skip
        return False
    k = img.shape[1] / 1280
    x0, y0, x1, y1 = (round(v * k) for v in where)
    crop = img[y0:y1, x0:x1]
    if crop.size == 0:
        return False
    if k < 1.4:  # small letters read better enlarged
        crop = cv2.resize(crop, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
    try:
        return safe_lines(read(crop))
    except Exception:  # the reader is the PC's own: whatever goes wrong there means no
        return False


def rapid():
    """A ``read`` for safe_panel with RapidOCR (Apache-2.0), where it is installed."""
    from rapidocr_onnxruntime import RapidOCR

    r = RapidOCR(intra_op_num_threads=1)
    return lambda crop: [t for _, t, sure in (r(crop)[0] or []) if float(sure) > 0.5]


def outside(python, timeout=20.0):
    """``safe(img)`` for a program whose own environment has no text reader: asks this file in the reader's environment (about 2 seconds).
    The picture goes through a pipe, never onto the disk. Whatever goes wrong means no."""
    import subprocess

    import cv2

    def safe(img):
        try:
            ok, png = cv2.imencode(".png", img)
            r = subprocess.run([str(python), __file__, "-"], input=png.tobytes(), capture_output=True, timeout=timeout)
            if not ok or r.returncode != 0:
                return False
            return {b"True": True, b"near": "near"}.get((r.stdout.split() or [b""])[-1], False)
        except Exception:
            return False

    return safe


def main() -> None:
    """places.py PICTURE ...: is this open teleport panel a quiet place? ``-``: one picture from the pipe."""
    import sys

    import cv2
    import numpy as np

    read = rapid()
    for name in sys.argv[1:]:
        img = cv2.imdecode(np.frombuffer(sys.stdin.buffer.read(), np.uint8), 1) if name == "-" else cv2.imread(name)
        print(name, safe_panel(img, read))


if __name__ == "__main__":
    main()
