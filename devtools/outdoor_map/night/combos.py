"""Skill combos per character from the free genshin-db data (MIT licence, by theBowja; the same pinned version as genshin_finder).

    python devtools/outdoor_map/night/combos.py build --db .dev-data/genshin_finder/db --out .dev-data/combos.json
    python devtools/outdoor_map/night/combos.py show --combos .dev-data/combos.json --team Keqing,Jean,Noelle,Barbara

The data gives each character's elemental skill (E) and burst (Q): names, cooldowns, burst energy. The ORDER of keys is a simple
rule written here, not taken from a guide: open with the skill when it is ready (some skills are pressed twice, see TWICE), then
normal attacks, and the burst when it may be ready (pressing Q too early does nothing in the game). Healers and shields are used
by role, not as damage. The fighter in hunt_small.py asks next_keys() before every short attack round.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
from pathlib import Path

# skills that are pressed again within a few seconds for their second part (from each skill's own text in the data)
TWICE = {
    "Keqing": "throws the stiletto, then blinks to it",
    "Diluc": "three slashes",
    "Xiao": "two dashes",
}
HEALERS = ("Barbara", "Jean", "Bennett", "Qiqi", "Kokomi", "Diona", "Noelle")
SHIELDS = ("Noelle", "Zhongli", "Diona", "Thoma", "Layla")


def build(db: Path) -> dict:
    d = json.load(gzip.open(db / "english-talents.gz"))
    words, numbers = d["data"]["English"]["talents"], d["stats"]["talents"]
    out = {}
    for key, v in words.items():
        if (
            not isinstance(v, dict)
            or key not in numbers
            or "combat2" not in v
            or "combat3" not in v
        ):
            continue
        row = {"name": v.get("name", key)}
        for part, k in (("combat2", "e"), ("combat3", "q")):
            labels, par = (
                v[part].get("attributes", {}).get("labels", []),
                numbers[key].get(part, {}),
            )

            def value(prefix):
                for lab in labels:
                    if lab.startswith(prefix):
                        m = re.search(r"param(\d+)", lab)
                        vals = par.get("param" + m.group(1)) if m else None
                        return vals[0] if vals else None
                return None

            row[k] = {
                "skill": v[part].get("name"),
                "cooldown_s": value("CD"),
                "energy": value("Energy Cost"),
            }
        n = row["name"]
        row["twice"] = n in TWICE
        row["role"] = (
            "healer" if n in HEALERS else "shield" if n in SHIELDS else "damage"
        )
        out[n] = row
    return {
        "source": "genshin-db by theBowja, MIT, pinned commit 005ae9d",
        "characters": out,
    }


class Combo:
    """Tracks when each key may be pressed again and says what to press next for the character in front."""

    def __init__(self, row: dict):
        self.row, self.ready = row, {"e": 0.0, "q": 0.0}

    def next_keys(self, now: float) -> list:
        keys = []
        if now >= self.ready["e"]:
            keys += ["e", "e"] if self.row.get("twice") else ["e"]
            self.ready["e"] = now + float(self.row["e"]["cooldown_s"] or 10)
        keys += ["click"] * 4
        if now >= self.ready["q"]:
            keys.append(
                "q"
            )  # pressed too early it does nothing; try again after the burst's cooldown
            self.ready["q"] = now + float(self.row["q"]["cooldown_s"] or 15)
        return keys


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=("build", "show"))
    ap.add_argument("--db", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--combos", type=Path)
    ap.add_argument("--team", default="")
    a = ap.parse_args(argv)
    if a.what == "build":
        c = build(a.db)
        a.out.write_text(json.dumps(c, indent=1, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({"characters": len(c["characters"])}))
    else:
        c = json.loads(a.combos.read_text(encoding="utf-8"))["characters"]
        for n in [x.strip() for x in a.team.split(",") if x.strip()]:
            r = c.get(n)
            print(json.dumps({"name": n, "first_round": Combo(r).next_keys(0.0) if r else None, "role": r and r["role"], "e_s": r and r["e"]["cooldown_s"], "q_energy": r and r["q"]["energy"]}, ensure_ascii=False))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
